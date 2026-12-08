from collections.abc import Sequence
from datetime import UTC, datetime
from functools import partial
from uuid import uuid4

from sqlalchemy import JSON, bindparam, case, cast, delete, func, insert, select, tuple_
from sqlalchemy.sql.elements import BindParameter

from app.application.json_representation import joined_thread
from app.core.constants import OZON_ADVERTISING, AdvertisingSource, AdvertisingState, DatabaseDialect
from app.core.request_profile import current_profile, stage
from app.dto.ozon_advertising import (
    AdvertisingPeriod,
    AdvertisingSnapshot,
    AdvertisingSourceStatus,
    PerformanceReportRequest,
    PerformanceRequestEvent,
    SavedPerformanceReport,
)
from app.dto.ozon_advertising import AdvertisingReportVersion as ReportVersion
from app.dto.ozon_limits import PendingPerformanceReport
from app.infrastructure.async_database import AsyncDatabase, table_for, upsert
from app.infrastructure.ozon_advertising_orm import (
    OzonAdvertisingCooldownRecord,
    OzonAdvertisingFactRecord,
    OzonAdvertisingReportRecord,
    OzonAdvertisingRequestRecord,
    OzonAdvertisingResponseRecord,
    OzonAdvertisingSourceRecord,
)
from app.infrastructure.ozon_list_revision import advance_store_revision


def decode_legacy_reports(payloads: Sequence[str]) -> tuple[AdvertisingSourceStatus, ...]:
    with stage("advertising.legacy_decode"):
        reports = tuple(AdvertisingSourceStatus.model_validate_json(payload) for payload in payloads)
    if (profile := current_profile.get()) is not None and not profile.closed:
        profile.cache_metrics["advertising_legacy_rows"] = len(payloads)
        profile.cache_metrics["advertising_legacy_bytes"] = sum(len(payload.encode()) for payload in payloads)
        profile.cache_metrics["advertising_legacy_facts"] = sum(
            len(report.snapshot.facts) for report in reports if report.snapshot is not None
        )
    return reports


class AsyncAdvertisingRepository:
    def __init__(self, database: AsyncDatabase):
        self.database = database

    async def save(self, snapshot: AdvertisingSnapshot) -> None:
        table = table_for(OzonAdvertisingFactRecord)
        state = AdvertisingSourceStatus(
            store_slug=snapshot.store_slug,
            source=snapshot.source,
            period=snapshot.period,
            state=AdvertisingState.READY,
            attempted_at=snapshot.synced_at,
            snapshot=snapshot,
            refresh_slot=snapshot.refresh_slot,
        )
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                delete(table).where(
                    table.c.store_slug == snapshot.store_slug,
                    table.c.source == snapshot.source,
                    table.c.day.between(snapshot.period.start.isoformat(), snapshot.period.end.isoformat()),
                )
            )
            if snapshot.facts:
                await connection.execute(
                    insert(table),
                    [
                        {
                            "store_slug": snapshot.store_slug,
                            "source": snapshot.source.value,
                            "day": fact.day.isoformat(),
                            "position": index,
                            "payload": fact.model_dump_json(),
                        }
                        for index, fact in enumerate(snapshot.facts)
                    ],
                )
            status_table = table_for(OzonAdvertisingSourceRecord)
            await connection.execute(upsert(connection, status_table, self._values(state), self._keys()))
            await advance_store_revision(connection, snapshot.store_slug)

    @staticmethod
    def _keys() -> tuple[str, ...]:
        return "store_slug", "source", "period_from", "period_to"

    @staticmethod
    def _values(state: AdvertisingSourceStatus) -> dict[str, object]:
        return {
            "store_slug": state.store_slug,
            "source": state.source.value,
            "period_from": state.period.start.isoformat(),
            "period_to": state.period.end.isoformat(),
            "payload": state.model_dump_json(),
        }

    async def fail(self, state: AdvertisingSourceStatus) -> None:
        table = table_for(OzonAdvertisingSourceRecord)
        async with self.database.transaction(write=True) as connection:
            previous = (
                await connection.execute(
                    select(table.c.payload).where(
                        table.c.store_slug == state.store_slug,
                        table.c.source == state.source,
                        table.c.period_from == state.period.start.isoformat(),
                        table.c.period_to == state.period.end.isoformat(),
                    )
                )
            ).scalar_one_or_none()
            if previous:
                saved = AdvertisingSourceStatus.model_validate_json(previous)
                state = state.model_copy(update={"snapshot": saved.snapshot})
            if state.model_dump_json() != previous:
                await connection.execute(upsert(connection, table, self._values(state), self._keys()))
                await advance_store_revision(connection, state.store_slug)

    async def load(
        self, stores: tuple[str, ...], period: AdvertisingPeriod
    ) -> tuple[AdvertisingSourceStatus, ...]:
        table = table_for(OzonAdvertisingSourceRecord)
        async with self.database.transaction() as connection:
            rows = await connection.execute(
                select(table.c.payload).where(
                    table.c.store_slug.in_(stores),
                    table.c.period_from == period.start.isoformat(),
                    table.c.period_to == period.end.isoformat(),
                )
            )
            payloads = tuple(row.payload for row in rows)
        return await joined_thread(partial(decode_legacy_reports, payloads))

    async def report(self, store: str, key: str) -> SavedPerformanceReport | None:
        table = table_for(OzonAdvertisingReportRecord)
        async with self.database.transaction() as connection:
            row = (
                await connection.execute(
                    select(table.c.uuid, table.c.pending).where(
                        table.c.store_slug == store,
                        table.c.request_key == key,
                    )
                )
            ).one_or_none()
            return SavedPerformanceReport(uuid=row.uuid, pending=bool(row.pending)) if row else None

    async def pending_reports(self, stores: tuple[str, ...]) -> tuple[PendingPerformanceReport, ...]:
        table = table_for(OzonAdvertisingReportRecord)
        async with self.database.transaction() as connection:
            rows = (
                await connection.execute(
                    select(table.c.store_slug, table.c.request_key, table.c.uuid).where(
                        table.c.store_slug.in_(stores), table.c.pending == 1
                    )
                )
            ).mappings()
            return tuple(PendingPerformanceReport.model_validate(row) for row in rows)

    async def forget_report(self, store: str, key: str) -> None:
        table = table_for(OzonAdvertisingReportRecord)
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                delete(table).where(table.c.store_slug == store, table.c.request_key == key)
            )

    async def response(self, store: str, key: str) -> bytes | None:
        table = table_for(OzonAdvertisingResponseRecord)
        async with self.database.transaction() as connection:
            payload = (
                await connection.execute(
                    select(table.c.payload).where(table.c.store_slug == store, table.c.request_key == key)
                )
            ).scalar_one_or_none()
        return payload.encode() if payload is not None else None

    async def save_response(
        self, store: str, key: str, request: PerformanceReportRequest, payload: bytes
    ) -> None:
        table = table_for(OzonAdvertisingResponseRecord)
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                upsert(
                    connection,
                    table,
                    {
                        "store_slug": store,
                        "request_key": key,
                        "request_payload": request.model_dump_json(),
                        "payload": payload.decode(),
                        "updated_at": datetime.now(UTC).isoformat(),
                    },
                    ("store_slug", "request_key"),
                )
            )

    async def blocked_until(self, store: str) -> datetime | None:
        table = table_for(OzonAdvertisingCooldownRecord)
        async with self.database.transaction() as connection:
            value = (
                await connection.execute(select(table.c.blocked_until).where(table.c.store_slug == store))
            ).scalar_one_or_none()
        return datetime.fromisoformat(value) if value else None

    async def block_exports(self, store: str, until: datetime) -> None:
        table = table_for(OzonAdvertisingCooldownRecord)
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                upsert(
                    connection,
                    table,
                    {"store_slug": store, "blocked_until": until.isoformat()},
                    ("store_slug",),
                )
            )

    async def record_request(self, event: PerformanceRequestEvent) -> None:
        table = table_for(OzonAdvertisingRequestRecord)
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                insert(table).values(
                    id=event.request_id or uuid4().hex,
                    store_slug=event.store_slug,
                    method=event.method.value,
                    path=event.path,
                    period_from=event.period.start.isoformat() if event.period else None,
                    period_to=event.period.end.isoformat() if event.period else None,
                    campaign_count=event.campaign_count,
                    export_units=event.export_units,
                    status_code=event.status_code,
                    error=event.error.value if event.error else None,
                    attempted_at=event.attempted_at.isoformat(),
                )
            )

    async def overlapping(
        self,
        stores: tuple[str, ...],
        period: AdvertisingPeriod,
        *,
        covered: tuple[ReportVersion, ...] = (),
        source: AdvertisingSource | None = None,
    ) -> tuple[AdvertisingSourceStatus, ...]:
        table = table_for(OzonAdvertisingSourceRecord)
        statement = select(table.c.payload).where(
            table.c.store_slug.in_(stores),
            table.c.period_from <= period.end.isoformat(),
            table.c.period_to >= period.start.isoformat(),
        )
        if source is not None:
            statement = statement.where(table.c.source == source.value)
        if covered:
            if self.database.dialect == DatabaseDialect.SQLITE:
                state = func.json_extract(table.c.payload, "$.state")
                version = func.json_extract(table.c.payload, "$.snapshot.synced_at")
                attempt = func.json_extract(table.c.payload, "$.attempted_at")
            else:
                payload = cast(table.c.payload, JSON)
                state = payload["state"].as_string()
                version = payload["snapshot"]["synced_at"].as_string()
                attempt = payload["attempted_at"].as_string()
            keys = list(dict.fromkeys(item.legacy_signature() for item in covered))
            pk = (table.c.store_slug, table.c.source, table.c.period_from, table.c.period_to)
            signature = tuple_(*pk, func.coalesce(version, ""), func.coalesce(attempt, ""))
            inline = len(keys) > OZON_ADVERTISING.max_bound_report_versions
            signatures: BindParameter[list[tuple[str, ...]]] = bindparam(
                "accepted_versions", keys, expanding=True, literal_execute=inline
            )
            windows: BindParameter[list[tuple[str, ...]]] = bindparam(
                "accepted_windows",
                list(dict.fromkeys(key[:4] for key in keys)),
                expanding=True,
                literal_execute=inline,
            )
            keep = (func.coalesce(state, "") != AdvertisingState.READY) | signature.not_in(signatures)
            statement = statement.where(case((tuple_(*pk).in_(windows), keep), else_=True))
        async with self.database.transaction() as connection:
            payloads: tuple[str, ...] = tuple((await connection.scalars(statement)).all())
        return await joined_thread(partial(decode_legacy_reports, payloads))

    async def record_report(self, store: str, key: str, uuid: str, *, pending: bool) -> None:
        table = table_for(OzonAdvertisingReportRecord)
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                upsert(
                    connection,
                    table,
                    {
                        "store_slug": store,
                        "request_key": key,
                        "uuid": uuid,
                        "pending": int(pending),
                        "updated_at": datetime.now(UTC).isoformat(),
                    },
                    ("store_slug", "request_key"),
                )
            )
