from collections import defaultdict
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.constants import OZON_CABINET, OZON_PROMOTIONS, TIME, DatabaseDialect, Marketplace
from app.core.request_profile import stage
from app.core.stores import STORES
from app.dto.ozon_buyout import OzonBuyoutLine
from app.dto.ozon_cabinet import (
    OzonBuyoutSnapshot,
    OzonCabinetRecord,
    OzonCabinetSave,
    OzonCabinetValues,
    OzonCabinetView,
    OzonProductGoals,
    OzonTeamCommission,
)
from app.dto.ozon_economics import OzonProductsQuery
from app.dto.ozon_promotions import OzonBoostRecord, OzonBoostSave, OzonBoostSettings
from app.infrastructure.async_database import AsyncDatabase, table_for, upsert
from app.infrastructure.orm import (
    SalesOrderLineRecord,
    StockItemRecord,
    UnitEconomics1CProductSettingRecord,
    UnitEconomics1CSourceValueRecord,
)
from app.infrastructure.ozon_cabinet_orm import OzonBuyoutDailyRecord, OzonBuyoutRunRecord
from app.infrastructure.ozon_cabinet_orm import OzonCabinetRecord as CabinetTable
from app.infrastructure.ozon_list_revision import advance_store_revision
from app.infrastructure.ozon_procurement_daily import save_buyout_observations, selection
from app.infrastructure.ozon_product_scope import OzonProductKeys, product_key_filters
from app.ozon.cabinet_normalizer import OzonCabinetParameters


class OzonCabinetConflict(Exception):
    pass


def stored_cabinet_values(payload: str) -> OzonCabinetValues:
    values = OzonCabinetValues.model_validate_json(payload)
    if values.buyout.period_days == OZON_CABINET.default_period_days:
        return values
    return values.model_copy(
        update={"buyout": values.buyout.model_copy(update={"period_days": OZON_CABINET.default_period_days})}
    )


class OzonCabinetRepository:
    def __init__(self, database: AsyncDatabase, *, article_daily_path: Path | None = None):
        self.article_daily_path = article_daily_path
        self.database = database

    async def boost_settings(self) -> OzonBoostRecord:
        table = table_for(CabinetTable)
        async with self.database.transaction() as connection:
            row = (
                await connection.execute(
                    select(table).where(table.c.store_slug == OZON_PROMOTIONS.settings_scope)
                )
            ).first()
        return (
            OzonBoostRecord(
                values=OzonBoostSettings.model_validate_json(row.payload),
                revision=row.revision,
                updated_at=row.updated_at,
                updated_by=row.updated_by,
            )
            if row is not None
            else OzonBoostRecord()
        )

    async def parameters(
        self,
        stores: tuple[str, ...],
        day: date,
        now: datetime,
        *,
        settings: tuple[OzonCabinetRecord, ...] | None = None,
    ) -> dict[str, OzonCabinetParameters]:
        if settings is None:
            settings = await self.settings(stores)
        buyouts = {item.store_slug: item for item in await self.buyouts(stores, day)}
        with stage("settings.effective.prepare"):
            return {
                item.store_slug: OzonCabinetParameters(item.values, buyouts.get(item.store_slug), now)
                for item in settings
            }

    async def cost_parameters(self, store: str, now: datetime) -> OzonCabinetParameters:
        day = now.astimezone(TIME.moscow_timezone).date()
        return (await self.parameters((store,), day, now))[store]

    async def save_boost(self, command: OzonBoostSave) -> OzonBoostRecord:
        table = table_for(CabinetTable)
        async with self.database.transaction(write=True) as connection:
            if command.change.revision == 0:
                await connection.execute(
                    upsert(
                        connection,
                        table,
                        {
                            "store_slug": OZON_PROMOTIONS.settings_scope,
                            "revision": 0,
                            "payload": OzonBoostSettings().model_dump_json(),
                            "updated_at": command.saved_at.isoformat(),
                            "updated_by": command.user_name,
                        },
                        ("store_slug",),
                        updates={"store_slug": OZON_PROMOTIONS.settings_scope},
                    )
                )
            revision = await connection.scalar(
                update(table)
                .where(
                    table.c.store_slug == OZON_PROMOTIONS.settings_scope,
                    table.c.revision == command.change.revision,
                )
                .values(
                    payload=command.change.values.model_dump_json(),
                    revision=command.change.revision + 1,
                    updated_at=command.saved_at.isoformat(),
                    updated_by=command.user_name,
                )
                .returning(table.c.revision)
            )
            if revision is None:
                raise OzonCabinetConflict()
        return OzonBoostRecord(
            values=command.change.values,
            revision=revision,
            updated_at=command.saved_at,
            updated_by=command.user_name,
        )

    async def buyout_lines(self, query: OzonProductsQuery) -> tuple[OzonBuyoutLine, ...]:
        orders = table_for(SalesOrderLineRecord)
        statement = select(
            orders.c.order_key,
            orders.c.line_key,
            orders.c.article,
            orders.c.sold_quantity,
            orders.c.cancelled_quantity,
        ).where(
            orders.c.marketplace == Marketplace.OZON,
            orders.c.store_slug.in_(query.stores),
            func.substr(orders.c.ordered_at, 1, 10).between(
                query.period_from.isoformat(), query.period_to.isoformat()
            ),
        )
        if query.article:
            statement = statement.where(orders.c.article == query.article)
        async with self.database.transaction() as connection:
            return tuple(
                OzonBuyoutLine.model_validate(row) for row in (await connection.execute(statement)).mappings()
            )

    async def settings(self, stores: tuple[str, ...]) -> tuple[OzonCabinetRecord, ...]:
        if not stores:
            return ()
        async with self.database.transaction() as connection:
            return await self._settings(connection, stores)

    async def _settings(
        self, connection: AsyncConnection, stores: tuple[str, ...]
    ) -> tuple[OzonCabinetRecord, ...]:
        table = table_for(CabinetTable)
        with stage("settings.cabinets.read"):
            rows = await connection.execute(select(table).where(table.c.store_slug.in_(stores)))
        with stage("settings.cabinets.decode"):
            records = {
                row.store_slug: OzonCabinetRecord(
                    store_slug=row.store_slug,
                    revision=row.revision,
                    values=stored_cabinet_values(row.payload),
                    updated_at=row.updated_at,
                    updated_by=row.updated_by,
                )
                for row in rows
            }
            return tuple(records.get(store) or OzonCabinetRecord(store_slug=store) for store in stores)

    async def save(self, command: OzonCabinetSave) -> OzonCabinetRecord:
        table = table_for(CabinetTable)
        async with self.database.transaction(write=True) as connection:
            if command.change.revision == 0:
                await connection.execute(
                    upsert(
                        connection,
                        table,
                        {
                            "store_slug": command.store_slug,
                            "revision": 0,
                            "payload": OzonCabinetValues().model_dump_json(),
                            "updated_at": command.saved_at.isoformat(),
                            "updated_by": command.user_name,
                        },
                        ("store_slug",),
                        updates={"store_slug": command.store_slug},
                    )
                )
            row = (
                await connection.execute(select(table).where(table.c.store_slug == command.store_slug))
            ).first()
            if row is None or row.revision != command.change.revision:
                raise OzonCabinetConflict()
            values = stored_cabinet_values(row.payload).model_copy(
                update={
                    key: value
                    for key in ("goals", "buyout", "expenses", "forecast")
                    if (value := getattr(command.change, key)) is not None
                }
            )
            revision = await connection.scalar(
                update(table)
                .where(
                    table.c.store_slug == command.store_slug,
                    table.c.revision == command.change.revision,
                )
                .values(
                    payload=values.model_dump_json(),
                    revision=command.change.revision + 1,
                    updated_at=command.saved_at.isoformat(),
                    updated_by=command.user_name,
                )
                .returning(table.c.revision)
            )
            if revision is None:
                raise OzonCabinetConflict()
            await advance_store_revision(connection, command.store_slug)
        return OzonCabinetRecord(
            store_slug=command.store_slug,
            values=values,
            revision=revision,
            updated_at=command.saved_at,
            updated_by=command.user_name,
        )

    async def views(self, stores: tuple[str, ...]) -> tuple[OzonCabinetView, ...]:
        if not stores:
            return ()
        items = table_for(StockItemRecord)
        source = table_for(UnitEconomics1CSourceValueRecord)
        rates: dict[str, list[float]] = defaultdict(list)
        total: dict[str, int] = defaultdict(int)
        missing: dict[str, int] = defaultdict(int)
        times: dict[str, list[str]] = defaultdict(list)
        collation = "C" if self.database.dialect == DatabaseDialect.POSTGRESQL else "BINARY"
        async with self.database.transaction() as connection:
            settings = await self._settings(connection, stores)
            with stage("settings.commissions.read"):
                rows = await connection.execute(
                    select(
                        items.c.store_slug,
                        source.c.team_commission_percent,
                        func.count().label("products"),
                        func.min(func.nullif(source.c.synced_at, "").collate(collation)).label("synced_at"),
                    )
                    .select_from(items.outerjoin(source, source.c.stock_item_id == items.c.id))
                    .where(
                        items.c.store_slug.in_(stores),
                        items.c.marketplace == Marketplace.OZON,
                        items.c.is_service == 0,
                    )
                    .group_by(items.c.store_slug, source.c.team_commission_percent)
                )
        for row in rows:
            total[row.store_slug] += row.products
            if row.team_commission_percent is None:
                missing[row.store_slug] += row.products
            else:
                rates[row.store_slug].append(row.team_commission_percent)
            if row.synced_at:
                times[row.store_slug].append(row.synced_at)
        return tuple(
            OzonCabinetView(
                store_slug=item.store_slug,
                revision=item.revision,
                values=item.values,
                updated_at=item.updated_at,
                updated_by=item.updated_by,
                store_name=STORES[item.store_slug].name,
                team_commission=OzonTeamCommission(
                    percent=rates[item.store_slug][0] if len(rates[item.store_slug]) == 1 else None,
                    values=tuple(sorted(rates[item.store_slug])),
                    products=total[item.store_slug],
                    missing_products=missing[item.store_slug],
                    updated_at=datetime.fromisoformat(min(times[item.store_slug]))
                    if times[item.store_slug]
                    else None,
                ),
            )
            for item in settings
        )

    async def product_goals(
        self, stores: tuple[str, ...], *, articles: OzonProductKeys | None = None
    ) -> dict[tuple[str, str], OzonProductGoals]:
        if not stores or (articles is not None and not articles):
            return {}
        table = table_for(UnitEconomics1CProductSettingRecord)
        statement = select(
            table.c.store_slug, table.c.article, table.c.target_drr_percent, table.c.target_roi_percent
        ).where(table.c.store_slug.in_(stores), table.c.marketplace == Marketplace.OZON)
        result = {}
        async with self.database.transaction() as connection:
            for predicates in product_key_filters(table.c.store_slug, table.c.article, articles):
                for row in await connection.execute(statement.where(*predicates)):
                    result[row.store_slug, row.article] = OzonProductGoals(
                        target_drr_percent=row.target_drr_percent, target_roi_percent=row.target_roi_percent
                    )
        return result

    async def save_buyout(self, snapshot: OzonBuyoutSnapshot) -> None:
        products = await selection(
            self.database, (snapshot.store_slug,), snapshot.day, self.article_daily_path
        )
        table = table_for(OzonBuyoutDailyRecord)
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                upsert(
                    connection,
                    table_for(OzonBuyoutRunRecord),
                    {
                        "store_slug": snapshot.store_slug,
                        "attempted_at": snapshot.observed_at.isoformat(),
                        "error": None,
                    },
                    ("store_slug",),
                )
            )
            await connection.execute(
                upsert(
                    connection,
                    table,
                    {
                        "store_slug": snapshot.store_slug,
                        "day": snapshot.day.isoformat(),
                        "payload": snapshot.model_dump_json(),
                    },
                    ("store_slug", "day"),
                )
            )
            settings = (await self._settings(connection, (snapshot.store_slug,)))[0]
            default = (
                settings.values.buyout.default_percent
                if settings.updated_at
                and settings.updated_at.tzinfo is not None
                and settings.updated_at <= snapshot.observed_at
                else None
            )
            await save_buyout_observations(connection, products, snapshot, default)
            await advance_store_revision(connection, snapshot.store_slug)

    async def fail_buyout(self, store: str, error: str) -> None:
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                upsert(
                    connection,
                    table_for(OzonBuyoutRunRecord),
                    {
                        "store_slug": store,
                        "attempted_at": datetime.now(UTC).isoformat(),
                        "error": error,
                    },
                    ("store_slug",),
                )
            )
            await advance_store_revision(connection, store)

    async def buyouts(self, stores: tuple[str, ...], day: date) -> tuple[OzonBuyoutSnapshot, ...]:
        if not stores:
            return ()
        table = table_for(OzonBuyoutDailyRecord)
        runs = table_for(OzonBuyoutRunRecord)
        latest = (
            select(table.c.store_slug, func.max(table.c.day).label("day"))
            .where(
                table.c.store_slug.in_(stores),
                table.c.day <= day.isoformat(),
            )
            .group_by(table.c.store_slug)
            .subquery()
        )
        with stage("settings.buyout.read"):
            async with self.database.transaction() as connection:
                rows = await connection.execute(
                    select(table.c.payload, runs.c.error)
                    .join(latest, (table.c.store_slug == latest.c.store_slug) & (table.c.day == latest.c.day))
                    .outerjoin(runs, runs.c.store_slug == table.c.store_slug)
                )
        with stage("settings.buyout.decode"):
            result = []
            for row in rows:
                item = OzonBuyoutSnapshot.model_validate_json(row.payload)
                result.append(
                    item if item.error == row.error else item.model_copy(update={"error": row.error})
                )
            return tuple(result)
