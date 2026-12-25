import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from functools import partial
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING

from app.access.security import Pbkdf2PasswordService
from app.application.database_backup import DatabaseBackupService
from app.application.fbo_stock import FboStockService
from app.application.feature_toggles import FeatureToggleService
from app.application.google_stock_test import GoogleStockTestExport
from app.application.google_test_order_report import GoogleTestOrderReport
from app.application.identity import IdentityService
from app.application.ozon_analytics import OzonAnalyticsService
from app.application.ozon_cabinet import OzonCabinetService
from app.application.ozon_google_export import OzonGoogleExport
from app.application.ozon_history import OzonHistoryService
from app.application.ozon_limits import OzonLimitsService
from app.application.ozon_logistics import OzonLogisticsService
from app.application.ozon_margin_service import OzonMarginService
from app.application.ozon_price_changes import OzonPriceChangeService
from app.application.ozon_procurement import ProcurementService
from app.application.ozon_promotion_entry import OzonPromotionEntryService
from app.application.ozon_promotions import OzonPromotionsService
from app.application.ozon_related import OzonRelatedService
from app.application.ozon_reports import OzonReportsService
from app.application.ozon_storage import OzonStorageService
from app.application.ozon_tariffs import OzonTariffService
from app.application.ozon_warehouses import OzonWarehouseService
from app.application.spp_history import SppHistoryService
from app.application.stock import StockMovementService
from app.application.supply_arrival_stock import SupplyArrivalStockService
from app.application.wb_product_rating import WbProductRatingService
from app.application.wb_standard_costs import WbStandardCostsService
from app.application.yandex_analytics import YandexAnalyticsService
from app.application.yandex_price_history import YandexPriceHistoryService
from app.config import settings
from app.core.constants import (
    OZON_PRICE_CHANGES,
    OZON_PRICES,
    OZON_PROMOTIONS,
    TIME,
    Marketplace,
    OzonPriceSource,
    OzonPromotionStatus,
)
from app.core.domain import MOSCOW_TIMEZONE
from app.core.feature_toggles import FEATURE_TOGGLES, FeatureToggleDefinition
from app.core.stores import STORES
from app.dto.google_stock_report import (
    StockTable,
    StockTestAccountOrders,
    StockTestCatalog,
    StockTestOrderPeriod,
)
from app.dto.orders import OrderPeriod
from app.dto.ozon_buyout import OzonBuyoutEvidence
from app.dto.ozon_economics import OzonProductsQuery
from app.dto.ozon_logistics import LogisticsEvidence, LogisticsPeriod, ReturnsFilter
from app.dto.ozon_price_changes import OzonPriceChangeBusyError, OzonPriceChangeEvidence
from app.dto.ozon_prices import PriceIdentity, PriceValues, WebsiteEvidence
from app.dto.ozon_procurement import ProcurementDestination
from app.dto.ozon_promotion_entry import OzonEntryBusyError, OzonEntryEvidence, OzonEntryRefreshedPrices
from app.dto.ozon_related import OzonModelProducts
from app.dto.ozon_tariffs import OzonCategorySelection, OzonProductCategorySelection
from app.dto.wb_hourly_prices import WbSellerPrice, WbStorefrontResult
from app.economics.ozon_commissions import snapshot as commission_snapshot
from app.economics.wb.prices import calculate_wallet_price
from app.exports.project_sheet import stock_table
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.async_logistics_repository import AsyncLogisticsRepository
from app.infrastructure.async_read_models import AsyncReadModels
from app.infrastructure.async_storage_repository import AsyncStorageRepository
from app.infrastructure.async_turnover_repository import AsyncTurnoverRepository
from app.infrastructure.database import database_for_path
from app.infrastructure.ephemerides_goal_repository import WeeklyGoalRepository
from app.infrastructure.fbo_stock_repository import FboStockRepository
from app.infrastructure.feature_toggles_repository import SqlAlchemyFeatureToggleRepository
from app.infrastructure.google_stock_test_repository import GoogleStockTestRepository
from app.infrastructure.google_test_order_catalog import order_catalog
from app.infrastructure.health import DatabaseHealthService
from app.infrastructure.identity_repository import SqlAlchemyIdentityUnitOfWork
from app.infrastructure.inbound_read_repository import InboundReadRepository
from app.infrastructure.marketplace_ozon_repository import MarketplaceOzonRepository
from app.infrastructure.marketplace_wb_repository import MarketplaceWbRepository
from app.infrastructure.marketplace_yandex_repository import MarketplaceYandexRepository
from app.infrastructure.ozon_analytics_repository import OzonAnalyticsRepository
from app.infrastructure.ozon_cabinet_repository import OzonCabinetRepository
from app.infrastructure.ozon_history_repository import OzonHistoryRepository
from app.infrastructure.ozon_limits_repository import OzonLimitsRepository
from app.infrastructure.ozon_list_revision import OzonListRevisionReader
from app.infrastructure.ozon_margin_repository import OzonMarginRepository
from app.infrastructure.ozon_price_changes_repository import OzonPriceChangeRepository
from app.infrastructure.ozon_procurement_publications import OzonProcurementPublications
from app.infrastructure.ozon_procurement_repository import OzonProcurementRepository
from app.infrastructure.ozon_promotion_entry_repository import OzonPromotionEntryRepository
from app.infrastructure.ozon_reports_repository import OzonReportsRepository
from app.infrastructure.ozon_source_revisions import RevisionReport
from app.infrastructure.ozon_stock_repository import OzonStockRepository
from app.infrastructure.ozon_tariff_catalog import INDEX as OZON_TARIFF_INDEX
from app.infrastructure.spp_history_repository import SqlAlchemySppHistoryRepository
from app.infrastructure.stock_repository import SqlAlchemyStockUnitOfWork
from app.infrastructure.supply_arrival_stock_repository import SupplyArrivalStockRepository
from app.infrastructure.wb_hourly_price_repository import (
    SqlAlchemyDailyPriceCloser,
    SqlAlchemyHourlyPriceWriter,
)
from app.infrastructure.wb_hourly_price_repository import catalog_items as wb_catalog_items
from app.infrastructure.wb_product_rating_repository import SqlAlchemyWbRatingWriter
from app.infrastructure.wb_standard_costs_repository import SqlAlchemyWbStandardCostsUnitOfWork
from app.infrastructure.yandex_analytics_repository import YandexAnalyticsRepository
from app.infrastructure.yandex_price_history_repository import YandexDailyPriceRepository
from app.integrations.google_test_orders import LEGACY_ORDER_SOURCES, ozon_account
from app.integrations.google_week_client import GoogleWeekClient
from app.integrations.ozon_procurement_sheet import OzonProcurementSheet
from app.jobs.async_locks import hold
from app.jobs.locks import SyncJobBusyError
from app.orders.ozon_async import sync_configured_store
from app.ozon.async_logistics import AsyncLogisticsClient
from app.ozon.async_price_changes import AsyncPriceChangeClient
from app.ozon.async_promotions import AsyncPromotionsClient
from app.ozon.async_storage import AsyncStorageClient
from app.ozon.price_normalizer import fbo_commission_observation, seller_observation, website_observation
from app.ozon.tokens import get_order_credentials
from app.repositories import core
from app.stock.inbound_supplies import build_service as build_inbound_service
from app.stock.supply_arrivals import source_key as supply_arrivals_source_key
from app.wb import api as wb_api
from app.wb import tokens as wb_tokens
from app.wb.hourly_prices import (
    WbHourlyPriceService,
    seller_prices_from_payload,
    storefront_result_from_payload,
)

if TYPE_CHECKING:
    from app.application.agent_ozon import AgentOzonService
    from app.application.agent_rating import AgentRatingService
    from app.infrastructure.async_resources import AsyncResources


def marketplace_yandex_repository(database: AsyncDatabase) -> MarketplaceYandexRepository:
    return MarketplaceYandexRepository(database)


def marketplace_ozon_repository(database: AsyncDatabase) -> MarketplaceOzonRepository:
    return MarketplaceOzonRepository(database)


def marketplace_wb_repository(database: AsyncDatabase) -> MarketplaceWbRepository:
    return MarketplaceWbRepository(database)


def ozon_limits_service(database: "AsyncDatabase") -> OzonLimitsService:
    return OzonLimitsService(OzonLimitsRepository(database))


def ozon_analytics_service(
    database: "AsyncDatabase", inbound: InboundReadRepository | None = None
) -> OzonAnalyticsService:
    return OzonAnalyticsService(OzonAnalyticsRepository(database, inbound=inbound))


def ozon_procurement_service(resources: "AsyncResources") -> ProcurementService:
    source = OzonProcurementRepository(
        resources.database,
        settings.ozon_advertising_daily_path,
        partial(
            OzonListRevisionReader(
                resources.database,
                settings.ozon_products_cache_import_marker,
                advertising_daily=settings.ozon_advertising_daily_path,
                advertising_credentials=settings.ozon_tokens_path,
            ).report_revision,
            RevisionReport.PROCUREMENT,
            tuple(STORES),
        ),
    )
    destination = ProcurementDestination(
        document_id=settings.ozon_procurement_document_id,
        sheet_id=settings.ozon_procurement_sheet_id,
    )
    return ProcurementService(
        source,
        OzonProcurementSheet(
            GoogleWeekClient(resources.http), destination, OzonProcurementPublications(resources.database)
        ),
    )


def ozon_reports_service(resources: "AsyncResources") -> OzonReportsService:
    async def categories(store: str, articles: tuple[str, ...]) -> tuple[OzonProductCategorySelection, ...]:
        return await resources.ozon_categories.products(
            store, get_order_credentials(store), articles, wait_for_fresh=True
        )

    return OzonReportsService(
        OzonReportsRepository(resources.database, getattr(resources, "inbound", None)),
        lambda: datetime.now(UTC),
        categories,
    )


def ozon_margin_service(resources: "AsyncResources") -> OzonMarginService:
    return OzonMarginService(
        OzonMarginRepository(resources.database, settings.ozon_advertising_daily_path),
        dimensions=lambda store, articles: ozon_logistics_client(resources, store).dimensions(articles),
    )


def fbo_stock_service(resources: "AsyncResources") -> FboStockService:
    return FboStockService(FboStockRepository(resources.database))


def feature_toggle_service(
    database: "AsyncDatabase", definitions: tuple[FeatureToggleDefinition, ...] | None = None
) -> FeatureToggleService:
    return FeatureToggleService(
        SqlAlchemyFeatureToggleRepository(database),
        FEATURE_TOGGLES.definitions if definitions is None else definitions,
    )


def _wb_storefront_products(nm_ids: tuple[str, ...]) -> WbStorefrontResult:
    return storefront_result_from_payload(wb_api.get_storefront_products(nm_ids))


def _wb_seller_prices(store_slug: str, nm_ids: tuple[str, ...]) -> tuple[WbSellerPrice, ...]:
    if not nm_ids:
        return ()
    token = wb_tokens.get_token(store_slug)
    goods: list[dict] = []
    for start in range(0, len(nm_ids), wb_api.PRICES_PAGE_LIMIT):
        batch = [int(nm_id) for nm_id in nm_ids[start : start + wb_api.PRICES_PAGE_LIMIT]]
        goods.extend(wb_api.get_goods_prices_by_nm_ids(token, batch))
    return seller_prices_from_payload(goods)


def wb_product_rating_service(database_path: Callable[[], Path] | None = None) -> WbProductRatingService:
    return WbProductRatingService(SqlAlchemyWbRatingWriter(database_path or (lambda: core.DB_PATH)))


def ephemerides_goal_repository() -> WeeklyGoalRepository:
    return WeeklyGoalRepository(database_for_path(core.DB_PATH))


class ApplicationContainer:
    @property
    def spp_history(self) -> SppHistoryService:
        return SppHistoryService(
            SqlAlchemySppHistoryRepository(database_for_path(self._database_path()).session_factory)
        )

    def __init__(self, database_path: Callable[[], Path] | None = None) -> None:
        self._database_path = database_path or (lambda: core.DB_PATH)
        self.inbound_supplies = build_inbound_service(self._database_path)
        self.passwords = Pbkdf2PasswordService()
        self.health = DatabaseHealthService(self._database_path)
        self.identity = IdentityService(
            unit_of_work_factory=self._identity_unit_of_work,
            password_service=self.passwords,
            session_ttl=timedelta(days=settings.session_ttl_days),
        )
        self.stock = StockMovementService(
            unit_of_work_factory=self._stock_unit_of_work,
            clock=lambda: datetime.now(UTC),
        )
        self.wb_standard_costs = WbStandardCostsService(self._wb_standard_costs_unit_of_work)
        self.wb_hourly_prices = WbHourlyPriceService(
            catalog_items=wb_catalog_items,
            storefront_products=_wb_storefront_products,
            seller_prices=_wb_seller_prices,
            wallet_discount=wb_api.get_default_wallet_discount_percent,
            wallet_price=calculate_wallet_price,
            writer=SqlAlchemyHourlyPriceWriter(self._database_path),
        )
        self.yandex_daily_price_closer = YandexPriceHistoryService(
            YandexDailyPriceRepository(self._database_path)
        )
        self.wb_daily_price_closer = SqlAlchemyDailyPriceCloser(self._database_path)
        self.wb_product_rating = wb_product_rating_service(self._database_path)
        self.yandex_analytics = YandexAnalyticsService(
            YandexAnalyticsRepository(), lambda: datetime.now(MOSCOW_TIMEZONE)
        )

    def _identity_unit_of_work(self) -> SqlAlchemyIdentityUnitOfWork:
        database = database_for_path(self._database_path())
        return SqlAlchemyIdentityUnitOfWork(database.session_factory)

    def _stock_unit_of_work(self) -> SqlAlchemyStockUnitOfWork:
        database = database_for_path(self._database_path())
        return SqlAlchemyStockUnitOfWork(database.session_factory)

    def _wb_standard_costs_unit_of_work(self) -> SqlAlchemyWbStandardCostsUnitOfWork:
        database = database_for_path(self._database_path())
        return SqlAlchemyWbStandardCostsUnitOfWork(database.session_factory)


def supply_arrival_stock_service(resources: "AsyncResources") -> SupplyArrivalStockService:
    return SupplyArrivalStockService(
        SupplyArrivalStockRepository(resources.database),
        supply_arrivals_source_key(),
        lambda: datetime.now(UTC),
    )


def ozon_logistics_client(resources: "AsyncResources", store: str) -> AsyncLogisticsClient:
    return AsyncLogisticsClient(
        resources.http,
        get_order_credentials(store),
        request_attempts=settings.ozon_logistics_request_attempts,
    )


def ozon_logistics_service(resources: "AsyncResources", store: str) -> OzonLogisticsService:
    client = ozon_logistics_client(resources, store)

    async def evidence(period: LogisticsPeriod, articles: tuple[str, ...]) -> LogisticsEvidence:
        paused = await OzonStockRepository(resources.database).paused_products((store,))
        return await client.evidence(
            period, articles, excluded_articles=frozenset(item.article for item in paused)
        )

    return OzonLogisticsService(
        store,
        AsyncLogisticsRepository(resources.database),
        evidence,
        lambda: datetime.now(UTC),
        OzonCabinetRepository(resources.database).cost_parameters,
    )


def ozon_storage_service(resources: "AsyncResources", store: str) -> OzonStorageService:
    return OzonStorageService(
        store,
        AsyncStorageRepository(resources.database),
        AsyncStorageClient(resources.http, get_order_credentials(store)),
        lambda: datetime.now(UTC),
        OzonCabinetRepository(resources.database).cost_parameters,
    )


def ozon_warehouse_service(resources: "AsyncResources") -> OzonWarehouseService:
    return OzonWarehouseService(resources.ozon_warehouses, resources.orders)


def ozon_history_service(resources: "AsyncResources") -> OzonHistoryService:
    return OzonHistoryService(OzonHistoryRepository(resources.database, settings.ozon_advertising_daily_path))


def ozon_related_service(resources: "AsyncResources", store: str) -> OzonRelatedService:
    async def models(articles: tuple[str, ...]) -> OzonModelProducts:
        return await resources.ozon_related.load(store, get_order_credentials(store), articles)

    return OzonRelatedService(lambda: resources.catalog.ozon_products(store, working_only=True), models)


def ozon_promotion_entry_service(resources: "AsyncResources", store: str) -> OzonPromotionEntryService:
    @asynccontextmanager
    async def lock(article: str) -> AsyncIterator[None]:
        try:
            async with hold(OZON_PROMOTIONS.entry_lock_prefix + store + ":" + article, resources.database):
                yield
        except SyncJobBusyError:
            raise OzonEntryBusyError() from None

    async def refresh(evidence: OzonEntryEvidence) -> OzonEntryRefreshedPrices:
        now = datetime.now(UTC)
        seller = seller_observation(evidence.prices, now)
        websites = tuple(
            WebsiteEvidence(
                product_id=evidence.identity.id,
                action_id=item.action.id,
                source=OzonPriceSource.PRODUCTS
                if item.status == OzonPromotionStatus.PARTICIPATING
                else OzonPriceSource.CANDIDATES,
                received_at=now,
                prices=item.product.website_prices.prices_by_schema[scheme.value.upper()],
                scheme=scheme,
            )
            for item in evidence.promotions.items
            if item.product and item.product.website_prices
            for scheme in OZON_PRICES.website_schemes
            if scheme.value.upper() in item.product.website_prices.prices_by_schema
        )
        website = website_observation(
            PriceIdentity(product_id=evidence.identity.id, offer_id=evidence.identity.offer_id), websites, now
        )
        commission = fbo_commission_observation(evidence.prices, now)
        await resources.prices.save(store, (seller, website))
        await resources.commissions.save(store, (commission,))
        values = PriceValues.model_validate(
            {change.field.value: change.value for change in (*seller.changes, *website.changes)}
        )
        return OzonEntryRefreshedPrices(
            prices=values, commission=commission_snapshot(commission.value, values.seller_price, now)
        )

    return OzonPromotionEntryService(
        OzonPromotionEntryRepository(resources.database),
        AsyncPromotionsClient(resources.http, get_order_credentials(store)),
        ozon_promotions_service(resources, store),
        OzonCabinetRepository(resources.database).boost_settings,
        ozon_tariff_service(resources, store).calculate,
        lock,
        refresh,
        lambda: datetime.now(UTC),
    )


def ozon_promotions_service(resources: "AsyncResources", store: str) -> OzonPromotionsService:
    credentials = get_order_credentials(store)
    scope = sha256(f"{store}:{credentials.client_id}:{credentials.api_key}".encode()).hexdigest()
    return OzonPromotionsService(
        AsyncPromotionsClient(resources.http, credentials),
        lambda: resources.catalog.ozon_products(store, working_only=True),
        resources.ozon_promotions_cache,
        scope,
        lambda: datetime.now(UTC),
    )


def ozon_price_change_service(resources: "AsyncResources", store: str) -> OzonPriceChangeService:
    from app.economics.ozon_price_changes import observations, price_values

    @asynccontextmanager
    async def lock(article: str, *, prefix: str = OZON_PRICE_CHANGES.lock_prefix) -> AsyncIterator[None]:
        try:
            async with hold(prefix + store + ":" + article, resources.database):
                yield
        except SyncJobBusyError:
            raise OzonPriceChangeBusyError() from None

    async def refresh(evidence: OzonPriceChangeEvidence) -> PriceValues:
        async with hold(OZON_PRICES.lock_prefix + store, resources.database):
            await resources.prices.close_days(store, evidence.received_at)
            await resources.prices.save(store, observations(evidence))
            await resources.commissions.save(
                store, (fbo_commission_observation(evidence.prices, evidence.received_at),)
            )
        return price_values(evidence)

    return OzonPriceChangeService(
        OzonPriceChangeRepository(resources.database),
        lambda: AsyncPriceChangeClient(resources.http, get_order_credentials(store)),
        lambda: ozon_promotions_service(resources, store),
        lock,
        refresh,
        lambda: datetime.now(UTC),
        promotion_lock=partial(lock, prefix=OZON_PROMOTIONS.entry_lock_prefix),
    )


def ozon_tariff_service(resources: "AsyncResources", store: str = "") -> OzonTariffService:
    async def category(article: str) -> OzonCategorySelection:
        return await resources.ozon_categories.product(store, get_order_credentials(store), article)

    return OzonTariffService(OZON_TARIFF_INDEX, category, lambda: datetime.now(TIME.moscow_timezone).date())


def ozon_google_export_service(resources: "AsyncResources") -> OzonGoogleExport:
    return OzonGoogleExport(resources, OzonAnalyticsRepository(resources.database, inbound=resources.inbound))


def google_stock_test_service(resources: "AsyncResources") -> GoogleStockTestExport:
    read_models = AsyncReadModels(resources.database)

    async def read_table(marketplace: Marketplace, now: datetime) -> StockTable:
        return await read_models.read(partial(stock_table, marketplace, now))

    async def read_catalog(marketplace: Marketplace) -> StockTestCatalog:
        return await read_models.read(partial(order_catalog, marketplace))

    async def read_account(
        marketplace: Marketplace, store: str, period: StockTestOrderPeriod
    ) -> StockTestAccountOrders:
        if marketplace == Marketplace.OZON:
            return await ozon_account(resources.http, store, period)
        return await asyncio.to_thread(LEGACY_ORDER_SOURCES[marketplace], store, period)

    return GoogleStockTestExport(
        GoogleStockTestRepository(resources.database),
        read_table,
        GoogleWeekClient(resources.http),
        GoogleTestOrderReport(read_catalog, read_account),
    )


def database_backup_service(resources: "AsyncResources") -> DatabaseBackupService:
    from app.infrastructure.database_backup_store import DatabaseBackupStore
    from app.integrations.database_backup_drive import DatabaseBackupDrive

    return DatabaseBackupService(
        DatabaseBackupStore(settings), DatabaseBackupDrive(resources.client, settings)
    )


def ozon_cabinet_service(resources: "AsyncResources") -> OzonCabinetService:
    async def load_orders(query: OzonProductsQuery) -> OzonBuyoutEvidence:
        result = await sync_configured_store(
            query.stores[0],
            OrderPeriod(
                start=query.period_from,
                end=query.period_to + timedelta(days=1),
            ),
            resources,
            wait_for_lock=True,
            retry_incomplete_days=True,
        )
        if result is None or result.errors:
            raise ValueError("Order refresh unavailable")
        credentials = get_order_credentials(query.stores[0])
        lines = await OzonCabinetRepository(resources.database).buyout_lines(query)
        returns = await AsyncLogisticsClient(resources.http, credentials).returns(
            tuple(dict.fromkeys(line.order_key for line in lines)), ReturnsFilter(return_schema=None)
        )
        return OzonBuyoutEvidence(
            turnover=await AsyncTurnoverRepository(resources.database).load(query),
            lines=lines,
            returns=returns,
        )

    return OzonCabinetService(
        OzonCabinetRepository(resources.database, article_daily_path=settings.ozon_advertising_daily_path),
        load_orders,
        AsyncLogisticsRepository(resources.database).articles,
        lambda: datetime.now(UTC),
    )


def agent_ozon_service(resources: "AsyncResources") -> "AgentOzonService":
    from app.application.agent_ozon import AgentOzonService
    from app.infrastructure.agent_ozon_repository import AgentOzonRepository
    from app.infrastructure.ozon_economics_repository import OzonEconomicsRepository

    async def stored_categories(
        store: str, articles: tuple[str, ...]
    ) -> tuple[OzonProductCategorySelection, ...]:
        return ()

    return AgentOzonService(
        AgentOzonRepository(resources.database, resources.inbound),
        OzonEconomicsRepository(resources.database, inbound=resources.inbound),
        OzonReportsService(
            OzonReportsRepository(resources.database, resources.inbound),
            lambda: datetime.now(UTC),
            stored_categories,
        ),
        ozon_history_service(resources),
        ozon_analytics_service(resources.database, resources.inbound),
    )


def agent_rating_service(resources: "AsyncResources") -> "AgentRatingService":
    from app.application.agent_rating import AgentRatingService
    from app.infrastructure.agent_rating_repository import AgentRatingRepository

    return AgentRatingService(AgentRatingRepository(resources.database))
