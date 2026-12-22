from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select, tuple_

from app.core.constants import OZON_MARGIN, TIME, Marketplace
from app.core.request_profile import stage
from app.dto.ozon_advertising import AdvertisingPeriod
from app.dto.ozon_cabinet import OzonProductGoals
from app.dto.ozon_economics import OzonCatalogProduct, OzonProductsQuery
from app.dto.ozon_logistics import LogisticsData, LogisticsDimensions, LogisticsPeriod
from app.dto.ozon_margin import OzonMarginSnapshot, OzonMarginSource
from app.dto.ozon_new_product_costs import OzonFboLocality, OzonNewLogisticsSource
from app.dto.ozon_prices import PriceValues
from app.economics import ozon_commissions, ozon_margin
from app.economics.ozon_new_product_costs import estimate_logistics
from app.economics.ozon_storage_costs import storage_order_start
from app.infrastructure.async_commissions_repository import AsyncCommissionsRepository
from app.infrastructure.async_database import AsyncDatabase, table_for, upsert
from app.infrastructure.async_logistics_repository import AsyncLogisticsRepository
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.async_prices_repository import AsyncPricesRepository
from app.infrastructure.async_turnover_repository import AsyncTurnoverRepository
from app.infrastructure.orm import StockItemRecord, UnitEconomics1CSourceValueRecord
from app.infrastructure.ozon_article_reports import article_advertising_history
from app.infrastructure.ozon_cabinet_repository import OzonCabinetRepository
from app.infrastructure.ozon_calendar_repository import OzonCalendarRepository
from app.infrastructure.ozon_list_revision import advance_store_revision
from app.infrastructure.ozon_margin_orm import OzonMarginDailyRecord
from app.infrastructure.ozon_procurement_daily import missing_dimensions, save_margin_observations, selection
from app.infrastructure.ozon_stock_repository import OzonStockRepository
from app.infrastructure.ozon_storage_costs_repository import OzonStorageCostsRepository, StorageContext
from app.ozon.advertising_normalizer import source_days, spend_summary
from app.ozon.advertising_read_index import AdvertisingReadIndex
from app.ozon.margin_normalizer import money
from app.ozon.price_normalizer import price_freshness


class OzonMarginRepository:
    def __init__(self, database: AsyncDatabase, article_daily_path: Path | None = None):
        self.database = database
        self.article_daily_path = article_daily_path

    async def current(self, stores: tuple[str, ...], now: datetime) -> tuple[OzonMarginSnapshot, ...]:
        return await self._collect(stores, now)

    async def missing_dimensions(self, store: str, now: datetime) -> tuple[str, ...]:
        return await missing_dimensions(self.database, store, now, self.article_daily_path)

    async def capture(
        self, stores: tuple[str, ...], now: datetime, *, dimensions: tuple[LogisticsDimensions, ...] = ()
    ) -> tuple[OzonMarginSnapshot, ...]:
        day = now.astimezone(TIME.moscow_timezone).date()
        products = await selection(self.database, stores, day, self.article_daily_path)
        return await self._collect(stores, now, products, dimensions)

    async def _collect(
        self,
        stores: tuple[str, ...],
        now: datetime,
        products: tuple[OzonCatalogProduct, ...] | None = None,
        dimensions: tuple[LogisticsDimensions, ...] = (),
    ) -> tuple[OzonMarginSnapshot, ...]:
        if products is None:
            paused = {
                (item.store_slug, item.article)
                for item in await OzonStockRepository(self.database).paused_products(stores)
            }
            selected = None
        else:
            paused = {(p.store_slug, p.article) for p in products if p.stock_paused}
            selected = {(p.store_slug, p.article) for p in products}
        stock = table_for(StockItemRecord)
        source = table_for(UnitEconomics1CSourceValueRecord)
        async with self.database.transaction() as connection:
            rows = await connection.execute(
                select(
                    stock.c.store_slug,
                    stock.c.article,
                    stock.c.mp_product_id,
                    source.c.purchase_price,
                    source.c.fulfillment_cost,
                    source.c.team_commission_percent,
                    source.c.synced_at,
                )
                .select_from(stock.outerjoin(source, stock.c.id == source.c.stock_item_id))
                .where(
                    stock.c.store_slug.in_(stores),
                    stock.c.marketplace == Marketplace.OZON,
                    stock.c.is_service == 0,
                )
            )
            synced = {}
            collected = []
            for row in rows:
                key = row.store_slug, row.article
                if selected is not None and key not in selected or selected is None and key in paused:
                    continue
                synced[key] = row.synced_at
                collected.append(OzonMarginSource.model_validate(row))
        if not collected:
            return ()
        day = now.astimezone(TIME.moscow_timezone).date()
        cabinets = await OzonCabinetRepository(self.database).parameters(stores, day, now)
        if products is not None:
            await save_margin_observations(
                self.database, products, tuple(collected), synced, cabinets, dimensions, now
            )
        sources = tuple(item for item in collected if (item.store_slug, item.article) not in paused)
        if not sources:
            return ()
        prices = {
            (v.store_slug, str(v.product_id)): price_freshness(v.prices, now)
            for v in await AsyncPricesRepository(self.database).load(stores)
        }
        commissions = {
            (v.store_slug, str(v.product_id)): v.value
            for v in await AsyncCommissionsRepository(self.database).load(stores)
        }
        logistics = {
            (v.store_slug, p.article): LogisticsData(
                snapshot=p, stale=p.period.day != day or bool(v.error), error=v.error
            )
            for v in await AsyncLogisticsRepository(self.database).latest(stores, day, cabinets)
            for p in v.products
        }
        repository = OzonStorageCostsRepository(self.database)
        context = StorageContext(cabinets=cabinets)
        current = (
            await repository.load(stores, day, day, today=day, now=now, context=context)
            if products is None
            else None
        )
        storage = current.history if current else await repository.observed(stores, day, context)
        default_goals = OzonProductGoals()
        snapshots = tuple(
            ozon_margin.snapshot(
                item,
                price,
                ozon_commissions.snapshot(
                    commissions.get((item.store_slug, item.mp_product_id or "")), price.seller_price, now
                ),
                logistics.get((item.store_slug, item.article), LogisticsData()),
                storage.data(item.store_slug, item.article, day),
                cabinets[item.store_slug].for_product(item.article, None, default_goals),
                now,
            )
            for item in sources
            for price in (prices.get((item.store_slug, item.mp_product_id or ""), PriceValues()),)
        )
        snapshots = await self.with_logistics_estimates(snapshots, day)
        return tuple(current.apply(item) for item in snapshots) if current is not None else snapshots

    async def with_logistics_estimates(
        self,
        snapshots: tuple[OzonMarginSnapshot, ...],
        day: date,
        *,
        localities: Mapping[str, OzonFboLocality] | None = None,
        measured: Mapping[tuple[str, str], Decimal] | None = None,
    ) -> tuple[OzonMarginSnapshot, ...]:
        eligible = {
            (item.store_slug, item.article): item.observed_at
            for item in snapshots
            if item.day == day
            and item.inputs.logistics_amount is None
            and item.inputs.seller_price is not None
            and item.inputs.seller_price > 0
            and item.buyout_percent is not None
            and item.buyout_percent > 0
        }
        volumes = await AsyncLogisticsRepository(self.database).measured_volumes(day, eligible)
        if measured:
            volumes.update((key, amount) for key, amount in measured.items() if key in eligible)
        if not volumes:
            return snapshots
        if localities is None:
            stores = tuple(sorted({store for store, _ in volumes}))
            localities = await AsyncOrdersRepository(self.database).fbo_localities(
                stores, LogisticsPeriod.for_day(day)
            )
        estimated = []
        for item in snapshots:
            key = (item.store_slug, item.article)
            if (
                key in volumes
                and (locality := localities.get(item.store_slug)) is not None
                and item.day == day
                and item.inputs.logistics_amount is None
            ):
                source = OzonNewLogisticsSource(volume_l=volumes[key], locality=locality)
                amount = money(
                    estimate_logistics(source, item.inputs.seller_price, item.buyout_percent, None).total
                )
                if amount is not None:
                    item = item.model_copy(
                        update={
                            "inputs": item.inputs.model_copy(update={"logistics_amount": amount}),
                            "issues": tuple(dict.fromkeys((*item.issues, OZON_MARGIN.logistics_estimated))),
                        }
                    )
            estimated.append(item)
        return tuple(estimated)

    async def history(
        self,
        stores: tuple[str, ...],
        start: date,
        end: date,
        *,
        article: str | None = None,
        excluded: frozenset[tuple[str, str]] = frozenset(),
    ) -> tuple[OzonMarginSnapshot, ...]:
        snapshots = await self.read_history(stores, start, end, article=article, excluded=excluded)
        return await OzonCalendarRepository(self.database).apply(snapshots)

    async def read_history(
        self,
        stores: tuple[str, ...],
        start: date,
        end: date,
        *,
        article: str | None = None,
        excluded: frozenset[tuple[str, str]] = frozenset(),
    ) -> tuple[OzonMarginSnapshot, ...]:
        if not stores:
            return ()
        table = table_for(OzonMarginDailyRecord)
        statement = select(table.c.payload).where(
            table.c.store_slug.in_(stores),
            table.c.day.between(start.isoformat(), end.isoformat()),
        )
        if article:
            statement = statement.where(table.c.article == article)
        if excluded:
            statement = statement.where(tuple_(table.c.store_slug, table.c.article).not_in(tuple(excluded)))
        async with self.database.transaction() as connection:
            payloads: tuple[str, ...] = tuple((await connection.scalars(statement)).all())
        with stage("margin.snapshots.decode"):
            return tuple(
                value
                for payload in payloads
                if (value := OzonMarginSnapshot.model_validate_json(payload)).version == OZON_MARGIN.version
            )

    async def with_daily_results(
        self, snapshots: tuple[OzonMarginSnapshot, ...], day: date, *, now: datetime | None = None
    ) -> tuple[OzonMarginSnapshot, ...]:
        stores = tuple(sorted({item.store_slug for item in snapshots}))
        if not stores:
            return ()
        period = AdvertisingPeriod(start=day, end=day)
        scope = OzonProductsQuery(stores=stores, period_from=storage_order_start(day), period_to=day)
        orders = await AsyncTurnoverRepository(self.database).read(scope, today=day)
        turnover = orders.view(scope)
        storage = await OzonStorageCostsRepository(self.database).load(
            stores,
            day,
            day,
            today=day,
            now=now,
            turnover=turnover,
            order_states=orders.order_states,
        )
        reports = await article_advertising_history(
            self.database, self.article_daily_path, stores, period, ""
        )
        indexes = {
            store: AdvertisingReadIndex(
                source_days(period, tuple(report for report in reports if report.store_slug == store))
            )
            for store in stores
        }
        effective = await OzonCalendarRepository(self.database).apply(snapshots)
        result = []
        for original, item in zip(snapshots, effective, strict=True):
            sources = indexes[item.store_slug].article(item.article)
            spend = spend_summary(period, sources, article=item.article, credentials_present=True).days[0]
            daily = ozon_margin.calculate_day(
                item.store_slug, item.article, day, storage.apply(item), turnover, spend
            )
            result.append(
                original.model_copy(
                    update={
                        "daily_margin_percent": daily.margin_percent,
                        "daily_profit_rub": daily.profit,
                    }
                )
            )
        return tuple(result)

    async def save(self, snapshots: tuple[OzonMarginSnapshot, ...], now: datetime) -> None:
        table = table_for(OzonMarginDailyRecord)
        day = now.astimezone(TIME.moscow_timezone).date()
        if any(
            item.day != day or item.observed_at.astimezone(TIME.moscow_timezone).date() != day
            for item in snapshots
        ):
            raise ValueError("Only current-day margin inputs may be saved")
        snapshots = await self.with_daily_results(snapshots, day, now=now)
        updated_stores: set[str] = set()
        async with self.database.transaction(write=True) as connection:
            for item in snapshots:
                saved = (
                    await connection.execute(
                        select(table.c.observed_at).where(
                            table.c.store_slug == item.store_slug,
                            table.c.article == item.article,
                            table.c.day == day.isoformat(),
                        )
                    )
                ).scalar()
                if saved and datetime.fromisoformat(saved) >= item.observed_at:
                    continue
                await connection.execute(
                    upsert(
                        connection,
                        table,
                        {
                            "store_slug": item.store_slug,
                            "article": item.article,
                            "day": day.isoformat(),
                            "observed_at": item.observed_at.isoformat(),
                            "payload": item.model_dump_json(),
                        },
                        ("store_slug", "article", "day"),
                    )
                )
                await OzonCalendarRepository.observe(connection, item)
                updated_stores.add(item.store_slug)
            for store in sorted(updated_stores):
                await advance_store_revision(connection, store)
