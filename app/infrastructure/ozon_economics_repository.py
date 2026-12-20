from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from app.application.ozon_report_work import report_items
from app.core.constants import (
    OZON_ORDERS,
    TIME,
    AdvertisingKind,
    AdvertisingState,
    InboundAvailability,
    Marketplace,
    OzonDataIssueCode,
    OzonPriceField,
    OzonStockView,
    OzonStorageState,
)
from app.core.request_profile import finish_stage, stage, start_stage
from app.core.stores import STORES
from app.dto.inbound_supplies import InboundSnapshot
from app.dto.orders import OzonOrderStateEvidence
from app.dto.ozon_advertising import AdvertisingPeriod, AdvertisingSourceStatus, StoreAdvertisingBreakdown
from app.dto.ozon_cabinet import OzonCabinetRecord, OzonProductGoals
from app.dto.ozon_economics import (
    OzonAdvertisingMetrics,
    OzonCatalog,
    OzonCatalogProduct,
    OzonCoverage,
    OzonCurrentEconomics,
    OzonDataIssue,
    OzonFulfillmentBalance,
    OzonPeriodEconomics,
    OzonPrices,
    OzonProduct,
    OzonProducts,
    OzonProductsQuery,
    OzonSourceDetails,
    OzonStockMetrics,
    OzonTableMetrics,
    OzonTableProduct,
    OzonTag,
    OzonTurnoverData,
)
from app.dto.ozon_logistics import LogisticsData, LogisticsPeriod
from app.dto.ozon_margin import OzonMarginSource
from app.dto.ozon_new_product_costs import (
    OzonFboLocality,
    OzonNewLogisticsSource,
    OzonNewProductCosts,
    OzonNewStorageEstimate,
)
from app.dto.ozon_newness import OzonNewness
from app.dto.ozon_prices import PriceValue
from app.dto.ozon_product_list import OzonProductList, OzonProductListItem
from app.dto.ozon_reports import OzonTargetScope
from app.dto.ozon_storage import StorageData, StorageStoreData
from app.dto.stock_pages import StockTarget
from app.economics import ozon, ozon_calendar, ozon_commissions, ozon_margin
from app.economics.wb.calculations import calculate_stock_coverage_days
from app.infrastructure.async_commissions_repository import AsyncCommissionsRepository
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_logistics_repository import AsyncLogisticsRepository
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.async_prices_repository import AsyncPricesRepository
from app.infrastructure.async_read_models import AsyncReadModels
from app.infrastructure.async_storage_repository import AsyncStorageRepository
from app.infrastructure.async_turnover_repository import AsyncTurnoverRepository, OzonTurnoverSource
from app.infrastructure.inbound_read_repository import InboundReadRepository
from app.infrastructure.orm import StockItemRecord
from app.infrastructure.ozon_article_reports import article_advertising_history
from app.infrastructure.ozon_cabinet_repository import OzonCabinetRepository
from app.infrastructure.ozon_calendar_repository import OzonCalendarRepository
from app.infrastructure.ozon_fulfillment_stock import OzonFulfillmentStock, read_ozon_fulfillment_stock
from app.infrastructure.ozon_margin_repository import OzonMarginRepository
from app.infrastructure.ozon_newness_repository import OzonNewnessRepository
from app.infrastructure.ozon_product_scope import OzonProductKeys
from app.infrastructure.ozon_stock_repository import OzonStockRepository
from app.ozon import drr, tokens
from app.ozon.advertising_normalizer import (
    breakdown,
    breakdowns,
    period_days,
    source_days_for_dates,
    spend_days,
    spend_summary,
    traffic_metrics,
    window_adjustments,
)
from app.ozon.advertising_read_index import AdvertisingReadIndex
from app.ozon.margin_normalizer import missing_unit_inputs
from app.ozon.price_normalizer import price_freshness
from app.ozon.turnover_normalizer import net_orders_count, period_turnover


def base_products(
    query: OzonProductsQuery,
    snapshots: Mapping[str, InboundSnapshot],
    turnover_data: OzonTurnoverData,
    today: date | None = None,
    *,
    fulfillment_stock: tuple[OzonFulfillmentStock, ...] | None = None,
    selected: OzonProductKeys | None = None,
    excluded: OzonProductKeys = frozenset(),
) -> tuple[OzonProduct, ...]:
    totals: dict[tuple[str, str], int] | None = None
    locations: dict[tuple[str, str], list[OzonFulfillmentBalance]] = defaultdict(list)
    if fulfillment_stock is not None:
        with stage("stocks.fulfillment.index"):
            totals = defaultdict(int)
            for item in fulfillment_stock:
                key = item.store, item.article
                totals[key] += item.quantity
                if item.quantity > 0:
                    locations[key].append(OzonFulfillmentBalance(name=item.name, quantity=item.quantity))
    products = []
    today = today or datetime.now(TIME.moscow_timezone).date()
    stock_days = frozenset(today - timedelta(days=offset) for offset in range(OZON_ORDERS.lookback_days))
    for row in ozon.load_products(
        query.stores,
        query.article,
        query.period_from,
        query.period_to,
        today=today,
        inbound_snapshots=snapshots,
        include_legacy_metrics=False,
        fulfillment_totals=totals,
        selected=selected,
        excluded=excluded,
    ):
        row["stock"].pop("inbound_message", None)
        row["stock"]["fulfillment_locations"] = tuple(locations.get((row["store_slug"], row["article"]), ()))
        row["data_issues"] = tuple(
            OzonDataIssue(code=OzonDataIssueCode.SOURCE_ERROR, detail=message)
            for message in row.pop("data_errors")
        )
        value = period_turnover(
            turnover_data, row["store_slug"], row["article"], query.period_from, query.period_to
        )
        row["economics_7d"]["turnover"] = float(value.amount) if value.amount is not None else None
        row["economics_7d"]["turnover_coverage"] = value.coverage
        if not value.coverage.complete:
            row["data_issues"] += (OzonDataIssue(code=OzonDataIssueCode.TURNOVER_UNAVAILABLE),)
        eligible = turnover_data.eligible_days.get(row["store_slug"], frozenset())
        known_days = stock_days & eligible
        stock_coverage = OzonCoverage(
            dates=tuple(day.isoformat() for day in sorted(known_days)),
            days=len(known_days),
            expected_days=len(stock_days),
            complete=stock_days <= eligible,
            missing_dates=tuple(day.isoformat() for day in sorted(stock_days - eligible)),
        )
        count = (
            sum(
                day.ordered
                for day in turnover_data.products.get((row["store_slug"], row["article"]), ())
                if day.day in stock_days
            )
            if stock_coverage.complete
            else None
        )
        row["stock"].update(
            orders_21d=count,
            average_daily_orders=count / OZON_ORDERS.lookback_days if count is not None else None,
            coverage=stock_coverage,
            days=calculate_stock_coverage_days(
                row["stock"]["total"], count, period_days=OZON_ORDERS.lookback_days
            )
            if count is not None and row["stock"]["total"] is not None
            else None,
        )
        if count is None:
            row["data_issues"] += (OzonDataIssue(code=OzonDataIssueCode.ORDERS_UNAVAILABLE),)
        products.append(OzonProduct.model_validate(row))
    return tuple(products)


def activity_period(today: date) -> AdvertisingPeriod:
    return AdvertisingPeriod(
        start=today - timedelta(days=OZON_ORDERS.lookback_days), end=today - timedelta(days=1)
    )


def paused_product(
    item: OzonCatalogProduct, query: OzonProductsQuery, turnover: OzonTurnoverData, today: date
) -> OzonProduct:
    days = turnover.products.get((item.store_slug, item.article), ())
    orders = next((day for day in days if day.day == today), None)
    start, end = query.period_from.isoformat(), query.period_to.isoformat()
    return OzonProduct(
        id=item.id,
        store_slug=item.store_slug,
        article=item.article,
        store_name=item.store_name,
        barcode=item.barcode,
        name=item.name,
        image_url=item.image_url,
        mp_sku=item.mp_sku,
        mp_product_id=item.mp_product_id,
        stock_paused=item.stock_paused,
        marketplace=Marketplace.OZON,
        rating=None,
        reviews_count=None,
        manager=None,
        tag=None,
        tag_data=OzonTag(),
        is_new=None,
        sales_days=None,
        price=OzonPrices(),
        current_economics=OzonCurrentEconomics(
            net_orders_count=net_orders_count(
                orders, confirmed=today in turnover.confirmed_days.get(item.store_slug, ())
            )
        ),
        economics_7d=OzonPeriodEconomics(
            turnover=None, turnover_coverage=None, margin=None, roi=None, period_from=start, period_to=end
        ),
        advertising=OzonAdvertisingMetrics(
            drr=None,
            spend=None,
            ctr=None,
            cpc=None,
            impressions=None,
            clicks=None,
            orders_amount=None,
            period_from=start,
            period_to=end,
            coverage=None,
            drr_coverage=None,
        ),
        stock=OzonStockMetrics(
            total=0,
            fbs=0,
            fbo=0,
            fulfillment=0,
            inbound=None,
            inbound_partial=True,
            inbound_state=InboundAvailability.UNAVAILABLE,
            days=None,
            state=None,
            period_days=OZON_ORDERS.lookback_days,
            orders_21d=None,
            average_daily_orders=None,
            coverage=None,
        ),
        details=OzonSourceDetails(
            purchase_cost=None,
            fulfillment_cost=None,
            team_commission_percent=None,
            source_sheet_title=None,
            source_row=None,
            source_synced_at=None,
        ),
        data_issues=(),
    )


class OzonEconomicsRepository:
    def __init__(
        self,
        database: AsyncDatabase,
        *,
        article_daily_path: Path | None = None,
        inbound: InboundReadRepository | None = None,
    ):
        self.database = database
        self.article_daily_path = article_daily_path
        self.inbound = inbound if inbound is not None else InboundReadRepository(database)

    async def catalog(
        self,
        stores: tuple[str, ...],
        *,
        stock_view: OzonStockView = OzonStockView.WORKING,
        article: str = "",
        today: date | None = None,
        omit_inactive: bool = True,
    ) -> OzonCatalog:
        if not stores:
            return OzonCatalog(products=())
        repository = OzonStockRepository(self.database)
        stocked = (
            {(item.store_slug, item.article) for item in await repository.stocked_products(stores, article)}
            if stock_view == OzonStockView.IN_STOCK
            else None
        )
        paused = (
            {(item.store_slug, item.article) for item in await repository.paused_products(stores, article)}
            if stocked is None
            else set()
        )
        inactive = (
            await self._inactive_products(
                frozenset(paused), today or datetime.now(TIME.moscow_timezone).date()
            )
            if paused and omit_inactive and not article and stock_view != OzonStockView.WORKING
            else frozenset()
        )
        stock = table_for(StockItemRecord)
        statement = (
            select(
                stock.c.store_slug,
                stock.c.article,
                stock.c.name,
                stock.c.barcode,
                stock.c.image_url,
                stock.c.mp_sku,
                stock.c.mp_product_id,
            )
            .where(
                stock.c.store_slug.in_(stores),
                stock.c.marketplace == Marketplace.OZON,
                stock.c.is_service == 0,
            )
            .order_by(stock.c.id)
        )
        if article:
            statement = statement.where(stock.c.article == article)
        order = {store: index for index, store in enumerate(stores)}
        async with self.database.transaction() as connection:
            rows = sorted(await connection.execute(statement), key=lambda row: order[row.store_slug])
        return OzonCatalog(
            products=tuple(
                OzonCatalogProduct(
                    id=f"ozon:{row.store_slug}:{row.article}",
                    store_slug=row.store_slug,
                    store_name=STORES[row.store_slug].name,
                    article=row.article,
                    name=row.name or row.article,
                    barcode=row.barcode or None,
                    image_url=row.image_url or None,
                    mp_sku=row.mp_sku or None,
                    mp_product_id=row.mp_product_id or None,
                    stock_paused=(row.store_slug, row.article) in paused,
                )
                for row in rows
                if (row.store_slug, row.article) not in inactive
                and (stocked is None or (row.store_slug, row.article) in stocked)
                and (stock_view != OzonStockView.WORKING or (row.store_slug, row.article) not in paused)
                and (stock_view != OzonStockView.OUT_OF_STOCK or (row.store_slug, row.article) in paused)
            )
        )

    async def _inactive_products(
        self, candidates: OzonProductKeys, today: date, turnover: OzonTurnoverData | None = None
    ) -> OzonProductKeys:
        stores = tuple(sorted({store for store, _ in candidates}))
        order_period = activity_period(today)
        if turnover is None:
            order_states = await AsyncOrdersRepository(self.database).state_evidence(
                stores, order_period.start, order_period.end
            )
            turnover = await AsyncTurnoverRepository(self.database).load(
                OzonProductsQuery(stores=stores, period_from=order_period.start, period_to=order_period.end),
                order_states=order_states,
                today=today,
            )
        required_days = frozenset(period_days(order_period))
        complete_stores = {
            store
            for store in stores
            if store not in turnover.stale_stores
            and required_days <= turnover.eligible_days.get(store, frozenset())
        }
        no_orders = {
            key
            for key in candidates
            if key[0] in complete_stores
            and not any(
                day.ordered or day.cancelled
                for day in turnover.products.get(key, ())
                if day.day in required_days
            )
        }
        if not no_orders:
            return frozenset()
        stores = tuple(sorted({store for store, _ in no_orders}))
        ad_period = drr.calculator_advertising_period(today)
        statuses = await article_advertising_history(
            self.database, self.article_daily_path, stores, ad_period, ""
        )
        by_store: dict[str, list[AdvertisingSourceStatus]] = defaultdict(list)
        for status in statuses:
            by_store[status.store_slug].append(status)
        days = period_days(ad_period)
        indexes = {
            store: AdvertisingReadIndex(source_days_for_dates(days, tuple(by_store[store])))
            for store in stores
        }
        configured = {store: tokens.has_performance_credentials(store) for store in stores}
        inactive = set()
        for store, article in no_orders:
            advertising = spend_summary(
                ad_period,
                indexes[store].article(article),
                article=article,
                credentials_present=configured[store],
            )
            if all(
                expense.amount == 0 and expense.state == AdvertisingState.READY and not expense.stale
                for day in advertising.days
                for expense in day.breakdown
            ):
                inactive.add((store, article))
        return frozenset(inactive)

    async def metrics(
        self,
        query: OzonProductsQuery,
        last_complete_day: date,
        custom: bool,
        *,
        today: date | None = None,
    ) -> OzonTableMetrics:
        result = await self.products(query, last_complete_day, custom, list_only=True, today=today)
        return OzonTableMetrics(
            products=tuple(OzonTableProduct.from_product(product) for product in result.products),
            period_days=result.period_days,
            period_from=result.period_from,
            period_to=result.period_to,
            period_mode=result.period_mode,
            last_complete_day=result.last_complete_day,
        )

    @staticmethod
    def needs_logistics(product: OzonProduct) -> bool:
        logistics = product.logistics.snapshot
        return logistics is None or logistics.actual_per_unit is None or product.logistics.stale

    @staticmethod
    def new_product_costs(
        product: OzonProduct, store_storage: OzonNewStorageEstimate | None, locality: OzonFboLocality | None
    ) -> OzonNewProductCosts | None:
        logistics = product.logistics.snapshot
        logistics_source = None
        if locality is not None:
            volume = logistics.volume_l if logistics else None
            logistics_source = OzonNewLogisticsSource(
                volume_l=volume if volume and volume > 0 else None,
                locality=locality,
            )
        storage_source = None
        if product.is_new is True and (
            product.storage.snapshot is None or product.storage.snapshot.per_unit is None
        ):
            storage_source = store_storage
        if logistics_source is None and storage_source is None:
            return None
        return OzonNewProductCosts(logistics=logistics_source, storage=storage_source)

    @staticmethod
    def turnover_query(query: OzonProductsQuery, today: date) -> OzonProductsQuery:
        start = today - timedelta(days=OZON_ORDERS.lookback_days - 1)
        if not query.article and query.stock in (OzonStockView.ALL, OzonStockView.OUT_OF_STOCK):
            start = activity_period(today).start
        return query.model_copy(
            update={"period_from": min(query.period_from, start), "period_to": max(today, query.period_to)}
        )

    async def products(
        self,
        query: OzonProductsQuery,
        last_complete_day: date,
        custom: bool,
        *,
        list_only: bool = False,
        today: date | None = None,
        order_states: OzonOrderStateEvidence | None = None,
        turnover_source: OzonTurnoverSource | None = None,
        cabinet_settings: tuple[OzonCabinetRecord, ...] | None = None,
    ) -> OzonProducts:
        result = await self._assemble(
            query,
            last_complete_day,
            custom,
            today or datetime.now(TIME.moscow_timezone).date(),
            list_only=list_only,
            order_states=order_states,
            turnover_source=turnover_source,
            cabinet_settings=cabinet_settings,
        )

        assert isinstance(result, OzonProducts)
        return result

    async def product_list(
        self, query: OzonProductsQuery, last_complete_day: date, custom: bool, today: date
    ) -> OzonProductList:
        result = await self._assemble(query, last_complete_day, custom, today, list_only=True, compact=True)
        assert isinstance(result, OzonProductList)
        return result

    async def target_products(
        self, query: OzonProductsQuery, today: date, scope: OzonTargetScope
    ) -> tuple[OzonProduct, ...]:
        result = await self._assemble(query, query.period_to, True, today, target=scope)
        assert isinstance(result, OzonProducts)
        return result.products

    async def _assemble(
        self,
        query: OzonProductsQuery,
        last_complete_day: date,
        custom: bool,
        today: date,
        *,
        list_only: bool = False,
        compact: bool = False,
        target: OzonTargetScope | None = None,
        order_states: OzonOrderStateEvidence | None = None,
        turnover_source: OzonTurnoverSource | None = None,
        cabinet_settings: tuple[OzonCabinetRecord, ...] | None = None,
    ) -> OzonProducts | OzonProductList:
        selected = target.selected if target is not None else None
        paused_items: tuple[OzonCatalogProduct, ...] = ()
        excluded: OzonProductKeys = frozenset()
        if query.stock == OzonStockView.WORKING:
            excluded = frozenset(
                (item.store_slug, item.article)
                for item in await OzonStockRepository(self.database).paused_products(
                    query.stores, query.article
                )
            )
        elif query.stores:
            catalog = await self.catalog(
                query.stores,
                stock_view=query.stock,
                article=query.article,
                today=today,
                omit_inactive=False,
            )
            included = frozenset(
                (item.store_slug, item.article) for item in catalog.products if not item.stock_paused
            )
            selected = included if selected is None else selected & included
            paused_items = tuple(item for item in catalog.products if item.stock_paused)

        result = OzonProducts(
            products=(),
            period_days=(query.period_to - query.period_from).days + 1,
            period_from=query.period_from,
            period_to=query.period_to,
            period_mode="custom" if custom else "preset",
            last_complete_day=last_complete_day,
        )
        no_active = selected is not None and not selected
        if not query.stores or (no_active and not paused_items):
            return OzonProductList.model_validate(result) if compact else result
        snapshot_at = min(
            datetime.now(UTC), datetime.combine(today, time.max, TIME.moscow_timezone)
        ).astimezone(UTC)
        advertising_week = drr.calculator_advertising_period(today)
        filter_inactive = bool(paused_items) and target is None and not query.article
        if no_active:
            start = activity_period(today).start if filter_inactive else today
            expanded = query.model_copy(update={"period_from": start, "period_to": today})
        else:
            expanded = self.turnover_query(query, today)
        if turnover_source is not None:
            if turnover_source.today != today:
                raise ValueError("Turnover calculation day differs")
            order_states = turnover_source.order_states
        if order_states is None:
            start = (
                expanded.period_from
                if list_only or no_active
                else min(expanded.period_from, LogisticsPeriod.for_day(today).start)
            )
            order_states = await AsyncOrdersRepository(self.database).state_evidence(
                query.stores, start, expanded.period_to
            )
        turnover_data = (
            turnover_source.view(expanded)
            if turnover_source is not None
            else await AsyncTurnoverRepository(self.database).load(
                expanded, order_states=order_states, today=today
            )
        )
        if filter_inactive:
            inactive = await self._inactive_products(
                frozenset((item.store_slug, item.article) for item in paused_items), today, turnover_data
            )
            paused_items = tuple(
                item for item in paused_items if (item.store_slug, item.article) not in inactive
            )
        paused_rows = tuple(paused_product(item, query, turnover_data, today) for item in paused_items)
        if paused_rows:
            result = result.model_copy(update={"products": paused_rows})
        if no_active:
            return OzonProductList.model_validate(result) if compact else result
        snapshots = {
            snapshot.store_slug: snapshot
            for snapshot in await self.inbound.snapshots(
                tuple(StockTarget(store_slug=slug, marketplace=Marketplace.OZON) for slug in query.stores)
            )
        }
        fulfillment_stock = None
        if target is None:
            async with self.database.transaction() as connection:
                fulfillment_stock = await read_ozon_fulfillment_stock(
                    connection, query.stores, query.article, ordered=True
                )
        working = await AsyncReadModels(self.database).read(
            lambda: result.model_copy(
                update={
                    "products": base_products(
                        query,
                        snapshots,
                        turnover_data,
                        today,
                        fulfillment_stock=fulfillment_stock,
                        selected=selected,
                        excluded=excluded,
                    ),
                }
            )
        )
        if not working.products:
            return OzonProductList.model_validate(result) if compact else result
        result = working
        if target is not None:
            result = result.model_copy(
                update={"products": tuple(p for p in result.products if target.includes(p))}
            )
            if not result.products:
                return result
        period = AdvertisingPeriod(start=query.period_from, end=query.period_to)
        reading_period = AdvertisingPeriod(
            start=min(query.period_from, advertising_week.start), end=expanded.period_to
        )
        statuses = await article_advertising_history(
            self.database, self.article_daily_path, query.stores, reading_period, query.article
        )
        stage_start = start_stage()
        today_period = AdvertisingPeriod(start=today, end=today)
        matching_days = set(period_days(period)) | {today}
        if not list_only:
            matching_days.update(period_days(advertising_week))
        days = tuple(sorted(matching_days))
        by_store: dict[str, list[AdvertisingSourceStatus]] = defaultdict(list)
        for status in statuses:
            by_store[status.store_slug].append(status)
        sources = {store: source_days_for_dates(days, tuple(by_store[store])) for store in query.stores}
        period_sources = {
            store: tuple(source for source in items if period.start <= source.day <= period.end)
            for store, items in sources.items()
        }
        configured = {store: tokens.has_performance_credentials(store) for store in query.stores}
        advertising_indexes = {store: AdvertisingReadIndex(items) for store, items in sources.items()}
        defaults_by_store = {
            store: {
                item.day: item
                for item in spend_days(
                    days, index.unallocated(), article="", credentials_present=configured[store]
                )
            }
            for store, index in advertising_indexes.items()
        }
        current_by_product = {
            (product.store_slug, product.article): advertising_indexes[product.store_slug].article(
                product.article, today_period
            )
            for product in result.products
        }
        finish_stage("advertising.indexes", stage_start)
        addressed = bool(query.article) or selected is not None
        articles = (
            frozenset((item.store_slug, item.article) for item in result.products) if addressed else None
        )
        product_ids = (
            frozenset((item.store_slug, item.mp_product_id) for item in result.products if item.mp_product_id)
            if addressed
            else None
        )
        prices = {
            (item.store_slug, str(item.product_id)): price_freshness(item.prices, snapshot_at)
            for item in await AsyncPricesRepository(self.database).load(query.stores, products=product_ids)
        }
        commissions = {
            (item.store_slug, str(item.product_id)): item.value
            for item in await AsyncCommissionsRepository(self.database).load(
                query.stores, products=product_ids
            )
        }
        cabinet_repository = OzonCabinetRepository(self.database)
        cabinets = await cabinet_repository.parameters(
            query.stores, today, snapshot_at, settings=cabinet_settings
        )
        logistics_stores = await AsyncLogisticsRepository(self.database).latest(
            query.stores, today, cabinets, articles=articles
        )
        logistics = {
            (store.store_slug, snapshot.article): LogisticsData(
                snapshot=snapshot,
                stale=snapshot.period.day != today or store.error is not None,
                error=store.error,
                attempted_at=store.attempted_at,
            )
            for store in logistics_stores
            for snapshot in store.products
        }
        logistics_missing = {
            store.store_slug: LogisticsData(error=store.error, attempted_at=store.attempted_at)
            for store in logistics_stores
        }
        newness_repo = OzonNewnessRepository(self.database)
        storage_repo = AsyncStorageRepository(self.database)
        if articles is None:
            storage_stores = await storage_repo.latest(query.stores, today, cabinets)
        else:
            newness = await newness_repo.load(query.stores, today, articles=articles)
            estimate_stores = tuple(
                dict.fromkeys(store for (store, _), age in newness.items() if age.is_new is True)
            )
            product_stores = tuple(store for store in query.stores if store not in estimate_stores)
            storage_stores = (
                *await storage_repo.latest(estimate_stores, today, cabinets),
                *await storage_repo.latest(product_stores, today, cabinets, articles=articles),
            )
        storage = {
            (store.store_slug, snapshot.article): StorageData(
                snapshot=snapshot,
                report_period=store.report_period,
                stale=store.error is not None,
                error=store.error,
                attempted_at=store.attempted_at,
            )
            for store in storage_stores
            for snapshot in store.products
        }
        storage_missing = {
            store.store_slug: StorageData(
                report_period=store.report_period, error=store.error, attempted_at=store.attempted_at
            )
            for store in storage_stores
        }
        product_goals: Mapping[tuple[str, str], OzonProductGoals] = (
            target.records
            if target is not None
            else await cabinet_repository.product_goals(query.stores, articles=articles)
        )
        if articles is None:
            newness = await newness_repo.load(query.stores, today)
        stage_start = start_stage()
        default_newness = OzonNewness()
        default_goals = OzonProductGoals()
        default_logistics = LogisticsData()
        default_storage = StorageData()
        products = tuple(
            [
                product.model_copy(
                    update={
                        "newness": (
                            age := newness.get((product.store_slug, product.article), default_newness)
                        ),
                        "is_new": age.is_new,
                        "sales_days": age.observed_days,
                        "cabinet": (
                            cabinet := cabinets[product.store_slug].for_product(
                                product.article,
                                product.tag_data.code,
                                product_goals.get((product.store_slug, product.article), default_goals),
                            )
                        ),
                        "logistics": logistics.get(
                            (product.store_slug, product.article),
                            logistics_missing.get(product.store_slug, default_logistics),
                        ),
                        "storage": storage.get(
                            (product.store_slug, product.article),
                            storage_missing.get(product.store_slug, default_storage),
                        ),
                        "commission": ozon_commissions.snapshot(
                            commissions.get((product.store_slug, product.mp_product_id or "")),
                            prices[(product.store_slug, product.mp_product_id or "")].seller_price
                            if (product.store_slug, product.mp_product_id or "") in prices
                            else PriceValue(),
                            snapshot_at,
                        ),
                        "price": product.price.model_copy(
                            update={field.value: snapshot.value(field) for field in OzonPriceField}
                        )
                        if (snapshot := prices.get((product.store_slug, product.mp_product_id or "")))
                        else product.price,
                        "calculator": None
                        if list_only
                        else drr.calculator(
                            today,
                            turnover_data,
                            product_sources
                            if period == advertising_week
                            else advertising_indexes[product.store_slug].article(
                                product.article, advertising_week
                            ),
                            store=product.store_slug,
                            article=product.article,
                            buyout=cabinet.buyout,
                            credentials_present=configured[product.store_slug],
                            spending=summary if period == advertising_week else None,
                            defaults=defaults_by_store[product.store_slug],
                        ),
                        "advertising": product.advertising.model_copy(
                            update={
                                "traffic_coverage": (
                                    traffic := traffic_metrics(
                                        period, product_sources, article=product.article
                                    )
                                ).coverage,
                                "click_spend": traffic.click_spend,
                                "impressions": traffic.impressions,
                                "clicks": traffic.clicks,
                                "ctr": traffic.ctr,
                                "cpc": traffic.cpc,
                                "spend_summary": summary,
                                "spend": float(summary.amount) if summary.amount is not None else None,
                                "coverage": OzonCoverage(
                                    dates=tuple(
                                        day.day.isoformat() for day in summary.days if day.amount is not None
                                    ),
                                    days=sum(day.amount is not None for day in summary.days),
                                    expected_days=len(summary.days),
                                    complete=summary.complete and not summary.stale,
                                    missing_dates=tuple(day.isoformat() for day in summary.missing_dates),
                                    partial_dates=tuple(day.isoformat() for day in summary.partial_dates),
                                    stale=summary.stale,
                                ),
                                "breakdown": ()
                                if list_only or target is not None
                                else breakdowns(
                                    period,
                                    product_sources,
                                    article=product.article,
                                    credentials_present=configured[product.store_slug],
                                    spending=summary,
                                ),
                                "drr_basis": (
                                    basis := drr.metrics(
                                        period,
                                        turnover_data,
                                        product_sources,
                                        store=product.store_slug,
                                        article=product.article,
                                        spending=summary,
                                        buyout=cabinet.buyout,
                                    )
                                ),
                                "drr": basis.drr,
                                "drr_coverage": basis.coverage,
                            }
                        ),
                        "data_issues": tuple(
                            issue
                            for issue in product.data_issues
                            if issue.code != OzonDataIssueCode.ADVERTISING_UNAVAILABLE
                            and not (
                                issue.code == OzonDataIssueCode.SOURCE_ERROR and issue.source == "advertising"
                            )
                        )
                        + (
                            (OzonDataIssue(code=OzonDataIssueCode.ADVERTISING_UNAVAILABLE),)
                            if summary.amount is None
                            else ()
                        )
                        + tuple(
                            OzonDataIssue(
                                code=OzonDataIssueCode.SOURCE_ERROR, source="advertising", detail=error
                            )
                            for error in sorted(
                                {
                                    status.error
                                    for status in (*product_sources, *current_sources)
                                    if status.error
                                }
                            )
                        ),
                    }
                )
                async for product in report_items(result.products)
                for product_sources in (
                    advertising_indexes[product.store_slug].article(product.article, period),
                )
                for current_sources in (current_by_product[product.store_slug, product.article],)
                for summary in (
                    spend_summary(
                        period,
                        product_sources,
                        article=product.article,
                        credentials_present=configured[product.store_slug],
                        defaults=defaults_by_store[product.store_slug],
                    ),
                )
            ]
        )
        locality_stores = tuple(dict.fromkeys(p.store_slug for p in products if self.needs_logistics(p)))
        localities = await AsyncOrdersRepository(self.database).fbo_localities(
            locality_stores, LogisticsPeriod.for_day(today), order_states=order_states
        )
        if target is not None:
            finish_stage("products.compose", stage_start)
            return result.model_copy(
                update={"products": self._with_estimates(products, storage_stores, localities)}
            )
        unallocated = (
            ()
            if list_only
            else tuple(
                StoreAdvertisingBreakdown(
                    store_slug=store,
                    period=period,
                    over_expenses=sum(
                        (
                            adjustment.over_expenses
                            for adjustment in adjustments
                            if adjustment.period == period
                        ),
                        Decimal(0),
                    ),
                    unallocated=tuple(
                        breakdown(
                            kind,
                            period,
                            period_sources[store],
                            article=None,
                            credentials_present=configured[store],
                        )
                        for kind in AdvertisingKind
                    ),
                    corrections=tuple(
                        correction
                        for adjustment in adjustments
                        if adjustment.period == period
                        for correction in adjustment.corrections
                    ),
                    adjustments=adjustments,
                )
                for store in query.stores
                for adjustments in (window_adjustments(period_sources[store]),)
            )
        )
        finish_stage("products.compose", stage_start)
        margin_repository = OzonMarginRepository(self.database)
        historical = await margin_repository.read_history(
            query.stores, query.period_from, query.period_to, article=query.article, excluded=excluded
        )
        current = tuple(
            [
                ozon_margin.snapshot(
                    OzonMarginSource(
                        store_slug=product.store_slug,
                        article=product.article,
                        mp_product_id=product.mp_product_id,
                        purchase_price=Decimal(str(product.details.purchase_cost))
                        if product.details.purchase_cost is not None
                        else None,
                        fulfillment_cost=Decimal(str(product.details.fulfillment_cost))
                        if product.details.fulfillment_cost is not None
                        else None,
                        team_commission_percent=Decimal(str(product.details.team_commission_percent))
                        if product.details.team_commission_percent is not None
                        else None,
                    ),
                    product.price,
                    product.commission,
                    product.logistics,
                    product.storage,
                    product.cabinet,
                    snapshot_at,
                )
                async for product in report_items(products)
                if product.cabinet is not None
            ]
        )
        current = await margin_repository.with_logistics_estimates(current, today, localities=localities)
        journals = await OzonCalendarRepository(self.database).read_journals(historical, current)
        history = {
            (item.store_slug, item.article, item.day): item
            for item in ozon_calendar.apply_journals(historical, journals)
        }
        current_snapshots = {
            (item.store_slug, item.article): item for item in ozon_calendar.apply_journals(current, journals)
        }
        stage_start = start_stage()
        enriched: list[OzonProduct] = []
        projected: list[OzonProductListItem] = []
        async for product in report_items(products):
            assert product.cabinet is not None
            saved = current_snapshots[(product.store_slug, product.article)]
            spending = product.advertising.spend_summary
            current_spend = (
                spending.days[-1]
                if spending is not None
                and spending.period.end == today
                and spending.days
                and spending.days[-1].day == today
                else spend_days(
                    (today,),
                    current_by_product[product.store_slug, product.article],
                    article=product.article,
                    credentials_present=configured[product.store_slug],
                    defaults=defaults_by_store[product.store_slug],
                )[0]
            )
            today_order = None
            counts: dict[date, int] = defaultdict(int)
            for row in turnover_data.products.get((product.store_slug, product.article), ()):
                counts[row.day] += row.ordered + row.cancelled
                if row.day == today:
                    today_order = row
            daily = (
                tuple(
                    ozon_margin.calculate_day(
                        product.store_slug,
                        product.article,
                        value.day,
                        history.get((product.store_slug, product.article, value.day)),
                        turnover_data,
                        value,
                        counts=counts,
                    )
                    for value in spending.days
                )
                if spending is not None
                else ()
            )
            current_day = ozon_margin.calculate_day(
                product.store_slug,
                product.article,
                today,
                saved,
                turnover_data,
                current_spend,
                counts=counts,
            )
            economics = {
                "calculation_incomplete": bool(
                    current_day.missing
                    or (
                        saved is not None
                        and current_day.expected_buyouts == 0
                        and missing_unit_inputs(
                            saved.inputs.model_copy(update={"advertising_amount": Decimal(0)})
                        )
                    )
                ),
                "current_economics": ozon_margin.current(
                    current_day,
                    period_turnover(
                        turnover_data,
                        product.store_slug,
                        product.article,
                        today,
                        today,
                        include_open_days=True,
                    ),
                    net_orders_count=net_orders_count(
                        today_order,
                        confirmed=today in turnover_data.confirmed_days.get(product.store_slug, ()),
                    ),
                ),
                "economics_7d": ozon_margin.period(
                    product.economics_7d, daily, query.period_from, query.period_to
                ),
            }
            if compact:
                with stage("products.project_list"):
                    fields = {
                        name: economics[name] if name in economics else getattr(product, name)
                        for name in OzonProductListItem.model_fields
                    }
                    projected.append(OzonProductListItem.model_validate(fields))
            else:
                enriched.append(product.model_copy(update=economics))
        finish_stage("products.enrich", stage_start)
        if compact:
            return OzonProductList(
                ok=result.ok,
                products=(*projected, *(OzonProductListItem.model_validate(row) for row in paused_rows)),
                period_days=result.period_days,
                period_from=result.period_from,
                period_to=result.period_to,
                period_mode=result.period_mode,
                last_complete_day=result.last_complete_day,
            )
        if list_only:
            return result.model_copy(update={"products": (*enriched, *paused_rows)})
        estimated = self._with_estimates(enriched, storage_stores, localities)
        return result.model_copy(
            update={
                "products": (*estimated, *paused_rows),
                "advertising_unallocated": unallocated,
            }
        )

    def _with_estimates(
        self,
        products: Iterable[OzonProduct],
        storage_stores: tuple[StorageStoreData, ...],
        localities: Mapping[str, OzonFboLocality],
    ) -> tuple[OzonProduct, ...]:
        products = tuple(products)
        needs_storage = {
            product.store_slug
            for product in products
            if product.is_new is True
            and (product.storage.snapshot is None or product.storage.snapshot.per_unit is None)
        }
        storage_by_store: dict[str, OzonNewStorageEstimate] = {}
        for store in storage_stores:
            if store.store_slug not in needs_storage:
                continue
            expected = Decimal(0)
            for item in store.products:
                units = item.cost_basis.expected_units if item.cost_basis else None
                if units is None or item.state == OzonStorageState.PARTIAL:
                    break
                expected += units
            else:
                if expected <= 0:
                    continue
                storage_by_store[store.store_slug] = OzonNewStorageEstimate(
                    period=store.products[0].period,
                    expenses=sum((item.expenses for item in store.products), Decimal(0)),
                    expected_units=expected,
                )
        result = []
        for product in products:
            estimates = self.new_product_costs(
                product,
                storage_by_store.get(product.store_slug),
                localities.get(product.store_slug) if self.needs_logistics(product) else None,
            )
            result.append(
                product.model_copy(update={"new_product_costs": estimates})
                if estimates is not None
                else product
            )
        return tuple(result)
