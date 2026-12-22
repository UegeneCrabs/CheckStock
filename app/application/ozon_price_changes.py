import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from decimal import DecimalException
from functools import cached_property
from uuid import UUID, uuid4

import httpx

from app.application.ozon_price_recovery import (
    Decision,
    PriceRecovery,
    PriceVersionChanged,
    ProductLock,
    local_decision,
    verification_deadline,
)
from app.application.ozon_promotions import OzonPromotionsService
from app.application.ports import OzonPriceChangeClient, OzonPriceChangeStore
from app.config import settings
from app.core.constants import (
    LOCKS,
    OZON_PRICE_CHANGE_PENDING,
    OZON_PRICE_CHANGES,
    HTTPStatus,
)
from app.core.constants import (
    OzonPriceChangeIssue as Issue,
)
from app.core.constants import (
    OzonPriceChangeState as State,
)
from app.core.logging_config import log_tags, tagged_logger
from app.dto.ozon_price_changes import (
    OzonPriceChangeBusyError,
    OzonPriceChangeEvidence,
    OzonPriceChangeItem,
    OzonPriceChangeOperation,
    OzonPriceChangePayload,
    OzonPriceChangeRequest,
    OzonPriceChangeStart,
    OzonPriceChangeView,
    OzonPriceLimits,
    PriceCandidate,
    PriceRecoveryResult,
)
from app.dto.ozon_prices import PriceValues
from app.dto.ozon_promotions import OzonPromotions
from app.economics.ozon_price_changes import changed, issue, plan, ruble_price
from app.ozon.api import OzonApiError

logger = tagged_logger(__name__, "ozon", "price_change")


class OzonPriceChangeService:
    def __init__(
        self,
        repository: OzonPriceChangeStore,
        client: Callable[[], OzonPriceChangeClient],
        promotions: Callable[[], OzonPromotionsService],
        lock: ProductLock,
        refresh: Callable[[OzonPriceChangeEvidence], Awaitable[PriceValues]],
        clock: Callable[[], datetime],
        *,
        promotion_lock: ProductLock,
    ) -> None:
        self.repository = repository
        self._client = client
        self._promotions = promotions
        self._promotion_service: OzonPromotionsService | None = None
        self.lock, self.refresh, self.clock = lock, refresh, clock
        self.recovery = PriceRecovery(
            repository,
            lambda article, product: self.client.price(article, product),
            self._publish,
            lock,
            promotion_lock,
            clock,
        )

    @cached_property
    def client(self) -> OzonPriceChangeClient:
        return self._client()

    @property
    def promotions(self) -> OzonPromotionsService:
        if self._promotion_service is None:
            self._promotion_service = self._promotions()
        return self._promotion_service

    async def _publish(
        self, expected: OzonPriceChangeOperation, observed: OzonPriceChangeEvidence, background: bool
    ) -> OzonPriceChangeOperation:
        if not background and expected.request.requires_promotions:
            try:
                promotions = await self.promotions.for_product(
                    observed.identity.offer_id, observed.identity.id
                )
                observed = observed.model_copy(update={"promotions": promotions})
            except Exception as error:
                logger.warning("ozon_price_promotions_refresh_failed error=%s", type(error).__name__)
        reservation = await self.repository.reservation(expected.request.store, expected.request.article)
        if (
            reservation.conflict
            or reservation.owner != expected.id
            or await self.repository.get(expected.id) != expected
        ):
            raise PriceVersionChanged()
        updated = expected.model_copy(update={"observed": observed})
        if not self.recovery.remaining(expected):
            return updated
        return updated.model_copy(update={"refreshed": await self.refresh(observed)})

    async def evidence(self, request: OzonPriceChangeRequest) -> OzonPriceChangeEvidence:
        article = request.article
        async with asyncio.timeout(settings.ozon_promotions_timeout_seconds):
            identity = await self.client.identity(article)
            prices = await self.client.price(article, identity.id)
        if identity.offer_id != article or prices.product_id != identity.id or prices.offer_id != article:
            raise ValueError("Unexpected price identity")
        promotions = None
        if request.requires_promotions:
            try:
                async with asyncio.timeout(settings.ozon_promotions_timeout_seconds):
                    promotions = await self.promotions.for_product(article, identity.id)
            except TimeoutError:
                promotions = self._unchecked_promotions(identity.id)
        return OzonPriceChangeEvidence(
            identity=identity, prices=prices, promotions=promotions, received_at=self.clock()
        )

    async def limits(self, article: str) -> OzonPriceLimits:
        async with asyncio.timeout(settings.ozon_promotions_timeout_seconds):
            identity = await self.client.identity(article)
            prices = await self.client.price(article, identity.id)
        if identity.offer_id != article or prices.offer_id != article or prices.product_id != identity.id:
            raise ValueError("Unexpected price identity")
        return OzonPriceLimits(
            price=prices.price.price, min_price=prices.price.min_price, currency=prices.price.currency_code
        )

    def _unchecked_promotions(self, product_id: int) -> OzonPromotions:
        return OzonPromotions(product_id=product_id, items=(), complete=False, checked_at=self.clock())

    @staticmethod
    def view(operation: OzonPriceChangeOperation) -> OzonPriceChangeView:
        return OzonPriceChangeView(
            id=operation.id,
            store=operation.request.store,
            article=operation.request.article,
            state=operation.state,
            target_field=operation.request.target_field,
            target_price=operation.request.target_price,
            user_name=operation.user_name,
            plan=operation.plan,
            observed=operation.observed,
            issue=operation.issue,
            refreshed=operation.refreshed,
            verification_deadline_at=verification_deadline(operation),
            sent_at=operation.sent_at,
            minimum_verified_at=operation.minimum_verified_at,
            price_sent_at=operation.price_sent_at,
            errors=tuple(
                error
                for receipt in (operation.minimum_receipt, operation.receipt)
                if receipt
                for item in receipt.result
                for error in item.errors
            ),
            created_at=operation.created_at,
            updated_at=operation.updated_at,
            expires_at=operation.expires_at,
        )

    async def owned(self, operation_id: UUID, user_id: int, store: str) -> OzonPriceChangeOperation:
        operation = await self.repository.get(operation_id)
        if operation.user_id != user_id or operation.request.store != store:
            raise LookupError("Price operation not found")
        return operation

    @staticmethod
    def read_issue(error: Exception) -> Issue:
        return (
            Issue.ACCESS_DENIED
            if isinstance(error, OzonApiError)
            and error.status
            in (
                HTTPStatus.UNAUTHORIZED,
                HTTPStatus.FORBIDDEN,
            )
            else Issue.UNAVAILABLE
        )

    async def preview(
        self, request: OzonPriceChangeRequest, user_id: int, user_name: str
    ) -> OzonPriceChangeView:
        try:
            async with self.recovery.guard(request.store, request.article) as reservation:
                await self.recovery.ensure_free(reservation)
                return await self._preview(request, user_id, user_name)
        except PriceVersionChanged:
            raise OzonPriceChangeBusyError() from None

    async def _preview(
        self, request: OzonPriceChangeRequest, user_id: int, user_name: str
    ) -> OzonPriceChangeView:
        now = self.clock()
        operation = OzonPriceChangeOperation(
            id=uuid4(),
            user_id=user_id,
            user_name=user_name,
            request=request,
            state=State.BLOCKED,
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(seconds=settings.ozon_price_change_preview_seconds),
        )
        evidence = None
        try:
            evidence = await self.evidence(request)
            prepared = plan(request, evidence)
            problem = issue(evidence, prepared, self.clock())
            state = State.BLOCKED if problem else State.PREPARED
            if (
                not problem
                and prepared
                and not prepared.changes_minimum
                and prepared.price == prepared.previous_price
            ):
                state = State.UNCHANGED
            operation = operation.model_copy(
                update={
                    "evidence": evidence,
                    "plan": prepared,
                    "issue": problem,
                    "state": state,
                    "updated_at": self.clock(),
                }
            )
        except (
            OzonApiError,
            ValueError,
            LookupError,
            TimeoutError,
            DecimalException,
            httpx.TransportError,
        ) as error:
            logger.warning(
                "ozon_price_change_preview_failed stage=%s error=%s status=%s",
                "seller_api" if evidence is None else "calculation",
                type(error).__name__,
                error.status if isinstance(error, OzonApiError) else None,
                extra=log_tags(request.store),
            )
            operation = operation.model_copy(
                update={
                    "evidence": evidence,
                    "issue": self.read_issue(error) if evidence is None else Issue.PRICE_UNAVAILABLE,
                    "updated_at": self.clock(),
                }
            )
        await self.repository.create(operation)
        return self.view(operation)

    async def finish(
        self,
        operation: OzonPriceChangeOperation,
        state: State,
        problem: Issue | None = None,
        *,
        observed: OzonPriceChangeOperation | None = None,
    ) -> OzonPriceChangeOperation:
        return await self.recovery.transition(
            operation, Decision(state=state, issue=problem), observed=observed
        )

    async def _concurrent_result(self, op: OzonPriceChangeOperation) -> OzonPriceChangeOperation:
        try:
            async with asyncio.timeout(self.recovery.remaining(op)):
                while self.recovery.remaining(op):
                    reservation = await self.repository.reservation(op.request.store, op.request.article)
                    if reservation.owner or reservation.conflict:
                        break
                    try:
                        async with self.lock(op.request.article):
                            break
                    except OzonPriceChangeBusyError:
                        await asyncio.sleep(min(LOCKS.retry_seconds, self.recovery.remaining(op)))
        except TimeoutError:
            pass
        current = await self.repository.get(op.id)
        if current.state == State.PREPARED:
            raise OzonPriceChangeBusyError()
        return current

    async def begin(self, operation: OzonPriceChangeOperation) -> OzonPriceChangeStart:
        if operation.state != State.PREPARED:
            view = await self.check(operation, remote=False)
            return OzonPriceChangeStart(view=view, start=False)
        try:
            async with self.recovery.guard(operation.request.store, operation.request.article) as reservation:
                operation = await self.repository.get(operation.id)
                if operation.state != State.PREPARED:
                    return OzonPriceChangeStart(view=self.view(operation), start=False)
                await self.recovery.ensure_free(reservation)
                if operation.expires_at <= self.clock():
                    operation = await self.finish(operation, State.EXPIRED, Issue.EXPIRED)
                elif await self.repository.superseded(operation):
                    operation = await self.finish(operation, State.CHANGED, Issue.CHANGED)
                else:
                    checking = operation.model_copy(
                        update={"state": State.CHECKING, "updated_at": self.clock()}
                    )
                    if not await self.repository.claim(checking, expected=operation):
                        raise OzonPriceChangeBusyError()
                    return OzonPriceChangeStart(view=self.view(checking), start=True)
        except (OzonPriceChangeBusyError, PriceVersionChanged):
            operation = await self._concurrent_result(operation)
        return OzonPriceChangeStart(view=self.view(operation), start=False)

    async def launch_failed(self, operation_id: UUID) -> OzonPriceChangeView:
        operation = await self.repository.get(operation_id)
        if operation.state == State.CHECKING and verification_deadline(operation) is None:
            try:
                operation = await self.finish(operation, State.FAILED, Issue.INTERRUPTED)
            except PriceVersionChanged:
                operation = await self.repository.get(operation_id)
        return self.view(operation)

    async def execute(self, operation_id: UUID) -> None:
        while True:
            operation = await self.repository.get(operation_id)
            if operation.state != State.CHECKING:
                return
            try:
                async with self.recovery.guard(
                    operation.request.store, operation.request.article
                ) as reservation:
                    if reservation.conflict or reservation.owner != operation_id:
                        return
                    operation = await self.repository.get(operation_id)
                    if operation.state == State.CHECKING and verification_deadline(operation) is None:
                        await self._run_confirmed(operation)
                    return
            except PriceVersionChanged:
                return
            except OzonPriceChangeBusyError:
                remaining = self.recovery.remaining(operation)
                if not remaining:
                    return
                await asyncio.sleep(min(LOCKS.retry_seconds, remaining))

    async def _run_confirmed(self, operation: OzonPriceChangeOperation) -> None:
        try:
            if self.recovery.remaining(operation):
                await self._execute(operation)
            else:
                await self.finish(operation, State.FAILED, Issue.INTERRUPTED)
        except PriceVersionChanged:
            raise
        except asyncio.CancelledError:
            await self._interrupted(operation.id, Issue.INTERRUPTED)
            raise
        except Exception as error:
            logger.warning(
                "ozon_price_change_failed error=%s",
                type(error).__name__,
                extra=log_tags(operation.request.store),
            )
            await self._interrupted(operation.id, self.read_issue(error))
        finally:
            if self._promotion_service is not None:
                self._promotion_service.invalidate(operation.request.article)

    async def _interrupted(self, operation_id: UUID, problem: Issue) -> None:
        operation = await self.repository.get(operation_id)
        if operation.state not in OZON_PRICE_CHANGE_PENDING:
            return
        if decision := local_decision(operation, self.clock()):
            await self.recovery.transition(operation, decision)
        elif verification_deadline(operation):
            await self.finish(operation, State.UNCERTAIN, Issue.WRITE_UNCERTAIN)
        else:
            await self.finish(operation, State.FAILED, problem)

    async def _execute(self, operation: OzonPriceChangeOperation) -> None:
        original, prepared = operation.evidence, operation.plan
        async with asyncio.timeout(self.recovery.remaining(operation)):
            observed = await self.evidence(operation.request)
        checked = operation.model_copy(update={"observed": observed})
        problem = issue(observed, prepared, self.clock())
        if (
            problem
            or original is None
            or prepared is None
            or changed(original, observed)
            or (prepared.price != prepared.previous_price and prepared.price != ruble_price(prepared.price))
        ):
            await self.finish(operation, State.CHANGED, problem or Issue.CHANGED, observed=checked)
            return
        change_price = prepared.price != prepared.previous_price
        attempts = await self.repository.attempts(
            operation.request.store,
            operation.request.article,
            self.clock() - timedelta(seconds=OZON_PRICE_CHANGES.rate_window_seconds),
        )
        if attempts + int(change_price) + int(prepared.changes_minimum) > OZON_PRICE_CHANGES.updates_per_hour:
            await self.finish(operation, State.BLOCKED, Issue.RATE_LIMIT, observed=checked)
            return
        if prepared.changes_minimum:
            operation = await self._send(operation, checked, minimum=True)
            operation = await self._poll(operation, settings.ozon_minimum_verify_attempts)
            if operation.state != State.VERIFYING or not operation.minimum_verified_at:
                return
            if not self.recovery.remaining(operation):
                await self.finish(operation, State.PARTIAL, Issue.INTERRUPTED)
                return
            if operation.request.requires_promotions:
                self.promotions.invalidate(operation.request.article)
            async with asyncio.timeout(self.recovery.remaining(operation)):
                observed = await self.evidence(operation.request)
            expected_prices = original.prices.price.model_copy(update={"min_price": prepared.min_price})
            expected = original.model_copy(
                update={"prices": original.prices.model_copy(update={"price": expected_prices})}
            )
            checked = operation.model_copy(update={"observed": observed})
            problem = issue(observed, prepared, self.clock())
            if problem or changed(expected, observed):
                await self.finish(operation, State.PARTIAL, problem or Issue.CHANGED, observed=checked)
                return
        operation = await self._send(operation, checked, minimum=False)
        await self._poll(operation, settings.ozon_price_change_verify_attempts)

    async def _send(
        self, operation: OzonPriceChangeOperation, checked: OzonPriceChangeOperation, *, minimum: bool
    ) -> OzonPriceChangeOperation:
        prepared, original = operation.plan, operation.evidence
        if prepared is None or original is None:
            raise ValueError("Missing price plan")
        payload = OzonPriceChangePayload(
            prices=(
                OzonPriceChangeItem(
                    product_id=original.identity.id,
                    price=prepared.previous_price if minimum else prepared.price,
                    old_price=prepared.old_price,
                    min_price=prepared.min_price,
                    currency_code=prepared.currency,
                ),
            )
        )
        if not self.recovery.remaining(operation):
            state = State.PARTIAL if operation.minimum_verified_at else State.FAILED
            return await self.finish(operation, state, Issue.INTERRUPTED, observed=checked)
        now = self.clock()
        sending = checked.model_copy(
            update={
                "sent_at": operation.sent_at or now,
                "price_sent_at": None if minimum else now,
            }
        )
        operation = await self.finish(operation, State.SENDING, observed=sending)
        if not self.recovery.remaining(operation):
            return await self.finish(operation, State.UNCERTAIN, Issue.WRITE_UNCERTAIN)
        rejected = State.PARTIAL if operation.minimum_verified_at else State.REJECTED
        try:
            async with asyncio.timeout(
                min(self.recovery.remaining(operation), settings.ozon_promotions_timeout_seconds)
            ):
                receipt = await self.client.update(payload)
            item = receipt.result[0]
            if (
                len(receipt.result) != 1
                or item.product_id != original.identity.id
                or item.offer_id != operation.request.article
            ):
                raise ValueError("Unexpected price receipt identity")
            received = operation.model_copy(update={"minimum_receipt" if minimum else "receipt": receipt})
            if item.errors or not item.updated:
                return await self.finish(operation, rejected, Issue.REJECTED, observed=received)
        except OzonApiError as error:
            if error.status in (
                HTTPStatus.BAD_REQUEST,
                HTTPStatus.UNAUTHORIZED,
                HTTPStatus.FORBIDDEN,
                HTTPStatus.NOT_FOUND,
                HTTPStatus.UNPROCESSABLE_ENTITY,
                HTTPStatus.TOO_MANY_REQUESTS,
            ):
                problem = (
                    Issue.RATE_LIMIT
                    if error.status == HTTPStatus.TOO_MANY_REQUESTS
                    else self.read_issue(error)
                )
                return await self.finish(operation, rejected, problem)
            return await self.finish(operation, State.UNCERTAIN, Issue.WRITE_UNCERTAIN)
        except (ValueError, IndexError, TimeoutError, httpx.TransportError):
            return await self.finish(operation, State.UNCERTAIN, Issue.WRITE_UNCERTAIN)
        return await self.finish(operation, State.VERIFYING, observed=received)

    async def _poll(self, operation: OzonPriceChangeOperation, attempts: int) -> OzonPriceChangeOperation:
        if operation.state not in OZON_PRICE_CHANGE_PENDING:
            return operation
        for attempt in range(attempts):
            operation = (await self.recovery.verify(operation, executing=True)).operation
            if operation.state != State.UNCERTAIN or not self.recovery.remaining(operation):
                break
            if attempt + 1 < attempts:
                await asyncio.sleep(
                    min(
                        settings.ozon_price_change_verify_interval_seconds, self.recovery.remaining(operation)
                    )
                )
        return operation

    async def check(self, operation: OzonPriceChangeOperation, *, remote: bool = True) -> OzonPriceChangeView:
        try:
            async with self.recovery.guard(operation.request.store, operation.request.article) as reservation:
                operation = await self.repository.get(operation.id)
                await self.recovery.reconcile(operation, reservation, remote=remote, manual=True)
        except (OzonPriceChangeBusyError, PriceVersionChanged):
            pass
        return self.view(await self.repository.get(operation.id))

    async def recover(self, candidate: PriceCandidate, *, remote: bool) -> PriceRecoveryResult:
        return await self.recovery.recover(candidate, remote=remote)
