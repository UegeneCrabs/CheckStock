import asyncio
from collections import defaultdict
from dataclasses import dataclass, field
from functools import partial

from app.application.ozon_price_recovery import PriceRecovery
from app.config import settings
from app.container import ozon_price_change_service
from app.core.constants import JOBS, OzonPriceChangeState, PriceConflict
from app.core.logging_config import log_tags, tagged_logger
from app.dto.ozon_price_changes import PriceCandidate, PriceRecoveryResult
from app.infrastructure.async_resources import AsyncResources
from app.infrastructure.ozon_price_changes_repository import OzonPriceChangeRepository
from app.jobs import ozon, scheduling
from app.jobs.scheduling import AsyncBackgroundJob

logger = tagged_logger(__name__, "ozon", "price_recovery")


@dataclass(frozen=True, slots=True, kw_only=True)
class RecoveryJobResult:
    error: str | None = None


@dataclass(slots=True, kw_only=True)
class StoreRecovery:
    store: str
    recovery: PriceRecovery | None = None
    reads: list[PriceCandidate] = field(default_factory=list)
    checked: int = 0
    confirmed: int = 0
    closed: int = 0
    busy: int = 0
    conflicts: set[str] = field(default_factory=set)
    overdue: int = 0
    oldest: float = 0
    failed: int = 0

    def record(self, candidate: PriceCandidate, result: PriceRecoveryResult, *, remote: bool) -> None:
        if result.conflict:
            if candidate.article in self.conflicts:
                return
            self.conflicts.add(candidate.article)
            logger.warning(
                "ozon_price_recovery_conflict job=%s reason=%s",
                JOBS.ozon_price_recovery.name,
                result.conflict,
                extra=log_tags(self.store),
            )
        if not remote:
            self.checked += 1
            if result.needs_read:
                self.reads.append(candidate)
        self.confirmed += int(result.state == OzonPriceChangeState.SUCCEEDED)
        self.closed += int(result.state == OzonPriceChangeState.CLOSED_UNCONFIRMED)
        self.busy += int(result.busy)
        self.failed += int(result.failed)
        if result.overdue_seconds is not None:
            self.overdue += 1
            self.oldest = max(self.oldest, result.overdue_seconds)

    async def process(
        self,
        resources: AsyncResources,
        candidates: list[PriceCandidate],
        slots: asyncio.Semaphore,
        *,
        remote: bool,
    ) -> None:
        for candidate in candidates:
            try:
                async with slots:
                    if self.recovery is None:
                        self.recovery = ozon_price_change_service(resources, self.store).recovery
                    result = await self.recovery.recover(candidate, remote=remote)
            except Exception as error:
                logger.warning(
                    "ozon_price_recovery_failed job=%s error_type=%s",
                    JOBS.ozon_price_recovery.name,
                    type(error).__name__,
                    extra=log_tags(self.store),
                )
                result = PriceRecoveryResult(failed=True)
            self.record(candidate, result, remote=remote)

    def report(self) -> None:
        logger.info(
            "ozon_price_recovery_summary job=%s checked=%s confirmed=%s closed_unconfirmed=%s "
            "busy=%s conflicts=%s overdue=%s oldest_overdue_seconds=%s failed=%s",
            JOBS.ozon_price_recovery.name,
            self.checked,
            self.confirmed,
            self.closed,
            self.busy,
            len(self.conflicts),
            self.overdue,
            int(self.oldest),
            self.failed,
            extra=log_tags(self.store),
        )


async def run(resources: AsyncResources) -> RecoveryJobResult:
    repository = OzonPriceChangeRepository(resources.database)
    stores: dict[str, StoreRecovery] = {}
    slots = asyncio.Semaphore(settings.ozon_price_recovery_concurrency)
    cursor = None
    while True:
        try:
            page = await repository.candidates(cursor, settings.ozon_price_recovery_batch_size)
        except Exception as error:
            logger.warning(
                "ozon_price_recovery_scan_failed job=%s error_type=%s",
                JOBS.ozon_price_recovery.name,
                type(error).__name__,
            )
            return RecoveryJobResult(error="ozon_price_recovery_scan_failed")
        if not page:
            break
        batches: dict[str, list[PriceCandidate]] = defaultdict(list)
        for candidate in page:
            if candidate.store not in stores:
                try:
                    log_tags(candidate.store)
                except ValueError:
                    logger.warning(
                        "ozon_price_recovery_conflict job=%s reason=%s",
                        JOBS.ozon_price_recovery.name,
                        PriceConflict.PAYLOAD,
                    )
                    continue
                stores[candidate.store] = StoreRecovery(store=candidate.store)
            batches[candidate.store].append(candidate)
        async with asyncio.TaskGroup() as group:
            for store, candidates in batches.items():
                group.create_task(stores[store].process(resources, candidates, slots, remote=False))
        cursor = page[-1]
    try:
        async with asyncio.timeout(settings.ozon_price_recovery_budget_seconds), asyncio.TaskGroup() as group:
            for summary in stores.values():
                if summary.reads:
                    group.create_task(summary.process(resources, summary.reads, slots, remote=True))
    except TimeoutError:
        logger.warning("ozon_price_recovery_budget_exhausted job=%s", JOBS.ozon_price_recovery.name)
    for summary in stores.values():
        summary.report()
    return RecoveryJobResult()


def job() -> AsyncBackgroundJob:
    return AsyncBackgroundJob(
        JOBS.ozon_price_recovery.name,
        run,
        lambda: settings.ozon_price_recovery_interval_seconds,
        interval_from_start=True,
        startup_at=scheduling._now(),
        is_enabled=partial(ozon.enabled, JOBS.ozon_price_recovery.name),
    )
