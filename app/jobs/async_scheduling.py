import logging
from datetime import datetime, timedelta
from time import monotonic

from app.core.constants import (
    JOBS,
    SCHEDULER,
    TIME,
    JobStatus,
)
from app.core.logging_config import log_tags, tagged_logger
from app.dto.ozon_procurement import ProcurementResult
from app.infrastructure.async_resources import AsyncResources
from app.jobs import async_locks, scheduling
from app.jobs.scheduling import AsyncBackgroundJob
from app.jobs.tracking import exception_error

logger = tagged_logger(__name__, "jobs", "async_scheduling")


def _advance(job: AsyncBackgroundJob, planned: datetime, now: datetime, updated_at: str) -> bool:
    if planned <= now:
        return False
    if job.startup_at is not None and datetime.fromisoformat(updated_at) < job.startup_at:
        return True
    capped = (JOBS.ozon_orders.name, JOBS.ozon_advertising_breakdown.name, JOBS.ozon_price_recovery.name)
    return job.name in capped and planned > now + timedelta(seconds=job.next_delay())


async def _run_procurement(
    resources: AsyncResources,
    run_id: str,
    started_at: datetime,
    attempt: int,
    *,
    resuming: bool = False,
    enabled: bool = True,
) -> datetime:
    from app.jobs import ozon_procurement

    name = JOBS.ozon_procurement.name
    started = monotonic()
    try:
        result = await ozon_procurement.run_attempt(
            resources, started_at, run_id=run_id, resuming=resuming, enabled=enabled
        )
    except Exception as exc:
        result = ProcurementResult(status=JobStatus.ERROR, error=exception_error(exc))
        logger.exception("background_job_failed job=%s attempt=%s", name, attempt, extra=log_tags(name))
    finished = scheduling._now()
    elapsed = max(0, round((monotonic() - started) * TIME.milliseconds_per_second))
    following = await ozon_procurement.next_attempt(
        resources, result, started_at=started_at, finished=finished, attempt=attempt, enabled=enabled
    )
    await resources.jobs.finish(
        name,
        run_id,
        finished_at=finished,
        duration_ms=elapsed,
        error=result.error if result.status == JobStatus.ERROR else None,
        next_run_at=following.due,
        attempt_number=following.attempt,
        procurement=result,
    )
    logger.log(
        logging.WARNING if result.status == JobStatus.ERROR else logging.INFO,
        "background_job_finished job=%s attempt=%s status=%s next_run=%s error=%s",
        name,
        attempt,
        result.status.value,
        following.due.isoformat(),
        result.error,
        extra=log_tags(name),
    )
    return following.due


async def run_scheduled_step(job: AsyncBackgroundJob, resources: AsyncResources) -> datetime:
    async with async_locks.hold(job.name, resources.database):
        now = scheduling._now()
        repository = resources.jobs
        schedule = await repository.ensure(job.name, now + timedelta(seconds=job.startup_delay_seconds), now)
        planned = datetime.fromisoformat(schedule.next_run_at)
        attempt = schedule.attempt_number
        window = job.retry_window_start(now) if job.retry_window_start is not None else None
        expired = attempt > 0 and window is not None and datetime.fromisoformat(schedule.updated_at) < window
        if expired and not schedule.active_run_id:
            await repository.defer(job.name, now, now)
            schedule = await repository.ensure(job.name, now, now)
            planned, attempt = now, 0
        elif job.align_scheduled_run and not schedule.active_run_id and not attempt:
            aligned = job.align_scheduled_run(planned, now)
            if aligned != planned:
                await repository.defer(job.name, aligned, now)
                return aligned
        if not schedule.active_run_id and not attempt and _advance(job, planned, now, schedule.updated_at):
            await repository.defer(job.name, now, now)
            schedule = await repository.ensure(job.name, now, now)
            planned = now
        if not schedule.active_run_id and not attempt and planned > now:
            return planned
        enabled = job.is_enabled is None or await job.is_enabled(resources)
        if schedule.active_run_id:
            if job.name == JOBS.ozon_procurement.name:
                return await _run_procurement(
                    resources,
                    schedule.active_run_id,
                    datetime.fromisoformat(schedule.updated_at),
                    attempt,
                    resuming=True,
                    enabled=enabled,
                )
            error: str | None = "Предыдущая автоматическая попытка прервана до сохранения результата"
            if not enabled:
                next_run, retry = scheduling._regular_next(job, now), 0
            elif expired:
                next_run, retry = now, 0
            elif job.retry_delays:
                next_run, retry = scheduling._next_attempt(job, now, attempt, error, 0)
            else:
                next_run, retry = now, 0
            await repository.finish(
                job.name,
                schedule.active_run_id,
                finished_at=now,
                duration_ms=0,
                error=error,
                next_run_at=next_run,
                attempt_number=retry,
            )
            logger.warning(
                "scheduled_run_interrupted job=%s attempt=%s", job.name, attempt, extra=log_tags(job.name)
            )
            return next_run
        if not enabled:
            next_run = scheduling._regular_next(job, now)
            await repository.defer(job.name, next_run, now)
            return next_run
        if planned > now:
            return planned
        run_id = await repository.begin(schedule, now)
        if run_id is None:
            return now + timedelta(seconds=SCHEDULER.poll_seconds)
        if job.name == JOBS.ozon_procurement.name:
            return await _run_procurement(resources, run_id, now, attempt + 1)
        started = monotonic()
        attempt += 1
        try:
            if window is not None and job.run_in_window is not None:
                result = await job.run_in_window(resources, window)
            else:
                result = await job.callback(resources)
            error = result.error
        except Exception as exc:
            error = exception_error(exc)
            logger.exception(
                "background_job_failed job=%s attempt=%s", job.name, attempt, extra=log_tags(job.name)
            )
        elapsed = monotonic() - started
        finished = scheduling._now()
        if (
            window is not None
            and job.retry_window_start is not None
            and job.retry_window_start(finished) > window
        ):
            next_run, retry = finished, 0
        else:
            next_run, retry = scheduling._next_attempt(job, finished, attempt, error, elapsed)
        await repository.finish(
            job.name,
            run_id,
            finished_at=finished,
            duration_ms=max(0, round(elapsed * TIME.milliseconds_per_second)),
            error=error,
            next_run_at=next_run,
            attempt_number=retry,
        )
        logger.log(
            logging.WARNING if error else logging.INFO,
            "background_job_finished job=%s attempt=%s next_run=%s error=%s",
            job.name,
            attempt,
            next_run.isoformat(),
            error,
            extra=log_tags(job.name),
        )
        return next_run
