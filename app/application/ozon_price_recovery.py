import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager, nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.application.ports import OzonPriceChangeStore
from app.config import settings
from app.core.constants import OZON_PRICE_CHANGE_PENDING, PriceConflict
from app.core.constants import OzonPriceChangeIssue as Issue
from app.core.constants import OzonPriceChangeState as State
from app.core.logging_config import log_tags, tagged_logger
from app.dto.ozon_price_changes import (
    OzonPriceChangeBusyError,
    OzonPriceChangeEvidence,
    OzonPriceChangeOperation,
    PriceCandidate,
    PriceRecoveryResult,
    PriceReservation,
)
from app.dto.ozon_prices import SellerPriceItem
from app.dto.ozon_promotions import OzonPromotions
from app.economics.ozon_price_changes import confirmed_price

logger = tagged_logger(__name__, "ozon", "price_change")
type ProductLock = Callable[[str], AbstractAsyncContextManager[None]]


@dataclass(frozen=True, slots=True, kw_only=True)
class Verification:
    operation: OzonPriceChangeOperation
    failed: bool = False


class PriceVersionChanged(Exception):
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Decision:
    state: State
    issue: Issue | None = None
    minimum_verified: bool = False


def verification_deadline(operation: OzonPriceChangeOperation) -> datetime | None:
    sent = min((t for t in (operation.sent_at, operation.price_sent_at) if t), default=None)
    if sent is None:
        return None
    return sent.astimezone(UTC) + timedelta(seconds=settings.ozon_price_change_deadline_seconds)


def local_decision(op: OzonPriceChangeOperation, now: datetime, *, owned: bool = True) -> Decision | None:
    if op.state not in OZON_PRICE_CHANGE_PENDING:
        return None
    deadline = verification_deadline(op)
    if deadline is None:
        if op.state == State.CHECKING and now >= op.expires_at:
            return Decision(state=State.FAILED, issue=Issue.INTERRUPTED)
        return None
    if owned and op.minimum_verified_at and op.price_sent_at is None and op.plan and op.plan.changes_minimum:
        if op.plan.previous_price != op.plan.price:
            return Decision(state=State.PARTIAL, issue=Issue.INTERRUPTED)
        return Decision(state=State.SUCCEEDED)
    if now >= deadline and settings.ozon_price_recovery_enabled:
        return Decision(state=State.CLOSED_UNCONFIRMED, issue=Issue.VERIFICATION_TIMEOUT)
    return None


def observation_decision(
    op: OzonPriceChangeOperation, prices: SellerPriceItem, *, executing: bool
) -> Decision:
    unknown = Decision(state=State.UNCERTAIN, issue=Issue.VERIFY_FAILED)
    plan, evidence = op.plan, op.evidence
    if (
        not plan
        or not evidence
        or evidence.identity.offer_id != op.request.article
        or prices.offer_id != op.request.article
        or prices.product_id != evidence.identity.id
        or prices.price.currency_code != plan.currency
    ):
        return unknown
    if plan.changes_minimum and op.price_sent_at is None:
        if prices.price.min_price != plan.min_price:
            return unknown
        if prices.price.price != plan.previous_price or prices.price.old_price != plan.old_price:
            return Decision(state=State.PARTIAL, issue=Issue.CHANGED, minimum_verified=True)
        if plan.price == plan.previous_price:
            return Decision(state=State.SUCCEEDED, minimum_verified=True)
        if executing:
            return Decision(state=State.VERIFYING, minimum_verified=True)
        return Decision(state=State.PARTIAL, issue=Issue.INTERRUPTED, minimum_verified=True)
    return Decision(state=State.SUCCEEDED) if confirmed_price(op, prices) else unknown


class PriceRecovery:
    def __init__(
        self,
        repository: OzonPriceChangeStore,
        read: Callable[[str, int], Awaitable[SellerPriceItem]],
        publish: Callable[
            [OzonPriceChangeOperation, OzonPriceChangeEvidence, bool], Awaitable[OzonPriceChangeOperation]
        ],
        lock: ProductLock,
        promotion_lock: ProductLock,
        clock: Callable[[], datetime],
    ) -> None:
        self.repository = repository
        self.read = read
        self.publish = publish
        self.lock = lock
        self.promotion_lock = promotion_lock
        self.clock = clock

    @asynccontextmanager
    async def guard(self, store: str, article: str) -> AsyncIterator[PriceReservation]:
        async with self.lock(article):
            reservation = await self.repository.reservation(store, article)
            async with self.promotion_lock(article) if reservation.legacy else nullcontext():
                if reservation.legacy:
                    reservation = await self.repository.reservation(store, article)
                yield reservation

    async def transition(
        self,
        expected: OzonPriceChangeOperation,
        decision: Decision,
        *,
        observed: OzonPriceChangeOperation | None = None,
        unreserved: bool = False,
    ) -> OzonPriceChangeOperation:
        now = self.clock()
        op = observed or expected
        if decision.state == State.UNCERTAIN:
            decision = local_decision(op, now) or decision
        updated = op.model_copy(
            update={
                "state": decision.state,
                "issue": decision.issue,
                "updated_at": now,
                "minimum_verified_at": (op.minimum_verified_at or now)
                if decision.minimum_verified
                else op.minimum_verified_at,
            }
        )
        if not await self.repository.save(
            updated,
            expected=expected,
            release=decision.state not in OZON_PRICE_CHANGE_PENDING,
            unreserved=unreserved,
        ):
            raise PriceVersionChanged()
        return updated

    async def ensure_free(self, reservation: PriceReservation) -> None:
        if reservation.conflict:
            raise OzonPriceChangeBusyError()
        if reservation.owner is None:
            return
        try:
            op = await self.repository.get(reservation.owner)
        except (ValueError, LookupError):
            raise OzonPriceChangeBusyError() from None
        outcome = await self.reconcile(op, reservation, remote=False)
        if outcome.conflict or (op.state in OZON_PRICE_CHANGE_PENDING and outcome.state is None):
            raise OzonPriceChangeBusyError()

    def remaining(self, op: OzonPriceChangeOperation) -> float:
        end = verification_deadline(op) or op.expires_at
        return max(0.0, (end - self.clock()).total_seconds())

    async def _failed_read(self, op: OzonPriceChangeOperation) -> Verification:
        saved = await self.transition(op, Decision(state=State.UNCERTAIN, issue=Issue.VERIFY_FAILED))
        return Verification(operation=saved, failed=True)

    async def verify(
        self,
        op: OzonPriceChangeOperation,
        *,
        executing: bool = False,
        background: bool = False,
    ) -> Verification:
        original = op.evidence
        if not self.remaining(op):
            decision = local_decision(op, self.clock())
            return Verification(operation=await self.transition(op, decision) if decision else op)
        if original is None or op.plan is None:
            return await self._failed_read(op)
        timeout = (
            settings.ozon_price_recovery_timeout_seconds
            if background
            else settings.ozon_promotions_timeout_seconds
        )
        try:
            async with asyncio.timeout(min(timeout, self.remaining(op))):
                prices = await self.read(op.request.article, original.identity.id)
        except Exception as error:
            logger.warning(
                "ozon_price_read_failed error=%s", type(error).__name__, extra=log_tags(op.request.store)
            )
            return await self._failed_read(op)
        decision = observation_decision(op, prices, executing=executing)
        if prices.offer_id != op.request.article or prices.product_id != original.identity.id:
            return Verification(operation=await self.transition(op, decision))
        now = self.clock()
        evidence = OzonPriceChangeEvidence(
            identity=original.identity,
            prices=prices,
            promotions=OzonPromotions(
                product_id=original.identity.id, items=(), complete=False, checked_at=now
            )
            if op.request.requires_promotions
            else None,
            received_at=now,
        )
        observed = op.model_copy(update={"observed": evidence})
        if decision.state == State.SUCCEEDED and self.remaining(op):
            try:
                async with asyncio.timeout(min(timeout, self.remaining(op))):
                    observed = await self.publish(op, evidence, background)
            except PriceVersionChanged:
                raise
            except asyncio.CancelledError:
                await self.transition(op, decision, observed=observed)
                raise
            except Exception as error:
                logger.warning(
                    "ozon_price_refresh_failed error=%s",
                    type(error).__name__,
                    extra=log_tags(op.request.store),
                )
        return Verification(operation=await self.transition(op, decision, observed=observed))

    async def reconcile(
        self,
        op: OzonPriceChangeOperation,
        reservation: PriceReservation,
        *,
        remote: bool,
        manual: bool = False,
    ) -> PriceRecoveryResult:
        if reservation.conflict:
            return PriceRecoveryResult(conflict=reservation.conflict)
        owned = op.id == reservation.owner
        if op.state not in OZON_PRICE_CHANGE_PENDING:
            if owned:
                if op.state == State.PREPARED or not await self.repository.save(
                    op, expected=op, release=True
                ):
                    return PriceRecoveryResult(conflict=PriceConflict.OWNERS)
            return PriceRecoveryResult()
        now = self.clock()
        deadline = verification_deadline(op)
        if deadline is None and op.state != State.CHECKING:
            return PriceRecoveryResult(conflict=PriceConflict.PAYLOAD)
        if not owned and op.state != State.UNCERTAIN:
            return PriceRecoveryResult(conflict=PriceConflict.OWNERS)
        decision = local_decision(op, now, owned=owned)
        if decision:
            saved = await self.transition(op, decision, unreserved=not owned)
            return PriceRecoveryResult(state=saved.state)
        if not owned or not deadline or now >= deadline:
            return PriceRecoveryResult()
        if not manual and (now - op.updated_at).total_seconds() < settings.ozon_price_recovery_read_seconds:
            return PriceRecoveryResult()
        if not remote:
            return PriceRecoveryResult(needs_read=True)
        reading = op.model_copy(update={"updated_at": now})
        if not await self.repository.save(reading, expected=op):
            raise PriceVersionChanged()
        verified = await self.verify(reading, background=not manual)
        return PriceRecoveryResult(state=verified.operation.state, failed=verified.failed)

    async def recover(self, candidate: PriceCandidate, *, remote: bool) -> PriceRecoveryResult:
        if not settings.ozon_price_recovery_enabled:
            return PriceRecoveryResult()
        try:
            key = UUID(candidate.operation_id)
        except ValueError:
            return PriceRecoveryResult(conflict=PriceConflict.PAYLOAD)
        try:
            async with self.guard(candidate.store, candidate.article) as reservation:
                if reservation.conflict:
                    return PriceRecoveryResult(conflict=reservation.conflict)
                try:
                    op = await self.repository.get(key)
                except LookupError:
                    return PriceRecoveryResult(conflict=PriceConflict.MISSING)
                except ValueError:
                    return PriceRecoveryResult(conflict=PriceConflict.PAYLOAD)
                if op.request.store != candidate.store or op.request.article != candidate.article:
                    return PriceRecoveryResult(conflict=PriceConflict.PAIR)
                return await self.reconcile(op, reservation, remote=remote)
        except PriceVersionChanged:
            return PriceRecoveryResult(conflict=PriceConflict.OWNERS)
        except OzonPriceChangeBusyError:
            try:
                op = await self.repository.get(key)
            except (LookupError, ValueError):
                return PriceRecoveryResult(busy=True)
            end = verification_deadline(op) or op.expires_at
            age = (self.clock() - end).total_seconds()
            return PriceRecoveryResult(busy=True, overdue_seconds=age if age >= 0 else None)
