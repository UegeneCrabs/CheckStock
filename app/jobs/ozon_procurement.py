import asyncio
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from functools import partial
from time import monotonic

from app.container import ozon_procurement_service
from app.core.constants import JOBS, OZON_PROCUREMENT, TIME, JobStatus, ProcurementIssue
from app.dto.ozon_procurement import ProcurementError, ProcurementResult
from app.infrastructure.async_resources import AsyncResources
from app.jobs import async_locks
from app.jobs.locks import SyncJobBusyError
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


async def _guard(resources: AsyncResources, run_id: str, *, window: datetime | None = None) -> None:
    if not await _enabled(resources):
        raise ProcurementError(ProcurementIssue.DISABLED)
    if not await resources.jobs.owns_procurement(run_id):
        raise ProcurementError(ProcurementIssue.JOB_BUSY)
    if window is not None and _last_slot(local_now()) != window:
        raise ProcurementError(ProcurementIssue.STALE)


async def _run(
    resources: AsyncResources, window: datetime | None = None, *, run_id: str | None = None
) -> ProcurementResult:
    day = (window or _last_slot(local_now())).date() - timedelta(days=1)
    guard = partial(_guard, resources, run_id) if run_id is not None else None
    return await ozon_procurement_service(resources).run(day, guard=guard)


async def operator_supplement(
    resources: AsyncResources, day: date, required_token: str, required_checksum: str
) -> ProcurementResult:
    name = JOBS.ozon_procurement.name
    try:
        async with async_locks.hold(name, resources.database):
            return await _supplement_locked(resources, day, required_token, required_checksum)
    except SyncJobBusyError as exc:
        raise ProcurementError(ProcurementIssue.JOB_BUSY) from exc


async def _supplement_locked(
    resources: AsyncResources, day: date, required_token: str, required_checksum: str
) -> ProcurementResult:
    window = _last_slot(local_now())
    if not await _enabled(resources):
        raise ProcurementError(ProcurementIssue.DISABLED)
    if day != window.date() - timedelta(days=1) or not required_token or not required_checksum:
        raise ProcurementError(ProcurementIssue.STALE)
    following = _next_run(window)
    await resources.jobs.check_procurement_queue(following)
    service = ozon_procurement_service(resources)
    version = await service.sheet.read(day)
    if (
        not version
        or version.day != day
        or version.status != JobStatus.PARTIAL
        or version.token != required_token
        or version.checksum != required_checksum
    ):
        raise ProcurementError(ProcurementIssue.STALE)
    now = local_now().astimezone(UTC)
    if _last_slot(now) != window:
        raise ProcurementError(ProcurementIssue.STALE)
    run_id = await resources.jobs.begin_procurement_supplement(now, window, following)
    started = monotonic()
    try:
        guard = partial(_guard, resources, run_id, window=window)
        await guard()
        result = await service.run(
            day, required_token=required_token, required_checksum=required_checksum, guard=guard
        )
    except Exception as exc:
        reason = exc.code if isinstance(exc, ProcurementError) else ProcurementIssue.UNKNOWN
        result = ProcurementResult(status=JobStatus.ERROR, has_partial=True, error=f"{reason} {day}")
    await resources.jobs.finish(
        JOBS.ozon_procurement.name,
        run_id,
        finished_at=local_now().astimezone(UTC),
        duration_ms=max(0, round((monotonic() - started) * TIME.milliseconds_per_second)),
        error=None,
        next_run_at=following,
        procurement=result,
    )
    return result


async def run_attempt(
    resources: AsyncResources, started_at: datetime, *, run_id: str, resuming: bool, enabled: bool
) -> ProcurementResult:
    window = _last_slot(started_at)
    day = window.date() - timedelta(days=1)
    try:
        if not resuming:
            return await _run(resources, window, run_id=run_id)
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
