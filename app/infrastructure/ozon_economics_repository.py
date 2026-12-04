from asyncio import TaskGroup
from collections import defaultdict
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.core.constants import (
    OZON_ORDERS,
    TIME,
    AdvertisingKind,
    InboundAvailability,
    Marketplace,
    OzonDataIssueCode,
    OzonPriceField,
    OzonStockView,
    OzonStorageState,
)
from app.core.stores import STORES
from app.dto.inbound_supplies import InboundSnapshot
from app.dto.ozon_advertising import AdvertisingPeriod, StoreAdvertisingBreakdown
from app.dto.ozon_cabinet import OzonProductGoals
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
    OzonNewLogisticsSource,
    OzonNewProductCosts,
    OzonNewStorageEstimate,
)
from app.dto.ozon_newness import OzonNewness
from app.dto.ozon_prices import PriceValue
from app.dto.ozon_storage import StorageData, StorageSnapshot
from app.dto.stock_pages import StockTarget
from app.economics import ozon, ozon_commissions, ozon_margin
from app.economics.wb.calculations import calculate_stock_coverage_days
from app.infrastructure.async_advertising_repository import AsyncAdvertisingRepository
from app.infrastructure.async_commissions_repository import AsyncCommissionsRepository
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_logistics_repository import AsyncLogisticsRepository
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.async_prices_repository import AsyncPricesRepository
from app.infrastructure.async_read_models import AsyncReadModels
from app.infrastructure.async_storage_repository import AsyncStorageRepository
from app.infrastructure.async_turnover_repository import AsyncTurnoverRepository
from app.infrastructure.inbound_read_repository import InboundReadRepository
from app.infrastructure.orm import FulfillmentStockRecord, StockItemRecord
from app.infrastructure.ozon_cabinet_repository import OzonCabinetRepository
from app.infrastructure.ozon_calendar_repository import OzonCalendarRepository
from app.infrastructure.ozon_margin_repository import OzonMarginRepository
from app.infrastructure.ozon_newness_repository import OzonNewnessRepository
from app.infrastructure.ozon_stock_repository import OzonStockRepository
from app.ozon import drr, tokens
from app.ozon.advertising_normalizer import (
    breakdown,
    source_days,
    spend_summary,
    traffic_metrics,
    window_adjustments,
)
from app.ozon.advertising_read_index import AdvertisingReadIndex
from app.ozon.cabinet_normalizer import effective_parameters
from app.ozon.margin_normalizer import missing_unit_inputs
from app.ozon.price_normalizer import price_freshness
from app.ozon.turnover_normalizer import period_turnover


def base_products(
    query: OzonProductsQuery,
    snapshots: Mapping[str, InboundSnapshot],
    turnover_data: OzonTurnoverData,
    paused: frozenset[tuple[str, str]] = frozenset(),
    included: frozenset[tuple[str, str]] | None = None,
) -> tuple[OzonProduct, ...]:
    products = []
    today = datetime.now(TIME.moscow_timezone).date()
    stock_days = frozenset(today - timedelta(days=offset) for offset in range(OZON_ORDERS.lookback_days))
    for row in ozon.load_products(
        query.stores,
        query.article,
        query.period_from,
        query.period_to,
        inbound_snapshots=snapshots,
        include_legacy_metrics=False,
        paused=paused,
        included=included,
    ):
        row["stock"].pop("inbound_message", None)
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


def paused_product(item: OzonCatalogProduct, query: OzonProductsQuery) -> OzonProduct:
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
        current_economics=OzonCurrentEconomics(),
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
    def __init__(self, database: AsyncDatabase):
        self.database = database

    async def catalog(
        self, stores: tuple[str, ...], *, stock_view: OzonStockView = OzonStockView.WORKING, article: str = ""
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
                if (stocked is None or (row.store_slug, row.article) in stocked)
                and (stock_view != OzonStockView.WORKING or (row.store_slug, row.article) not in paused)
                and (stock_view != OzonStockView.OUT_OF_STOCK or (row.store_slug, row.article) in paused)
            )
        )

    async def metrics(
        self,
        query: OzonProductsQuery,
        last_complete_day: date,
        custom: bool,
        *,
        stock_view: OzonStockView = OzonStockView.WORKING,
    ) -> OzonTableMetrics:
        result = await self.products(
            query, last_complete_day, custom, include_details=False, stock_view=stock_view
        )
        return OzonTableMetrics(
            products=tuple(OzonTableProduct.from_product(product) for product in result.products),
            period_days=result.period_days,
            period_from=result.period_from,
            period_to=result.period_to,
            period_mode=result.period_mode,
            last_complete_day=result.last_complete_day,
        )

    async def new_product_costs(
        self, product: OzonProduct, today: date, storage: tuple[StorageSnapshot, ...]
    ) -> OzonNewProductCosts | None:
        if product.is_new is not True:
            return None
        logistics = product.logistics.snapshot
        logistics_source = None
        if logistics is None or logistics.actual_per_unit is None:
            volume = logistics.volume_l if logistics else None
            logistics_source = OzonNewLogisticsSource(
                volume_l=volume if volume and volume > 0 else None,
                locality=await AsyncOrdersRepository(self.database).fbo_locality(
                    product.store_slug, LogisticsPeriod.for_day(today)
                ),
            )
        storage_source = None
        if product.storage.snapshot is None or product.storage.snapshot.per_unit is None:
            retained = sum(item.retained_units for item in storage)
            if storage and retained > 0 and all(item.state != OzonStorageState.PARTIAL for item in storage):
                storage_source = OzonNewStorageEstimate(
                    period=storage[0].period,
                    expenses=sum((item.expenses for item in storage), Decimal(0)),
                    retained_units=retained,
                )
        if logistics_source is None and storage_source is None:
            return None
        return OzonNewProductCosts(logistics=logistics_source, storage=storage_source)

    async def fulfillment_balances(
        self, query: OzonProductsQuery
    ) -> dict[tuple[str, str], tuple[OzonFulfillmentBalance, ...]]:
        table = table_for(FulfillmentStockRecord)
        statement = select(table.c.store_slug, table.c.article, table.c.fulfillment, table.c.quantity).where(
            table.c.store_slug.in_(query.stores),
            table.c.marketplace == Marketplace.OZON,
            table.c.quantity > 0,
        )
        if query.article:
            statement = statement.where(table.c.article == query.article)
        balances: dict[tuple[str, str], list[OzonFulfillmentBalance]] = defaultdict(list)
        async with self.database.transaction() as connection:
            rows = await connection.execute(statement.order_by(table.c.fulfillment))
            for store, article, name, quantity in rows:
                balances[store, article].append(OzonFulfillmentBalance(name=name, quantity=quantity))
        return {key: tuple(entries) for key, entries in balances.items()}

    async def products(
        self,
        query: OzonProductsQuery,
        last_complete_day: date,
        custom: bool,
        *,
        include_details: bool = True,
        stock_view: OzonStockView = OzonStockView.WORKING,
    ) -> OzonProducts:
        catalog = (
            (await self.catalog(query.stores, stock_view=stock_view, article=query.article)).products
            if stock_view != OzonStockView.WORKING
            else ()
        )
        if stock_view == OzonStockView.WORKING:
            paused = frozenset(
                (item.store_slug, item.article)
                for item in await OzonStockRepository(self.database).paused_products(
                    query.stores, query.article
                )
            )
        else:
            paused = frozenset((item.store_slug, item.article) for item in catalog if item.stock_paused)
        included = (
            frozenset((item.store_slug, item.article) for item in catalog if not item.stock_paused)
            if stock_view != OzonStockView.WORKING
            else None
        )
        paused_rows = tuple(paused_product(item, query) for item in catalog if item.stock_paused)
        result = OzonProducts(
            products=paused_rows,
            period_days=(query.period_to - query.period_from).days + 1,
            period_from=query.period_from,
            period_to=query.period_to,
            period_mode="custom" if custom else "preset",
            last_complete_day=last_complete_day,
        )
        if (
            not query.stores
            or (included is not None and not included)
            or (query.article and all((store, query.article) in paused for store in query.stores))
        ):
            return result
        today = datetime.now(TIME.moscow_timezone).date()
        advertising_week = drr.calculator_advertising_period(today)
        expanded = query.model_copy(
            update={
                "period_to": max(today, query.period_to),
                "period_from": min(
                    query.period_from,
                    advertising_week.start,
                    today - timedelta(days=OZON_ORDERS.lookback_days - 1),
                ),
            }
        )
        period = AdvertisingPeriod(start=query.period_from, end=query.period_to)
        async with TaskGroup() as sources:
            turnover_task = sources.create_task(AsyncTurnoverRepository(self.database).load(expanded))
            inbound_task = sources.create_task(
                InboundReadRepository(self.database).snapshots(
                    tuple(StockTarget(store_slug=slug, marketplace=Marketplace.OZON) for slug in query.stores)
                )
            )
            advertising_task = sources.create_task(
                AsyncAdvertisingRepository(self.database).overlapping(
                    query.stores,
                    AdvertisingPeriod(
                        start=min(query.period_from, advertising_week.start), end=expanded.period_to
                    ),
                )
            )
            history_task = sources.create_task(
                OzonMarginRepository(self.database).history(
                    query.stores,
                    query.period_from,
                    query.period_to,
                    article=query.article or None,
                    excluded=paused,
                )
            )
        turnover_data = turnover_task.result()
        snapshots = {snapshot.store_slug: snapshot for snapshot in inbound_task.result()}
        async with TaskGroup() as sources:
            prices_task = sources.create_task(AsyncPricesRepository(self.database).load(query.stores))
            commissions_task = sources.create_task(
                AsyncCommissionsRepository(self.database).load(query.stores)
            )
            logistics_task = sources.create_task(
                AsyncLogisticsRepository(self.database).latest(query.stores, today)
            )
            storage_task = sources.create_task(
                AsyncStorageRepository(self.database).latest(query.stores, today)
            )
        working_result = await AsyncReadModels(self.database).read(
            lambda: result.model_copy(
                update={"products": base_products(query, snapshots, turnover_data, paused, included)}
            )
        )
        if not working_result.products:
            return result
        statuses = advertising_task.result()
        by_store = {
            store: source_days(period, tuple(status for status in statuses if status.store_slug == store))
            for store in query.stores
        }
        today_sources = {
            store: source_days(
                AdvertisingPeriod(start=today, end=today),
                tuple(status for status in statuses if status.store_slug == store),
            )
            for store in query.stores
        }
        configured = {store: tokens.has_performance_credentials(store) for store in query.stores}
        advertising_indexes = {store: AdvertisingReadIndex(sources) for store, sources in by_store.items()}
        today_indexes = {store: AdvertisingReadIndex(sources) for store, sources in today_sources.items()}
        week_indexes = (
            {
                store: AdvertisingReadIndex(
                    source_days(
                        advertising_week, tuple(status for status in statuses if status.store_slug == store)
                    )
                )
                for store in query.stores
            }
            if include_details
            else {}
        )
        prices = {
            (item.store_slug, str(item.product_id)): price_freshness(item.prices, datetime.now(UTC))
            for item in prices_task.result()
        }
        commissions = {
            (item.store_slug, str(item.product_id)): item.value for item in commissions_task.result()
        }
        logistics_stores = logistics_task.result()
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
        storage_stores = storage_task.result()
        storage = {
            (store.store_slug, snapshot.article): StorageData(
                snapshot=snapshot,
                stale=snapshot.period.day != today or store.error is not None,
                error=store.error,
                attempted_at=store.attempted_at,
            )
            for store in storage_stores
            for snapshot in store.products
        }
        storage_missing = {
            store.store_slug: StorageData(error=store.error, attempted_at=store.attempted_at)
            for store in storage_stores
        }
        cabinet_repository = OzonCabinetRepository(self.database)
        cabinets = {item.store_slug: item.values for item in await cabinet_repository.settings(query.stores)}
        buyouts = {item.store_slug: item for item in await cabinet_repository.buyouts(query.stores, today)}
        product_goals = await cabinet_repository.product_goals(query.stores)
        newness = await OzonNewnessRepository(self.database).load(query.stores, today)
        balances = await self.fulfillment_balances(query)
        products = tuple(
            product.model_copy(
                update={
                    "stock": product.stock.model_copy(
                        update={
                            "fulfillment_locations": balances.get((product.store_slug, product.article), ())
                        }
                    ),
                    "newness": (age := newness.get((product.store_slug, product.article), OzonNewness())),
                    "is_new": age.is_new,
                    "sales_days": age.observed_days,
                    "cabinet": (
                        cabinet := effective_parameters(
                            cabinets[product.store_slug],
                            product.article,
                            product.tag_data.code,
                            product_goals.get((product.store_slug, product.article), OzonProductGoals()),
                            buyouts.get(product.store_slug),
                            datetime.now(UTC),
                        )
                    ),
                    "logistics": logistics.get(
                        (product.store_slug, product.article),
                        logistics_missing.get(product.store_slug, LogisticsData()),
                    ),
                    "storage": storage.get(
                        (product.store_slug, product.article),
                        storage_missing.get(product.store_slug, StorageData()),
                    ),
                    "commission": ozon_commissions.snapshot(
                        commissions.get((product.store_slug, product.mp_product_id or "")),
                        prices[(product.store_slug, product.mp_product_id or "")].seller_price
                        if (product.store_slug, product.mp_product_id or "") in prices
                        else PriceValue(),
                        datetime.now(UTC),
                    ),
                    "price": product.price.model_copy(
                        update={field.value: snapshot.value(field) for field in OzonPriceField}
                    )
                    if (snapshot := prices.get((product.store_slug, product.mp_product_id or "")))
                    else product.price,
                    "calculator": drr.calculator(
                        today,
                        turnover_data,
                        week_sources,
                        store=product.store_slug,
                        article=product.article,
                        buyout=cabinet.buyout,
                        credentials_present=configured[product.store_slug],
                    )
                    if include_details
                    else None,
                    "advertising": product.advertising.model_copy(
                        update={
                            "traffic_coverage": (
                                traffic := traffic_metrics(period, product_sources, article=product.article)
                            ).coverage,
                            "click_spend": traffic.click_spend,
                            "impressions": traffic.impressions,
                            "clicks": traffic.clicks,
                            "ctr": traffic.ctr,
                            "cpc": traffic.cpc,
                            "spend_summary": (
                                summary := spend_summary(
                                    period,
                                    product_sources,
                                    article=product.article,
                                    credentials_present=configured[product.store_slug],
                                )
                            ),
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
                            "breakdown": tuple(
                                breakdown(
                                    kind,
                                    period,
                                    product_sources,
                                    article=product.article,
                                    credentials_present=configured[product.store_slug],
                                )
                                for kind in AdvertisingKind
                            )
                            if include_details
                            else (),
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
                        OzonDataIssue(code=OzonDataIssueCode.SOURCE_ERROR, source="advertising", detail=error)
                        for error in sorted(
                            {status.error for status in (*product_sources, *current_sources) if status.error}
                        )
                    ),
                }
            )
            for product in working_result.products
            for product_sources in (advertising_indexes[product.store_slug].article(product.article),)
            for current_sources in (today_indexes[product.store_slug].article(product.article),)
            for week_sources in (
                week_indexes[product.store_slug].article(product.article) if include_details else (),
            )
        )
        unallocated = (
            tuple(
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
                            by_store[store],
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
                for adjustments in (window_adjustments(by_store[store]),)
            )
            if include_details
            else ()
        )
        history = {(value.store_slug, value.article, value.day): value for value in history_task.result()}
        current_snapshots = {
            (value.store_slug, value.article): value
            for value in await OzonCalendarRepository(self.database).apply(
                tuple(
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
                        datetime.now(UTC),
                    )
                    for product in products
                    if product.cabinet is not None
                )
            )
        }
        enriched = []
        for product in products:
            assert product.cabinet is not None
            saved = current_snapshots[(product.store_slug, product.article)]
            current_ads = spend_summary(
                AdvertisingPeriod(start=today, end=today),
                today_indexes[product.store_slug].article(product.article),
                article=product.article,
                credentials_present=configured[product.store_slug],
            )
            current = ozon_margin.calculate_day(
                product.store_slug, product.article, today, saved, turnover_data, current_ads.days[0]
            )
            daily = (
                tuple(
                    ozon_margin.calculate_day(
                        product.store_slug,
                        product.article,
                        value.day,
                        history.get((product.store_slug, product.article, value.day)),
                        turnover_data,
                        value,
                    )
                    for value in product.advertising.spend_summary.days
                )
                if product.advertising.spend_summary
                else ()
            )
            enriched.append(
                product.model_copy(
                    update={
                        "current_economics": ozon_margin.current(
                            current,
                            period_turnover(
                                turnover_data,
                                product.store_slug,
                                product.article,
                                today,
                                today,
                                include_open_days=True,
                            ),
                        ),
                        "calculation_incomplete": bool(
                            current.missing
                            or (
                                current.expected_buyouts == 0
                                and missing_unit_inputs(
                                    saved.inputs.model_copy(update={"advertising_amount": Decimal(0)})
                                )
                            )
                        ),
                        "economics_7d": ozon_margin.period(
                            product.economics_7d, daily, query.period_from, query.period_to
                        ),
                    }
                )
            )
        if include_details and query.article and len(enriched) == 1:
            product = enriched[0]
            store_storage = next(
                (store.products for store in storage_stores if store.store_slug == product.store_slug), ()
            )
            estimates = await self.new_product_costs(product, today, store_storage)
            enriched[0] = product.model_copy(update={"new_product_costs": estimates})
        return result.model_copy(
            update={"products": (*enriched, *paused_rows), "advertising_unallocated": unallocated}
        )
