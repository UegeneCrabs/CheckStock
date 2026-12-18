import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.container import ozon_procurement_service
from app.core.constants import JOBS, OZON_PROCUREMENT, TIME, JobStatus, ProcurementIssue
from app.dto.ozon_procurement import ProcurementResult
from app.infrastructure.async_resources import AsyncResources
from app.jobs.scheduling import AsyncBackgroundJob
from app.jobs.settings import configuration_from_rows


def local_now() -> datetime:
    return datetime.now(TIME.moscow_timezone)


def _slot(now: datetime) -> datetime:
    return now.astimezone(TIME.moscow_timezone).replace(
        hour=OZON_PROCUREMENT.hour_msk, minute=0, second=0, microsecond=0
    )


def _next_run(now: datetime) -> datetime:
    return (_last_slot(now) + timedelta(days=1)).astimezone(UTC)


def _delay() -> float:
    now = local_now()
    return (_next_run(now) - now).total_seconds()


def _align(planned: datetime, now: datetime) -> datetime:
    slot = _slot(now)
    if now < slot and planned >= now:
        return slot.astimezone(UTC)
    return planned


async def _enabled(resources: AsyncResources) -> bool:
    name = JOBS.ozon_procurement.name
    config = configuration_from_rows(name, await resources.jobs.settings(name))
    return config.effective_enabled


def _last_slot(now: datetime) -> datetime:
    slot = _slot(now)
    return slot if now >= slot else slot - timedelta(days=1)


async def _run(resources: AsyncResources, window: datetime | None = None) -> ProcurementResult:
    day = (window or _last_slot(local_now())).date() - timedelta(days=1)
    return await ozon_procurement_service(resources).run(day)


async def run_attempt(
    resources: AsyncResources, started_at: datetime, *, resuming: bool, enabled: bool
) -> ProcurementResult:
    window = _last_slot(started_at)
    day = window.date() - timedelta(days=1)
    try:
        if not resuming:
            return await _run(resources, window)
        if enabled:
            recovered = await ozon_procurement_service(resources).recover(day, started_at)
            if recovered is not None:
                if (
                    recovered.status == JobStatus.PARTIAL
                    and recovered.published_at == started_at
                    and await resources.jobs.had_partial_procurement(window, completed_since=started_at)
                ):
                    return ProcurementResult(
                        status=JobStatus.ERROR, error=f"{ProcurementIssue.UNKNOWN} {day}", has_partial=True
                    )
                return recovered
        return ProcurementResult(status=JobStatus.ERROR, error=f"{ProcurementIssue.UNKNOWN} {day}")
    except Exception as exc:
        raise RuntimeError(f"{day.isoformat()} {type(exc).__name__}") from None


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcurementSchedule:
    due: datetime
    attempt: int = 0


async def next_attempt(
    resources: AsyncResources,
    result: ProcurementResult,
    *,
    started_at: datetime,
    finished: datetime,
    attempt: int,
    enabled: bool,
) -> ProcurementSchedule:
    regular = ProcurementSchedule(due=_next_run(finished))
    if not enabled:
        return regular
    window = _last_slot(started_at)
    if _last_slot(finished) > window:
        return ProcurementSchedule(due=finished)
    if result.status == JobStatus.SUCCESS:
        return regular
    delays = OZON_PROCUREMENT.retry_delays
    if 0 < attempt <= len(delays):
        delay = delays[attempt - 1]
    elif attempt == len(delays) + 1 and (
        result.status == JobStatus.PARTIAL
        or result.has_partial
        or await resources.jobs.had_partial_procurement(window)
    ):
        delay = OZON_PROCUREMENT.pending_retry_seconds
    else:
        return regular
    return ProcurementSchedule(due=finished + timedelta(seconds=delay), attempt=attempt)


def job(ready: asyncio.Event | None = None) -> AsyncBackgroundJob:
    return AsyncBackgroundJob(
        JOBS.ozon_procurement.name,
        _run,
        _delay,
        ready_event=ready,
        is_enabled=_enabled,
        retry_delays=OZON_PROCUREMENT.retry_delays,
        align_scheduled_run=_align,
        retry_window_start=_last_slot,
        run_in_window=_run,
        next_scheduled_run=_next_run,
    )
