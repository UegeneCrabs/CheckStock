import asyncio
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from datetime import datetime, timedelta
from decimal import DecimalException
from uuid import UUID, uuid4

import httpx

from app.application.ozon_promotions import OzonPromotionsService
from app.application.ports import OzonPriceChangeClient, OzonPriceChangeStore
from app.config import settings
from app.core.constants import (
    LOCKS,
    OZON_PRICE_CHANGE_PENDING,
    OZON_PRICE_CHANGES,
    HTTPStatus,
    OzonPriceChangeIssue,
    OzonPriceChangeState,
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
)
from app.dto.ozon_prices import PriceValues
from app.dto.ozon_promotions import OzonPromotions
from app.economics.ozon_price_changes import changed, confirmed_price, issue, plan, ruble_price
from app.ozon.api import OzonApiError

logger = tagged_logger(__name__, "ozon", "price_change")


class OzonPriceChangeService:
    def __init__(
        self,
        repository: OzonPriceChangeStore,
        client: OzonPriceChangeClient,
        promotions: OzonPromotionsService,
        lock: Callable[[str], AbstractAsyncContextManager[None]],
        refresh: Callable[[OzonPriceChangeEvidence], Awaitable[PriceValues]],
        clock: Callable[[], datetime],
    ):
        self.repository, self.client, self.promotions = repository, client, promotions
        self.lock, self.refresh, self.clock = lock, refresh, clock

    async def evidence(self, article: str) -> OzonPriceChangeEvidence:
        async with asyncio.timeout(settings.ozon_promotions_timeout_seconds):
            identity = await self.client.identity(article)
            prices = await self.client.price(article, identity.id)
        if identity.offer_id != article or prices.product_id != identity.id or prices.offer_id != article:
            raise ValueError("Unexpected price identity")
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
    def read_issue(error: Exception) -> OzonPriceChangeIssue:
        return (
            OzonPriceChangeIssue.ACCESS_DENIED
            if isinstance(error, OzonApiError)
            and error.status
            in (
                HTTPStatus.UNAUTHORIZED,
                HTTPStatus.FORBIDDEN,
            )
            else OzonPriceChangeIssue.UNAVAILABLE
        )

    async def preview(
        self, request: OzonPriceChangeRequest, user_id: int, user_name: str
    ) -> OzonPriceChangeView:
        now = self.clock()
        operation = OzonPriceChangeOperation(
            id=uuid4(),
            user_id=user_id,
            user_name=user_name,
            request=request,
            state=OzonPriceChangeState.BLOCKED,
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(seconds=settings.ozon_price_change_preview_seconds),
        )
        evidence = None
        try:
            evidence = await self.evidence(request.article)
            prepared = plan(request, evidence)
            problem = issue(evidence, prepared, self.clock())
            state = OzonPriceChangeState.BLOCKED if problem else OzonPriceChangeState.PREPARED
            if (
                not problem
                and prepared
                and not prepared.changes_minimum
                and prepared.price == prepared.previous_price
            ):
                state = OzonPriceChangeState.UNCHANGED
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
                "ozon_price_change_preview_failed operation=%s store=%s article=%s stage=%s error=%s status=%s",
                operation.id,
                request.store,
                request.article,
                "seller_api" if evidence is None else "calculation",
                type(error).__name__,
                error.status if isinstance(error, OzonApiError) else None,
                extra=log_tags(request.store),
            )
            operation = operation.model_copy(
                update={
                    "evidence": evidence,
                    "issue": self.read_issue(error)
                    if evidence is None
                    else OzonPriceChangeIssue.PRICE_UNAVAILABLE,
                    "updated_at": self.clock(),
                }
            )
        await self.repository.create(operation)
        return self.view(operation)

    async def finish(
        self,
        operation: OzonPriceChangeOperation,
        state: OzonPriceChangeState,
        problem: OzonPriceChangeIssue | None = None,
    ) -> OzonPriceChangeOperation:
        updated = operation.model_copy(update={"state": state, "issue": problem, "updated_at": self.clock()})
        await self.repository.save(updated, release=state not in OZON_PRICE_CHANGE_PENDING)
        return updated

    async def begin(self, operation: OzonPriceChangeOperation) -> OzonPriceChangeStart:
        if operation.state != OzonPriceChangeState.PREPARED:
            return OzonPriceChangeStart(view=self.view(operation), start=False)
        try:
            return await self._begin(operation)
        except OzonPriceChangeBusyError:
            current = await self.repository.get(operation.id)
            if current.state != OzonPriceChangeState.PREPARED:
                return OzonPriceChangeStart(view=self.view(current), start=False)
            raise

    async def _begin(self, operation: OzonPriceChangeOperation) -> OzonPriceChangeStart:
        async with self.lock(operation.request.article):
            operation = await self.repository.get(operation.id)
            if operation.state != OzonPriceChangeState.PREPARED:
                return OzonPriceChangeStart(view=self.view(operation), start=False)
            if operation.expires_at <= self.clock():
                operation = await self.finish(
                    operation, OzonPriceChangeState.EXPIRED, OzonPriceChangeIssue.EXPIRED
                )
                return OzonPriceChangeStart(view=self.view(operation), start=False)
            checking = operation.model_copy(
                update={"state": OzonPriceChangeState.CHECKING, "updated_at": self.clock()}
            )
            if not await self.repository.claim(checking):
                raise OzonPriceChangeBusyError()
            return OzonPriceChangeStart(view=self.view(checking), start=True)

    async def execute(self, operation_id: UUID) -> None:
        while True:
            try:
                await self._run_confirmed(operation_id)
                return
            except OzonPriceChangeBusyError:
                await asyncio.sleep(LOCKS.retry_seconds)

    async def _run_confirmed(self, operation_id: UUID) -> None:
        operation = await self.repository.get(operation_id)
        async with self.lock(operation.request.article):
            operation = await self.repository.get(operation_id)
            if operation.state != OzonPriceChangeState.CHECKING:
                return
            try:
                await self._execute(operation)
            except asyncio.CancelledError:
                await asyncio.shield(self._interrupted(operation_id, OzonPriceChangeIssue.INTERRUPTED))
                raise
            except Exception as error:
                logger.exception("ozon_price_change_failed operation=%s", operation.id)
                await self._interrupted(operation_id, self.read_issue(error))
            finally:
                self.promotions.invalidate(operation.request.article)

    async def _interrupted(self, operation_id: UUID, problem: OzonPriceChangeIssue) -> None:
        operation = await self.repository.get(operation_id)
        if operation.state not in OZON_PRICE_CHANGE_PENDING:
            return
        if operation.minimum_verified_at and operation.price_sent_at is None:
            await self.finish(operation, OzonPriceChangeState.PARTIAL, problem)
        elif operation.sent_at:
            await self.finish(operation, OzonPriceChangeState.UNCERTAIN, OzonPriceChangeIssue.WRITE_UNCERTAIN)
        else:
            await self.finish(operation, OzonPriceChangeState.FAILED, problem)

    async def _execute(self, operation: OzonPriceChangeOperation) -> None:
        original, prepared = operation.evidence, operation.plan
        observed = await self.evidence(operation.request.article)
        operation = operation.model_copy(update={"observed": observed})
        if operation.expires_at <= self.clock():
            await self.finish(operation, OzonPriceChangeState.EXPIRED, OzonPriceChangeIssue.EXPIRED)
            return
        problem = issue(observed, prepared, self.clock())
        if problem or original is None or prepared is None or changed(original, observed):
            await self.finish(
                operation, OzonPriceChangeState.CHANGED, problem or OzonPriceChangeIssue.CHANGED
            )
            return
        change_price = prepared.price != prepared.previous_price
        if change_price and prepared.price != ruble_price(prepared.price):
            await self.finish(operation, OzonPriceChangeState.CHANGED, OzonPriceChangeIssue.CHANGED)
            return
        attempts = await self.repository.attempts(
            operation.request.store,
            operation.request.article,
            self.clock() - timedelta(seconds=OZON_PRICE_CHANGES.rate_window_seconds),
        )
        if attempts + int(change_price) + int(prepared.changes_minimum) > OZON_PRICE_CHANGES.updates_per_hour:
            await self.finish(operation, OzonPriceChangeState.BLOCKED, OzonPriceChangeIssue.RATE_LIMIT)
            return
        if prepared.changes_minimum:
            operation = await self._send(operation, minimum=True)
            operation = await self._poll(operation, settings.ozon_minimum_verify_attempts)
            if operation.state != OzonPriceChangeState.VERIFYING or not operation.minimum_verified_at:
                return
            self.promotions.invalidate(operation.request.article)
            observed = await self.evidence(operation.request.article)
            expected_prices = original.prices.price.model_copy(update={"min_price": prepared.min_price})
            expected = original.model_copy(
                update={"prices": original.prices.model_copy(update={"price": expected_prices})}
            )
            operation = operation.model_copy(update={"observed": observed})
            problem = issue(observed, prepared, self.clock())
            if problem or changed(expected, observed):
                await self.finish(
                    operation, OzonPriceChangeState.PARTIAL, problem or OzonPriceChangeIssue.CHANGED
                )
                return
        operation = await self._send(operation, minimum=False)
        await self._poll(operation, settings.ozon_price_change_verify_attempts)

    async def _send(self, operation: OzonPriceChangeOperation, *, minimum: bool) -> OzonPriceChangeOperation:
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
        now = self.clock()
        operation = operation.model_copy(
            update={
                "sent_at": operation.sent_at or now,
                "price_sent_at": None if minimum else now,
            }
        )
        operation = await self.finish(operation, OzonPriceChangeState.SENDING)
        rejected = (
            OzonPriceChangeState.PARTIAL if operation.minimum_verified_at else OzonPriceChangeState.REJECTED
        )
        try:
            receipt = await self.client.update(payload)
            item = receipt.result[0]
            if (
                len(receipt.result) != 1
                or item.product_id != original.identity.id
                or item.offer_id != operation.request.article
            ):
                raise ValueError("Unexpected price receipt identity")
            operation = operation.model_copy(update={"minimum_receipt" if minimum else "receipt": receipt})
            if item.errors or not item.updated:
                return await self.finish(operation, rejected, OzonPriceChangeIssue.REJECTED)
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
                    OzonPriceChangeIssue.RATE_LIMIT
                    if error.status == HTTPStatus.TOO_MANY_REQUESTS
                    else self.read_issue(error)
                )
                return await self.finish(operation, rejected, problem)
            return await self.finish(
                operation, OzonPriceChangeState.UNCERTAIN, OzonPriceChangeIssue.WRITE_UNCERTAIN
            )
        except (ValueError, IndexError, TimeoutError, httpx.TransportError):
            return await self.finish(
                operation, OzonPriceChangeState.UNCERTAIN, OzonPriceChangeIssue.WRITE_UNCERTAIN
            )
        return await self.finish(operation, OzonPriceChangeState.VERIFYING)

    async def _poll(self, operation: OzonPriceChangeOperation, attempts: int) -> OzonPriceChangeOperation:
        if operation.state not in OZON_PRICE_CHANGE_PENDING:
            return operation
        for attempt in range(attempts):
            operation = await self.verify(operation)
            if operation.state != OzonPriceChangeState.UNCERTAIN:
                break
            if attempt + 1 < attempts:
                await asyncio.sleep(settings.ozon_price_change_verify_interval_seconds)
        return operation

    async def verify(self, operation: OzonPriceChangeOperation) -> OzonPriceChangeOperation:
        original, prepared = operation.evidence, operation.plan
        try:
            if original is not None and prepared is not None:
                async with asyncio.timeout(settings.ozon_promotions_timeout_seconds):
                    prices = await self.client.price(operation.request.article, original.identity.id)
                if prices.product_id != original.identity.id or prices.offer_id != original.identity.offer_id:
                    raise ValueError("Unexpected price identity")
                observed = OzonPriceChangeEvidence(
                    identity=original.identity,
                    prices=prices,
                    promotions=self._unchecked_promotions(original.identity.id),
                    received_at=self.clock(),
                )
                operation = operation.model_copy(update={"observed": observed})
                if prepared.changes_minimum and operation.price_sent_at is None:
                    if (
                        prices.price.currency_code == prepared.currency
                        and prices.price.min_price == prepared.min_price
                    ):
                        operation = operation.model_copy(
                            update={"minimum_verified_at": operation.minimum_verified_at or self.clock()}
                        )
                        if (
                            prices.price.price != prepared.previous_price
                            or prices.price.old_price != prepared.old_price
                        ):
                            return await self.finish(
                                operation, OzonPriceChangeState.PARTIAL, OzonPriceChangeIssue.CHANGED
                            )
                        if prepared.price != prepared.previous_price:
                            return await self.finish(operation, OzonPriceChangeState.VERIFYING)
                        return await self._verified(operation, observed)
                elif confirmed_price(operation, prices):
                    return await self._verified(operation, observed)
        except Exception:
            logger.exception("ozon_price_change_verify_failed operation=%s", operation.id)
        return await self.finish(
            operation, OzonPriceChangeState.UNCERTAIN, OzonPriceChangeIssue.VERIFY_FAILED
        )

    async def _verified(
        self, operation: OzonPriceChangeOperation, observed: OzonPriceChangeEvidence
    ) -> OzonPriceChangeOperation:
        article, store = operation.request.article, operation.request.store
        try:
            async with asyncio.timeout(settings.ozon_promotions_timeout_seconds):
                promotions = await self.promotions.for_product(article, observed.identity.id)
            observed = observed.model_copy(update={"promotions": promotions})
        except Exception:
            logger.exception(
                "ozon_price_change_promotions_refresh_failed operation=%s store=%s article=%s",
                operation.id,
                store,
                article,
                extra=log_tags(store),
            )
        operation = operation.model_copy(update={"observed": observed})
        try:
            operation = operation.model_copy(update={"refreshed": await self.refresh(observed)})
        except Exception:
            logger.exception(
                "ozon_price_change_local_refresh_failed operation=%s store=%s article=%s",
                operation.id,
                store,
                article,
                extra=log_tags(store),
            )
        return await self.finish(operation, OzonPriceChangeState.SUCCEEDED)

    async def check(self, operation: OzonPriceChangeOperation) -> OzonPriceChangeView:
        if operation.state not in OZON_PRICE_CHANGE_PENDING:
            return self.view(operation)
        try:
            async with self.lock(operation.request.article):
                operation = await self.repository.get(operation.id)
                if operation.state not in OZON_PRICE_CHANGE_PENDING:
                    return self.view(operation)
                if operation.sent_at:
                    operation = await self.verify(operation)
                    if (
                        operation.state == OzonPriceChangeState.VERIFYING
                        and operation.minimum_verified_at
                        and operation.price_sent_at is None
                    ):
                        operation = await self.finish(
                            operation, OzonPriceChangeState.PARTIAL, OzonPriceChangeIssue.INTERRUPTED
                        )
                elif operation.expires_at <= self.clock():
                    operation = await self.finish(
                        operation, OzonPriceChangeState.FAILED, OzonPriceChangeIssue.INTERRUPTED
                    )
        except OzonPriceChangeBusyError:
            operation = await self.repository.get(operation.id)
        return self.view(operation)
