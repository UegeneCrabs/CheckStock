from datetime import UTC, date, datetime, timedelta
from hashlib import sha256

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.constants import DatabaseDialect
from app.dto.ozon_procurement import RecoveryReport
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.ozon_list_revision import RevisionReader
from app.infrastructure.ozon_procurement_orm import ProcurementPublicationRecord, ProcurementRecoveryRecord

OPS = table_for(ProcurementRecoveryRecord)
PUBLICATIONS = table_for(ProcurementPublicationRecord)


async def _lock(connection: AsyncConnection) -> None:
    if connection.dialect.name == DatabaseDialect.POSTGRESQL:
        await connection.exec_driver_sql("LOCK TABLE ozon_procurement_recovery IN SHARE ROW EXCLUSIVE MODE")


class RecoveryRepository:
    def __init__(self, database: AsyncDatabase, revision: RevisionReader):
        self.database = database
        self.revision = revision

    async def stamp(self) -> str:
        return sha256(repr(await self.revision()).encode()).hexdigest()

    async def get(self, version: str) -> RecoveryReport | None:
        async with self.database.transaction() as connection:
            payload = await connection.scalar(
                select(OPS.c.payload).where(OPS.c.operation == version, OPS.c.cancelled == 0)
            )
        return RecoveryReport.model_validate_json(payload) if payload else None

    async def save(self, report: RecoveryReport, stamp: str) -> RecoveryReport:
        async with self.database.transaction(write=True) as connection:
            await _lock(connection)
            previous = (
                await connection.execute(select(OPS).where(OPS.c.operation == report.version))
            ).one_or_none()
            if previous:
                if previous.cancelled:
                    raise ValueError("Cancelled operation")
                return RecoveryReport.model_validate_json(previous.payload)
            if connection.dialect.name == DatabaseDialect.POSTGRESQL:
                await connection.exec_driver_sql(
                    "LOCK TABLE ozon_cache_source_revisions IN SHARE ROW EXCLUSIVE MODE"
                )
            if stamp != await self.stamp():
                raise ValueError("Stale recovery input")
            await connection.execute(
                OPS.insert().values(
                    operation=report.version,
                    created_at=datetime.now(UTC).isoformat(),
                    day=report.day.isoformat(),
                    payload=report.model_dump_json(),
                )
            )
        return report

    async def cancel(self, day: date, stores: tuple[str, ...], version: str) -> None:
        async with self.database.transaction(write=True) as connection:
            await _lock(connection)
            op = (
                await connection.execute(
                    select(OPS)
                    .where(OPS.c.operation == version, OPS.c.day == day.isoformat())
                    .with_for_update()
                )
            ).one_or_none()
            if not op or RecoveryReport.model_validate_json(op.payload).stores != stores:
                raise ValueError("Operation outside approved scope")
            references = await connection.scalars(
                select(PUBLICATIONS.c.operations).where(
                    PUBLICATIONS.c.day.in_((day.isoformat(), (day + timedelta(days=1)).isoformat()))
                )
            )
            if any(version in ops.split(",") for ops in references):
                raise ValueError("Operation reserved for publication")
            await connection.execute(OPS.update().where(OPS.c.operation == version).values(cancelled=1))
