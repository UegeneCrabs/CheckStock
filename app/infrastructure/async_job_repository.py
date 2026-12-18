from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.constants import (
    JOBS,
    OZON_PROCUREMENT,
    SCHEDULER,
    JobStatus,
    JobTrigger,
    ProcurementIssue,
)
from app.core.export_journal import diagnostic
from app.dto.jobs import JobSchedule, SyncJobSetting
from app.dto.ozon_procurement import ProcurementError, ProcurementFailure, ProcurementResult
from app.infrastructure.async_database import AsyncDatabase, table_for, upsert
from app.infrastructure.orm import (
    ActivityLogRecord,
    SyncJobRunRecord,
    SyncJobScheduleRecord,
    SyncJobSettingRecord,
    SyncJobStateRecord,
)

STATES = table_for(SyncJobStateRecord)
RUNS = table_for(SyncJobRunRecord)
SCHEDULES = table_for(SyncJobScheduleRecord)
SETTINGS = table_for(SyncJobSettingRecord)


class AsyncJobRepository:
    def __init__(self, database: AsyncDatabase):
        self.database = database

    async def settings(self, name: str) -> tuple[SyncJobSetting, ...]:
        names = (
            (JOBS.ozon_advertising.name, name) if name == JOBS.ozon_advertising_breakdown.name else (name,)
        )
        async with self.database.transaction() as connection:
            rows = await connection.execute(select(SETTINGS).where(SETTINGS.c.name.in_(names)))
            return tuple(
                SyncJobSetting(
                    store_slug=row["store_slug"], marketplace=row["marketplace"], enabled=bool(row["enabled"])
                )
                for row in sorted(rows.mappings(), key=lambda row: row["name"] == name)
            )

    async def log_action(self, user_id: int, user_name: str, title: str, now: datetime) -> None:
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                table_for(ActivityLogRecord)
                .insert()
                .values(
                    user_id=user_id,
                    user_name=user_name,
                    action="Запущена выгрузка вручную",
                    details=title,
                    created_at=now.isoformat(),
                )
            )

    async def _next_run(self, connection: AsyncConnection, name: str, planned: str, now: str) -> None:
        await connection.execute(
            upsert(
                connection,
                STATES,
                {
                    "name": name,
                    "next_run_at": planned,
                    "updated_at": now,
                },
                ("name",),
            )
        )

    async def ensure(self, name: str, initial: datetime, now: datetime) -> JobSchedule:
        async with self.database.transaction(write=True) as connection:
            row = (
                (await connection.execute(select(SCHEDULES).where(SCHEDULES.c.name == name)))
                .mappings()
                .first()
            )
            if row:
                return JobSchedule(
                    name=row["name"],
                    next_run_at=row["next_run_at"],
                    attempt_number=row["attempt_number"],
                    active_run_id=row["active_run_id"],
                    updated_at=row["updated_at"],
                )
            previous = (
                await connection.execute(select(STATES.c.next_run_at).where(STATES.c.name == name))
            ).scalar()
            try:
                planned = datetime.fromisoformat(previous) if previous else initial
                if planned.tzinfo is None:
                    planned = planned.replace(tzinfo=UTC)
            except (TypeError, ValueError):
                planned = initial
            schedule = JobSchedule(
                name=name,
                next_run_at=planned.astimezone(UTC).isoformat(),
                attempt_number=0,
                active_run_id=None,
                updated_at=now.isoformat(),
            )
            await connection.execute(SCHEDULES.insert().values(**asdict(schedule)))
            await self._next_run(connection, name, schedule.next_run_at, now.isoformat())
            return schedule

    async def _started(
        self, connection: AsyncConnection, name: str, trigger: JobTrigger, now: datetime, run_id: str
    ) -> None:
        stamp = now.isoformat()
        await connection.execute(
            upsert(
                connection,
                STATES,
                {
                    "name": name,
                    "last_trigger": trigger.value,
                    "status": JobStatus.RUNNING.value,
                    "last_started_at": stamp,
                    "last_finished_at": None,
                    "duration_ms": None,
                    "error": None,
                    "updated_at": stamp,
                },
                ("name",),
            )
        )
        await connection.execute(
            RUNS.insert().values(
                id=run_id,
                name=name,
                trigger=trigger.value,
                status=JobStatus.RUNNING.value,
                started_at=stamp,
            )
        )
        await connection.execute(
            delete(RUNS).where(
                RUNS.c.started_at < (now - timedelta(days=SCHEDULER.job_run_retention_days)).isoformat(),
                RUNS.c.id.not_in(
                    select(SCHEDULES.c.active_run_id).where(SCHEDULES.c.active_run_id.is_not(None))
                ),
            )
        )

    async def begin(self, schedule: JobSchedule, now: datetime) -> str | None:
        run_id = uuid4().hex
        async with self.database.transaction(write=True) as connection:
            result = await connection.execute(
                update(SCHEDULES)
                .where(
                    SCHEDULES.c.name == schedule.name,
                    SCHEDULES.c.active_run_id.is_(None),
                    SCHEDULES.c.next_run_at == schedule.next_run_at,
                    SCHEDULES.c.attempt_number == schedule.attempt_number,
                )
                .values(
                    active_run_id=run_id,
                    attempt_number=SCHEDULES.c.attempt_number + 1,
                    updated_at=now.isoformat(),
                )
            )
            if result.rowcount != 1:
                return None
            await self._started(connection, schedule.name, JobTrigger.SCHEDULED, now, run_id)
        return run_id

    async def start_manual(self, name: str, now: datetime) -> str:
        run_id = uuid4().hex
        async with self.database.transaction(write=True) as connection:
            await self._started(connection, name, JobTrigger.MANUAL, now, run_id)
        return run_id

    async def owns_procurement(self, run_id: str) -> bool:
        name = JOBS.ozon_procurement.name
        query = (
            select(RUNS.c.id)
            .join(SCHEDULES, SCHEDULES.c.active_run_id == RUNS.c.id)
            .join(STATES, STATES.c.name == SCHEDULES.c.name)
            .where(
                SCHEDULES.c.name == name,
                RUNS.c.name == name,
                RUNS.c.id == run_id,
                RUNS.c.status == JobStatus.RUNNING,
                STATES.c.status == JobStatus.RUNNING,
                STATES.c.last_started_at == RUNS.c.started_at,
            )
        )
        async with self.database.transaction() as connection:
            return await connection.scalar(query) is not None

    async def _procurement_queue(
        self, connection: AsyncConnection, following: datetime, *, claim: bool
    ) -> None:
        name = JOBS.ozon_procurement.name
        query = (
            select(SCHEDULES, STATES.c.status)
            .join(STATES, STATES.c.name == SCHEDULES.c.name)
            .where(SCHEDULES.c.name == name)
        )
        schedule = (await connection.execute(query.with_for_update() if claim else query)).one_or_none()
        if schedule is None:
            raise ProcurementError(ProcurementIssue.RETRIES)
        active = await connection.scalar(
            select(RUNS.c.id).where(RUNS.c.name == name, RUNS.c.status == JobStatus.RUNNING).limit(1)
        )
        if schedule.active_run_id or schedule.status == JobStatus.RUNNING or active:
            raise ProcurementError(ProcurementIssue.JOB_BUSY)
        if schedule.attempt_number or datetime.fromisoformat(schedule.next_run_at) != following:
            raise ProcurementError(ProcurementIssue.RETRIES)

    async def check_procurement_queue(self, following: datetime) -> None:
        async with self.database.transaction() as connection:
            await self._procurement_queue(connection, following, claim=False)

    async def begin_procurement_supplement(self, now: datetime, window: datetime, following: datetime) -> str:
        name = JOBS.ozon_procurement.name
        run_id = uuid4().hex
        async with self.database.transaction(write=True) as connection:
            await self._procurement_queue(connection, following, claim=True)
            attempts = await connection.execute(
                select(RUNS.c.trigger, RUNS.c.status, RUNS.c.error).where(
                    RUNS.c.name == name,
                    RUNS.c.started_at >= window.astimezone(UTC).isoformat(),
                    RUNS.c.started_at < following.isoformat(),
                    RUNS.c.finished_at.is_not(None),
                )
            )
            automatic = 0
            had_partial = False
            for row in attempts:
                if row.status == JobStatus.SUCCESS:
                    raise ProcurementError(ProcurementIssue.STALE)
                if row.trigger == JobTrigger.SCHEDULED:
                    automatic += 1
                    if row.status == JobStatus.PARTIAL or ProcurementFailure.from_history(row.error):
                        had_partial = True
            if automatic < 1 + len(OZON_PROCUREMENT.retry_delays) + int(had_partial):
                raise ProcurementError(ProcurementIssue.RETRIES)
            await connection.execute(
                update(SCHEDULES)
                .where(SCHEDULES.c.name == name)
                .values(active_run_id=run_id, updated_at=now.isoformat())
            )
            await self._started(connection, name, JobTrigger.MANUAL, now, run_id)
        return run_id

    async def had_partial_procurement(
        self, since: datetime, *, completed_since: datetime | None = None
    ) -> bool:
        query = select(RUNS.c.status, RUNS.c.error).where(
            RUNS.c.name == JOBS.ozon_procurement.name,
            RUNS.c.status.in_((JobStatus.PARTIAL.value, JobStatus.ERROR.value)),
            RUNS.c.started_at >= since.astimezone(UTC).isoformat(),
        )
        if completed_since is not None:
            query = query.where(RUNS.c.finished_at >= completed_since.astimezone(UTC).isoformat())
        async with self.database.transaction() as connection:
            rows = await connection.execute(query)
            return any(
                row.status == JobStatus.PARTIAL or ProcurementFailure.from_history(row.error) is not None
                for row in rows
            )

    async def _finished(
        self,
        connection: AsyncConnection,
        name: str,
        run_id: str,
        now: datetime,
        duration_ms: int,
        error: str | None,
        procurement: ProcurementResult | None = None,
    ) -> None:
        stamp = now.isoformat()
        status = (JobStatus.SUCCESS if error is None else JobStatus.ERROR).value
        success_time = stamp
        if name == JOBS.ozon_procurement.name and procurement is not None:
            status = procurement.status.value
            error = procurement.error or procurement.diagnostic
            if procurement.status == JobStatus.ERROR and procurement.has_partial and error:
                error = ProcurementFailure(published=JobStatus.PARTIAL, reason=error).model_dump_json()
            if procurement.published_at:
                success_time = procurement.published_at.astimezone(UTC).isoformat()
        await connection.execute(
            update(STATES)
            .where(
                STATES.c.name == name,
                STATES.c.last_started_at
                == select(RUNS.c.started_at).where(RUNS.c.id == run_id).scalar_subquery(),
            )
            .values(
                status=status,
                last_finished_at=stamp,
                duration_ms=duration_ms,
                error=error,
                updated_at=stamp,
                last_success_at=success_time if status == JobStatus.SUCCESS else STATES.c.last_success_at,
            )
        )
        await connection.execute(
            update(RUNS)
            .where(RUNS.c.id == run_id)
            .values(
                status=status,
                finished_at=stamp,
                duration_ms=duration_ms,
                error=error,
            )
        )

    async def finish(
        self,
        name: str,
        run_id: str,
        *,
        finished_at: datetime,
        duration_ms: int,
        error: str | None,
        next_run_at: datetime | None = None,
        attempt_number: int = 0,
        procurement: ProcurementResult | None = None,
    ) -> None:
        async with self.database.transaction(write=True) as connection:
            if next_run_at is not None:
                updated = await connection.execute(
                    update(SCHEDULES)
                    .where(
                        SCHEDULES.c.name == name,
                        SCHEDULES.c.active_run_id == run_id,
                    )
                    .values(
                        active_run_id=None,
                        next_run_at=next_run_at.isoformat(),
                        attempt_number=attempt_number,
                        updated_at=finished_at.isoformat(),
                    )
                )
                if updated.rowcount != 1:
                    raise RuntimeError(f"Scheduled run ownership changed: {name}/{run_id}")
                await self._next_run(connection, name, next_run_at.isoformat(), finished_at.isoformat())
            await self._finished(connection, name, run_id, finished_at, duration_ms, error, procurement)
        if error is not None:
            diagnostic(
                "sync_job_failed",
                job=name,
                run_id=run_id,
                duration_ms=duration_ms,
                trigger=JobTrigger.SCHEDULED if next_run_at is not None else JobTrigger.MANUAL,
                attempt_number=attempt_number,
                next_run_at=next_run_at,
                detail=error,
            )

    async def defer(self, name: str, planned: datetime, now: datetime) -> None:
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                update(SCHEDULES)
                .where(
                    SCHEDULES.c.name == name,
                    SCHEDULES.c.active_run_id.is_(None),
                )
                .values(next_run_at=planned.isoformat(), attempt_number=0, updated_at=now.isoformat())
            )
            await self._next_run(connection, name, planned.isoformat(), now.isoformat())
