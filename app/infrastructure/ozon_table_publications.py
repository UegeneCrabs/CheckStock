from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256

from pydantic import TypeAdapter
from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncConnection

from app.application.json_representation import JsonBytes
from app.application.loading_cache import CacheInvalidated
from app.application.ozon_cache_revision import ReportRevision
from app.core.constants import OZON_REPORTS, DatabaseDialect
from app.dto.ozon_economics import OzonReportPublication
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.ozon_cabinet_orm import OzonReportSnapshotRecord

_revision_json = TypeAdapter(ReportRevision)
_table = table_for(OzonReportSnapshotRecord)


@dataclass(frozen=True, slots=True, kw_only=True)
class TableSnapshot(JsonBytes):
    publication: OzonReportPublication


class OzonTablePublications:
    def __init__(self, database: AsyncDatabase) -> None:
        self.database = database

    async def latest(self, scope: str) -> OzonReportPublication | None:
        c = _table.c
        async with self.database.transaction() as connection:
            row = (
                await connection.execute(select(c.version, c.published_at).where(c.scope == scope))
            ).first()
        return OzonReportPublication.model_validate(row._mapping) if row else None

    async def snapshot(self, scope: str) -> TableSnapshot | None:
        async with self.database.transaction() as connection:
            return await self._read(connection, scope)

    @staticmethod
    async def _read(
        connection: AsyncConnection, scope: str, source: str | None = None
    ) -> TableSnapshot | None:
        c = _table.c
        row = (
            await connection.execute(
                select(c.source, c.version, c.published_at, c.payload, c.identity_size).where(
                    c.scope == scope
                )
            )
        ).first()
        if row is None:
            return None
        if source is not None and row.source != source:
            raise CacheInvalidated
        return TableSnapshot(
            b"" if row.identity_size else row.payload,
            row.payload if row.identity_size else b"",
            row.identity_size,
            publication=OzonReportPublication(version=row.version, published_at=row.published_at),
        )

    async def publish(
        self, scope: str, revision: ReportRevision, started: datetime, candidate: TableSnapshot, lifetime: int
    ) -> TableSnapshot:
        c = _table.c
        now = candidate.publication.published_at
        source = sha256(_revision_json.dump_json(revision)).hexdigest()
        insert = pg_insert if self.database.dialect == DatabaseDialect.POSTGRESQL else sqlite_insert
        statement = insert(_table).values(
            scope=scope,
            source=source,
            version=str(candidate.publication.version),
            started_at=started.isoformat(),
            published_at=now.isoformat(),
            payload=candidate.gzip_body or candidate.body,
            identity_size=candidate.raw_size if candidate.gzip_body else 0,
        )
        publish = statement.on_conflict_do_update(
            index_elements=[c.scope],
            set_={
                column.name: statement.excluded[column.name] for column in _table.c if column.name != "scope"
            },
            where=(c.started_at <= started.isoformat())
            & or_(c.source != source, c.published_at <= (started - timedelta(seconds=lifetime)).isoformat()),
        ).returning(c.version)
        async with self.database.transaction(write=True) as connection:
            accepted = (await connection.execute(publish)).scalar_one_or_none()
            if accepted:
                await connection.execute(
                    delete(_table).where(
                        c.published_at
                        < (now - timedelta(days=OZON_REPORTS.publication_retention_days)).isoformat()
                    )
                )
                return candidate
            winner = await self._read(connection, scope, source)
            if winner is None:
                raise CacheInvalidated
            return winner
