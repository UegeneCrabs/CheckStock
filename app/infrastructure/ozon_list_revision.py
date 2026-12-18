import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import anyio
from sqlalchemy import Connection, String, case, cast, literal, null, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection

from app.application.ozon_cache_revision import (
    AdvertisingInputVersion,
    ReportFileVersion,
    ReportRevision,
    ReportSourceVersion,
)
from app.core.constants import INBOUND_SCHEDULE, JOBS, Marketplace
from app.infrastructure.async_database import AsyncDatabase, table_for, upsert
from app.infrastructure.async_job_repository import STATES
from app.infrastructure.database import DatabaseConnection
from app.infrastructure.orm import InboundSupplySnapshotRecord
from app.infrastructure.ozon_cabinet_orm import OzonEconomicsRevisionRecord, OzonSourceRevisionRecord
from app.infrastructure.ozon_source_revisions import (
    GLOBAL_SCOPE,
    HISTORY_SOURCES,
    PROCUREMENT_SOURCES,
    PROFIT_SOURCES,
    RevisionReport,
    source_revisions_ready,
)

ListRevision = ReportRevision


class RevisionUnavailable(Exception):
    pass


async def advance_store_revision(connection: AsyncConnection, store: str) -> None:
    table = table_for(OzonEconomicsRevisionRecord)
    await connection.execute(
        upsert(connection, table, {"store_slug": store, "version": uuid4().hex}, ("store_slug",))
    )


def advance_store_revision_sync(connection: Connection | DatabaseConnection, store: str) -> None:
    statement = (
        "INSERT INTO ozon_economics_store_revisions (store_slug, version) VALUES (?, ?) "
        "ON CONFLICT(store_slug) DO UPDATE SET version = excluded.version"
    )
    if isinstance(connection, Connection):
        connection = DatabaseConnection(connection, connection.dialect.name)
    connection.execute(statement, (store, uuid4().hex))


def inbound_time_current(stamp: str | None, now: datetime) -> bool:
    if stamp is None:
        return False
    try:
        updated = datetime.fromisoformat(stamp)
    except ValueError:
        return False
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=UTC)
    return now - updated <= timedelta(seconds=INBOUND_SCHEDULE.stale_after_seconds)


type RevisionReader = Callable[[], Awaitable[ListRevision]]


async def file_version(path: Path | None) -> ReportFileVersion | None:
    if path is None:
        return None
    try:
        info = await anyio.Path(path).stat()
    except FileNotFoundError:
        return None
    return ReportFileVersion(info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


class OzonListRevisionReader:
    def __init__(
        self,
        database: AsyncDatabase,
        marker: Path | None,
        *,
        advertising_daily: Path | None = None,
        advertising_credentials: Path | None = None,
    ) -> None:
        self.database = database
        self.extended = False
        self.marker = anyio.Path(marker) if marker is not None else None
        self.advertising_daily = advertising_daily
        self.advertising_credentials = advertising_credentials
        self.advertising_wal = (
            advertising_daily.with_name(advertising_daily.name + "-wal")
            if advertising_daily is not None
            else None
        )
        self.jobs = tuple(
            j.name
            for j in (
                JOBS.catalog,
                JOBS.stock,
                JOBS.marketplace_stock_history,
                JOBS.inbound_supplies,
                JOBS.ozon_reputation,
                JOBS.ozon_orders,
                JOBS.ozon_prices,
                JOBS.ozon_prices_close,
                JOBS.ozon_logistics,
                JOBS.ozon_storage,
                JOBS.ozon_buyout,
                JOBS.ozon_margin,
                JOBS.ozon_advertising,
                JOBS.ozon_advertising_breakdown,
                JOBS.ozon_unit_economics_1c_source,
            )
        )

    async def __call__(self) -> ListRevision:
        return await self._revision()

    async def report_revision(self, report: RevisionReport, stores: tuple[str, ...]) -> ListRevision:
        if report == RevisionReport.PROCUREMENT and not await source_revisions_ready(self.database):
            raise RevisionUnavailable
        return await self._revision(stores=stores, report=report)

    async def _revision(
        self, *, stores: tuple[str, ...] | None = None, report: RevisionReport | None = None
    ) -> ListRevision:
        try:
            try:
                marker = (
                    UUID((await self.marker.read_text(encoding="ascii")).strip()) if self.marker else None
                )
            except FileNotFoundError:
                marker = None
            daily = await file_version(self.advertising_daily)
            wal = await file_version(self.advertising_wal) if daily is not None else None
            advertising = AdvertisingInputVersion(
                daily,
                wal if wal is not None and wal.size else None,
                await file_version(self.advertising_credentials),
            )
            async with self.database.transaction() as connection:
                revisions = table_for(OzonEconomicsRevisionRecord)
                inbound = table_for(InboundSupplySnapshotRecord).c
                history = report == RevisionReport.HISTORY
                job_rows = select(
                    literal(0).label("kind"),
                    STATES.c.name.label("name"),
                    STATES.c.last_success_at.label("stamp"),
                    null().label("inbound_at"),
                    null().label("inbound_status"),
                    null().label("inbound_error"),
                ).where(STATES.c.name.in_(self.jobs), STATES.c.last_success_at.is_not(None))
                edits = select(
                    literal(1), revisions.c.store_slug, revisions.c.version, null(), null(), null()
                )
                publications = select(
                    literal(2),
                    inbound.store_slug,
                    inbound.payload_version,
                    inbound.last_success,
                    inbound.status,
                    case((inbound.error != "", "1"), else_=""),
                ).where(inbound.marketplace == Marketplace.OZON)
                if stores is not None:
                    edits = edits.where(revisions.c.store_slug.in_(stores))
                    publications = publications.where(inbound.store_slug.in_(stores))
                statements = [] if history else [edits, publications]
                if report is not None or self.extended:
                    source = table_for(OzonSourceRevisionRecord).c
                    tracked = HISTORY_SOURCES if history else PROFIT_SOURCES
                    if report == RevisionReport.PROCUREMENT:
                        tracked = PROCUREMENT_SOURCES
                    versions = select(
                        literal(3).label("kind"),
                        source.source.label("name"),
                        cast(source.version, String).label("stamp"),
                        source.store_slug.label("inbound_at"),
                        null().label("inbound_status"),
                        null().label("inbound_error"),
                    ).where(source.source.in_(tracked))
                    if stores is not None:
                        versions = versions.where(source.store_slug.in_((GLOBAL_SCOPE, *stores)))
                    statements.append(versions)
                statement = statements[0] if history else job_rows.union_all(*statements)
                rows = await connection.execute(statement.order_by("kind", "name", "inbound_at"))
                jobs: list[tuple[str, str]] = []
                store_versions: dict[str, str] = {}
                sources: list[ReportSourceVersion] = []
                now = datetime.now(UTC)
                for row in rows:
                    name: str = row.name
                    stamp: str | None = row.stamp
                    if row.kind == 3:
                        sources.append(ReportSourceVersion(name, row.inbound_at, int(row.stamp)))
                    elif row.kind == 2:
                        store_versions[name] = json.dumps(
                            (
                                store_versions.get(name),
                                stamp,
                                row.inbound_at,
                                row.inbound_status,
                                row.inbound_error,
                                inbound_time_current(row.inbound_at, now),
                            )
                        )
                    elif stamp is not None:
                        if row.kind == 1:
                            store_versions[name] = stamp
                        else:
                            jobs.append((name, stamp))
                return ListRevision(
                    tuple(jobs), marker, tuple(sorted(store_versions.items())), advertising, tuple(sources)
                )
        except (OSError, ValueError, SQLAlchemyError) as error:
            raise RevisionUnavailable from error
