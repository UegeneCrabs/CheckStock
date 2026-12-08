from datetime import date, datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import (
    JSON,
    Integer,
    and_,
    bindparam,
    case,
    cast,
    func,
    null,
    select,
    text,
    type_coerce,
    update,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.constants import (
    OZON_ORDERS,
    TIME,
    DatabaseDialect,
    Marketplace,
    OrderScheme,
    OrderSyncStage,
)
from app.core.request_profile import stage
from app.dto.orders import (
    OrderSaveBatch,
    OzonLegacyOrderDay,
    OzonOrderDateRepair,
    OzonOrderDayState,
    OzonOrderStateEvidence,
    OzonPendingPosting,
    SalesOrderLine,
)
from app.dto.ozon_logistics import LogisticsPeriod
from app.dto.ozon_new_product_costs import OzonFboLocality
from app.dto.ozon_orders import OzonPostingDates
from app.infrastructure.async_database import AsyncDatabase, table_for, upsert
from app.infrastructure.economics_coverage_orm import economics_source_days, ozon_order_days
from app.infrastructure.orm import SalesOrderLineRecord, SalesSyncStateRecord, SyncHealthRecord
from app.infrastructure.ozon_list_revision import advance_store_revision


class AsyncOrdersRepository:
    def __init__(self, database: AsyncDatabase):
        self.database = database

    async def fbo_locality(
        self, store: str, period: LogisticsPeriod, *, order_states: OzonOrderStateEvidence | None = None
    ) -> OzonFboLocality:
        return (await self.fbo_localities((store,), period, order_states=order_states))[store]

    async def fbo_localities(
        self,
        stores: tuple[str, ...],
        period: LogisticsPeriod,
        *,
        order_states: OzonOrderStateEvidence | None = None,
    ) -> dict[str, OzonFboLocality]:
        if not stores:
            return {}
        table = table_for(SalesOrderLineRecord)
        raw = (
            cast(table.c.raw_json, JSON)
            if self.database.dialect == DatabaseDialect.POSTGRESQL
            else type_coerce(case((func.json_valid(table.c.raw_json), table.c.raw_json)), JSON)
        )
        origin = func.nullif(func.trim(raw[("financial_data", "cluster_from")].as_string()), "")
        destination = func.nullif(func.trim(raw[("financial_data", "cluster_to")].as_string()), "")
        routes = (
            select(table.c.store_slug, table.c.order_key, cast(origin == destination, Integer).label("route"))
            .where(
                table.c.store_slug.in_(stores),
                table.c.marketplace == Marketplace.OZON,
                table.c.scheme == OrderScheme.FBO,
                table.c.ordered_at >= period.start.isoformat(),
                table.c.ordered_at < period.day.isoformat(),
            )
            .cte("routes")
            .prefix_with("MATERIALIZED")
        )
        postings = (
            select(
                routes.c.store_slug,
                func.min(routes.c.route).label("min_route"),
                func.max(routes.c.route).label("max_route"),
            )
            .group_by(routes.c.store_slug, routes.c.order_key)
            .subquery()
        )
        confirmed = postings.c.min_route == postings.c.max_route
        async with self.database.transaction() as connection:
            rows = await connection.execute(
                select(
                    postings.c.store_slug,
                    func.count().label("total"),
                    func.count(case((and_(confirmed, postings.c.min_route == 1), 1))).label("local"),
                    func.count(case((and_(confirmed, postings.c.min_route == 0), 1))).label("nonlocal_count"),
                ).group_by(postings.c.store_slug)
            )
            counts = {row.store_slug: row for row in rows}
        if order_states is None:
            order_states = await self.state_evidence(stores, period.start, period.end)
        result = {}
        for store in stores:
            covered = sum(
                state.listed and state.finalized and state.ok
                for offset in range((period.end - period.start).days + 1)
                if (
                    state := order_states.by_key.get(
                        (store, period.start + timedelta(days=offset), OrderScheme.FBO)
                    )
                )
                is not None
            )
            row = counts.get(store)
            result[store] = OzonFboLocality(
                period=period,
                covered_days=covered,
                local=row.local if row else 0,
                nonlocal_count=row.nonlocal_count if row else 0,
                unknown=row.total - row.local - row.nonlocal_count if row else 0,
            )
        return result

    async def days(
        self, stores: tuple[str, ...], start: date | None = None, end: date | None = None
    ) -> tuple[OzonOrderDayState, ...]:
        evidence = await self.state_evidence(stores, start, end)
        return tuple(evidence.by_key.values())

    async def state_evidence(
        self, stores: tuple[str, ...], start: date | None = None, end: date | None = None
    ) -> OzonOrderStateEvidence:
        actual = ozon_order_days.c
        legacy = economics_source_days.c
        native_query = select(
            actual.store_slug, actual.day, actual.payload, null().label("updated_at")
        ).where(actual.store_slug.in_(stores))
        legacy_query = select(
            legacy.store_slug, legacy.day, null().label("payload"), legacy.updated_at
        ).where(
            legacy.marketplace == Marketplace.OZON,
            legacy.source == OZON_ORDERS.coverage_source,
            legacy.store_slug.in_(stores),
        )
        if start is not None:
            native_query = native_query.where(actual.day >= start.isoformat())
            legacy_query = legacy_query.where(legacy.day >= start.isoformat())
        if end is not None:
            native_query = native_query.where(actual.day <= end.isoformat())
            legacy_query = legacy_query.where(legacy.day <= end.isoformat())
        async with self.database.transaction() as connection:
            rows = (await connection.execute(native_query.union_all(legacy_query))).all()
        current: list[OzonOrderDayState] = []
        legacy_days: list[OzonLegacyOrderDay] = []
        with stage("orders.decode"):
            for row in rows:
                if row.payload is not None:
                    current.append(OzonOrderDayState.model_validate_json(row.payload))
                else:
                    legacy_days.append(
                        OzonLegacyOrderDay(
                            row.store_slug,
                            date.fromisoformat(row.day),
                            datetime.fromisoformat(row.updated_at),
                        )
                    )
        with stage("orders.index"):
            return OzonOrderStateEvidence(current=tuple(current), legacy=tuple(legacy_days))

    async def pending(self, store: str) -> tuple[OzonPendingPosting, ...]:
        table = table_for(SalesOrderLineRecord)
        postings: set[OzonPendingPosting] = set()
        async with self.database.transaction() as connection:
            async with connection.stream(
                select(
                    table.c.scheme,
                    func.substr(table.c.ordered_at, 1, 10).label("day"),
                    table.c.order_key.label("posting_number"),
                    table.c.external_order_id.label("order_number"),
                    table.c.raw_json,
                )
                .where(
                    table.c.marketplace == Marketplace.OZON,
                    table.c.store_slug == store,
                    table.c.quantity > table.c.sold_quantity + table.c.cancelled_quantity,
                )
                .execution_options(yield_per=OZON_ORDERS.pending_batch_size)
            ) as rows:
                async for row in rows:
                    postings.add(
                        OzonPendingPosting.model_validate(
                            {
                                "scheme": row.scheme,
                                "posting_number": row.posting_number,
                                "order_number": row.order_number,
                                "filter_day": OzonPostingDates.model_validate_json(row.raw_json).filter_day(
                                    row.scheme, date.fromisoformat(row.day)
                                ),
                            }
                        )
                    )
        return tuple(
            sorted(
                postings,
                key=lambda item: (item.scheme, item.filter_day, item.posting_number, item.order_number),
            )
        )

    async def save(self, batch: OrderSaveBatch) -> None:
        if not isinstance(batch, OrderSaveBatch):
            raise TypeError("OrderSaveBatch is required")
        attempted_at = batch.attempted_at.isoformat(timespec="seconds")
        async with self.database.transaction(write=True) as connection:
            await self._lock_store(connection, batch.store_slug)
            table = table_for(SalesOrderLineRecord)
            keys = ("store_slug", "marketplace", "order_key", "line_key")
            if batch.lines:
                values = [self._values(line, attempted_at) for line in batch.lines]
                await connection.execute(
                    upsert(connection, table, values[0], keys, keep_on_null=("dispatch_warehouse",)), values
                )
            for day in batch.days:
                await connection.execute(
                    upsert(
                        connection,
                        ozon_order_days,
                        {
                            "store_slug": day.store_slug,
                            "scheme": day.scheme.value,
                            "day": day.day.isoformat(),
                            "payload": day.model_dump_json(),
                        },
                        ("store_slug", "scheme", "day"),
                    )
                )
            changed = bool(batch.lines or batch.days or not batch.incremental)
            if batch.report_status:
                if not changed:
                    changed = await self._status_changed(connection, batch.store_slug, batch.error)
                await self._status(connection, batch, attempted_at)
            if not batch.incremental:
                await self._coverage(connection, batch, attempted_at)
            if changed:
                await advance_store_revision(connection, batch.store_slug)

    async def _lock_store(self, connection: AsyncConnection, store: str) -> None:
        if self.database.dialect == DatabaseDialect.POSTGRESQL:
            await connection.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:store), hashtext(:marketplace))"),
                {"store": store, "marketplace": Marketplace.OZON.value},
            )

    async def stores_with_orders(self) -> tuple[str, ...]:
        table = table_for(SalesOrderLineRecord)
        async with self.database.transaction() as connection:
            return tuple(
                (
                    await connection.scalars(
                        select(table.c.store_slug)
                        .where(table.c.marketplace == Marketplace.OZON)
                        .distinct()
                        .order_by(table.c.store_slug)
                    )
                ).all()
            )

    async def repair_processing_dates(self, store: str, *, apply: bool) -> OzonOrderDateRepair:
        table = table_for(SalesOrderLineRecord)
        scope = (
            table.c.marketplace == Marketplace.OZON,
            table.c.store_slug == store,
        )
        query = select(table.c.order_key, table.c.line_key, table.c.ordered_at, table.c.raw_json).where(
            *scope
        )
        changes: list[dict[str, str]] = []
        moved = missing = changed = 0
        async with self.database.transaction(write=apply) as connection:
            if apply:
                await self._lock_store(connection, store)
            async with connection.stream(query) as rows:
                async for row in rows:
                    try:
                        accepted = (
                            OzonPostingDates.model_validate_json(row.raw_json).in_process_at
                            if row.raw_json
                            else None
                        )
                    except ValidationError:
                        accepted = None
                    if accepted is None:
                        missing += 1
                        continue
                    ordered_at = accepted.astimezone(TIME.moscow_timezone).isoformat(timespec="seconds")
                    if ordered_at == row.ordered_at:
                        continue
                    changed += 1
                    moved += ordered_at[:10] != row.ordered_at[:10]
                    if apply:
                        changes.append(
                            {
                                "repair_order": row.order_key,
                                "repair_line": row.line_key,
                                "repair_at": ordered_at,
                            }
                        )
            if changes:
                await connection.execute(
                    update(table)
                    .where(
                        *scope,
                        table.c.order_key == bindparam("repair_order"),
                        table.c.line_key == bindparam("repair_line"),
                    )
                    .values(ordered_at=bindparam("repair_at")),
                    changes,
                )
                await advance_store_revision(connection, store)
        return OzonOrderDateRepair(
            changed=changed, moved_to_another_day=moved, missing_processing_date=missing
        )

    @staticmethod
    async def _coverage(connection: AsyncConnection, batch: OrderSaveBatch, attempted_at: str) -> None:
        if any(issue.stage != OrderSyncStage.LOAD or issue.period is None for issue in batch.errors):
            return
        day = batch.period.start
        end = min(batch.period.end, batch.attempted_at.astimezone(TIME.moscow_timezone).date())
        while day < end:
            if not any(
                issue.period is not None and issue.period.start <= day < issue.period.end
                for issue in batch.errors
            ):
                await connection.execute(
                    upsert(
                        connection,
                        economics_source_days,
                        {
                            "marketplace": Marketplace.OZON.value,
                            "store_slug": batch.store_slug,
                            "source": OZON_ORDERS.coverage_source,
                            "day": day.isoformat(),
                            "updated_at": attempted_at,
                        },
                        ("marketplace", "store_slug", "source", "day"),
                    )
                )
            day += timedelta(days=1)

    @staticmethod
    def _values(line: SalesOrderLine, attempted_at: str) -> dict[str, object]:
        return {
            "store_slug": line.store_slug,
            "marketplace": line.marketplace.value,
            "order_key": line.order_key,
            "line_key": line.line_key,
            "external_order_id": line.external_order_id,
            "scheme": line.scheme.value,
            "dispatch_warehouse": line.dispatch_warehouse,
            "status": line.status,
            "substatus": line.substatus,
            "article": line.article,
            "barcode": line.barcode,
            "name": line.name,
            "ordered_at": line.ordered_at,
            "source_updated_at": line.source_updated_at,
            "cancelled_at": line.cancelled_at,
            "sold_at": line.sold_at,
            "returned_at": line.returned_at,
            "quantity": line.quantity,
            "cancelled_quantity": line.cancelled_quantity,
            "sold_quantity": line.sold_quantity,
            "return_quantity": line.return_quantity,
            "order_amount": line.order_amount,
            "cancelled_amount": line.cancelled_amount,
            "sale_amount": line.sale_amount,
            "return_amount": line.return_amount,
            "currency": line.currency,
            "raw_json": line.raw_json,
            "synced_at": attempted_at,
        }

    @staticmethod
    async def _status_changed(connection: AsyncConnection, store: str, error: str | None) -> bool:
        state = table_for(SalesSyncStateRecord)
        health = table_for(SyncHealthRecord)
        row = (
            await connection.execute(
                select(state.c.ok, state.c.error, health.c.ok, health.c.error)
                .select_from(
                    state.outerjoin(
                        health,
                        (health.c.store_slug == state.c.store_slug)
                        & (health.c.marketplace == state.c.marketplace)
                        & (health.c.scope == OZON_ORDERS.health_scope),
                    )
                )
                .where(state.c.store_slug == store, state.c.marketplace == Marketplace.OZON)
            )
        ).one_or_none()
        ok = int(error is None)
        return row is None or tuple(row) != (ok, error, ok, error)

    async def _status(self, connection: AsyncConnection, batch: OrderSaveBatch, attempted_at: str) -> None:
        store, lookback_days, rows, error = (
            batch.store_slug,
            batch.lookback_days,
            batch.rows_received if batch.rows_received is not None else len(batch.lines),
            batch.error,
        )
        table = table_for(SalesSyncStateRecord)
        values = {
            "store_slug": store,
            "marketplace": Marketplace.OZON.value,
            "last_attempt_at": attempted_at,
            "last_success_at": attempted_at if error is None else None,
            "ok": int(error is None),
            "error": error,
            "rows_received": rows,
            "lookback_days": lookback_days,
        }
        statement = upsert(
            connection,
            table,
            values,
            ("store_slug", "marketplace"),
            updates={
                **{
                    key: value
                    for key, value in values.items()
                    if key not in {"store_slug", "marketplace", "last_success_at", "lookback_days"}
                },
                "last_success_at": func.coalesce(values["last_success_at"], table.c.last_success_at),
                "lookback_days": case(
                    (table.c.lookback_days >= lookback_days, table.c.lookback_days), else_=lookback_days
                ),
            },
        )
        await connection.execute(statement)
        await connection.execute(
            upsert(
                connection,
                table_for(SyncHealthRecord),
                {
                    "store_slug": store,
                    "marketplace": Marketplace.OZON.value,
                    "scope": OZON_ORDERS.health_scope,
                    "ok": int(error is None),
                    "error": error,
                    "checked_at": attempted_at,
                },
                ("store_slug", "marketplace", "scope"),
            )
        )
