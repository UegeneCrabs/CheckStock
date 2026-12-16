import asyncio
from collections.abc import AsyncIterator
from datetime import date, datetime, timedelta
from decimal import DecimalException
from functools import partial
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from pydantic import TypeAdapter, ValidationError
from sqlalchemy.exc import TimeoutError as PoolTimeout

from app.access.economics_preview import require_preview
from app.access.resources import accessible_stores
from app.application.json_representation import JsonBytes
from app.application.loading_cache import CacheBusy, CacheInvalidated, Lookup
from app.application.ozon_logistics import with_new_product_volume
from app.application.ozon_promotion_entry import OzonPromotionEntryService
from app.config import settings
from app.container import (
    ozon_cabinet_service,
    ozon_history_service,
    ozon_logistics_client,
    ozon_promotion_entry_service,
    ozon_promotions_service,
    ozon_related_service,
    ozon_tariff_service,
    ozon_warehouse_service,
)
from app.core.constants import (
    OZON_PROMOTIONS,
    OZON_REPORTS,
    TIME,
    HTTPStatus,
    Marketplace,
    OzonStockView,
    WebErrorCode,
)
from app.core.request_profile import CacheState, cache_state, current_profile, stage
from app.dto.ozon_cabinet import OzonCabinetRecord, OzonCabinets, OzonCabinetUpdate
from app.dto.ozon_calculator import (
    OzonCalculatorPriceResult,
    OzonCalculatorRequest,
    OzonCalculatorRoiRequest,
    OzonCalculatorRoiResult,
    OzonCalculatorTargetRequest,
    OzonCalculatorValues,
)
from app.dto.ozon_commissions import OzonCommissionCalculation, OzonCommissionRequest
from app.dto.ozon_economics import (
    OzonCatalog,
    OzonProductDetail,
    OzonProductListRequest,
    OzonProducts,
    OzonProductsQuery,
    OzonReportPublication,
    OzonReportRequest,
    OzonReportVersionRequest,
    OzonTableMetrics,
)
from app.dto.ozon_history import OzonChartSettings, OzonHistory, OzonHistoryQuery
from app.dto.ozon_logistics import LogisticsCalculation, LogisticsScenario
from app.dto.ozon_logistics_volume import LogisticsTariffOptions
from app.dto.ozon_price_calculator import OzonPriceCalculation, OzonPriceCalculationRequest
from app.dto.ozon_product_list import OzonProductList
from app.dto.ozon_promotion_entry import (
    OzonEntryBusyError,
    OzonEntryConfirm,
    OzonEntryHistory,
    OzonEntryRequest,
    OzonEntryView,
)
from app.dto.ozon_promotions import (
    OzonBoostRecord,
    OzonBoostUpdate,
    OzonPromotionCalculation,
    OzonPromotionCalculationRequest,
    OzonPromotions,
    OzonPromotionsQuery,
    OzonPromotionTableRequest,
    OzonPromotionTableRow,
)
from app.dto.ozon_related import OzonRelatedProducts, OzonRelatedQuery
from app.dto.ozon_tariffs import OzonCategorySelection, OzonTariffCatalog, OzonTariffQuery
from app.dto.ozon_warehouses import OzonWarehouseQuery, OzonWarehouses
from app.economics import ozon_commissions
from app.economics.ozon_calculator import calculate as calculate_scenario
from app.economics.ozon_logistics_volume import calculate as calculate_logistics
from app.economics.ozon_logistics_volume import tariff_options
from app.economics.ozon_promotion_calculator import calculate as calculate_promotion
from app.economics.ozon_promotion_calculator import calculate_table
from app.economics.ozon_roi_calculator import calculate_roi, calculate_target
from app.infrastructure.ozon_cabinet_repository import OzonCabinetConflict, OzonCabinetRepository
from app.infrastructure.ozon_economics_repository import OzonEconomicsRepository
from app.infrastructure.ozon_list_cache import DETAIL_NAMESPACE, FULL_NAMESPACE, METRICS_NAMESPACE
from app.infrastructure.ozon_list_revision import RevisionUnavailable
from app.infrastructure.ozon_logistics_tariffs import CATALOG as LOGISTICS_TARIFFS
from app.infrastructure.ozon_products_report import load_products
from app.infrastructure.ozon_promotion_entry_repository import OzonPromotionEntryRepository
from app.ozon.api import OzonApiError
from app.ozon.tokens import OzonCredentialsNotFoundError
from app.web.client_page import client_page
from app.web.dependencies import AsyncResourcesDependency, CurrentUserDependency
from app.web.json_gzip import OZON_PAGE, EncodingPreferences, require_json_write_response
from app.web.ozon_cached_response import (
    UncompressedReportResponse,
    build_report,
    build_report_json,
    cached_json_response,
    cached_response,
    prepared_response,
)
from app.web.ozon_product_access import calculator_product, require_working_product
from app.web.ozon_react_redirect import redirect_ozon_to_react
from app.web.ozon_tariff_response import commission_tariff_response, logistics_tariff_response

router = APIRouter()


def entry_access(request: Request, store: str) -> None:
    require_preview(request.state.user)
    if store not in accessible_stores(request.state.user, Marketplace.OZON):
        raise HTTPException(HTTPStatus.FORBIDDEN, WebErrorCode.FORBIDDEN)


@router.post("/api/unit-economics-1c/ozon/promotions/entry/preview")
async def entry_preview(
    request: Request, payload: OzonEntryRequest, resources: AsyncResourcesDependency
) -> OzonEntryView:
    entry_access(request, payload.store)
    require_json_write_response(request)
    await require_working_product(resources, payload.store, payload.article)
    try:
        return await ozon_promotion_entry_service(resources, payload.store).preview(
            payload, request.state.user.id, request.state.user.full_name
        )
    except OzonCredentialsNotFoundError:
        raise HTTPException(
            HTTPStatus.BAD_GATEWAY, WebErrorCode.OZON_PROMOTIONS_CREDENTIALS_MISSING
        ) from None


@router.get("/api/unit-economics-1c/ozon/promotions/entry")
async def entry_history(
    request: Request, query: Annotated[OzonPromotionsQuery, Query()], resources: AsyncResourcesDependency
) -> OzonEntryHistory:
    entry_access(request, query.store)
    operations = await OzonPromotionEntryRepository(resources.database).history(
        query.store, query.article, request.state.user.id
    )
    return OzonEntryHistory(items=tuple(OzonPromotionEntryService.view(item) for item in operations))


@router.post("/api/unit-economics-1c/ozon/promotions/entry/{operation_id}/confirm")
async def entry_confirm(
    request: Request,
    operation_id: UUID,
    store: str,
    payload: OzonEntryConfirm,
    resources: AsyncResourcesDependency,
) -> OzonEntryView:
    entry_access(request, store)
    require_json_write_response(request)
    try:
        service = ozon_promotion_entry_service(resources, store)
        operation = await service.owned(operation_id, request.state.user.id, store)
        await require_working_product(resources, store, operation.request.article)
        result = await service.begin(operation)
        if result.start:
            resources.spawn(
                service.execute(operation_id), name=OZON_PROMOTIONS.entry_lock_prefix + str(operation_id)
            )
        return result.view
    except LookupError:
        raise HTTPException(HTTPStatus.NOT_FOUND, WebErrorCode.NOT_FOUND) from None
    except OzonEntryBusyError:
        raise HTTPException(HTTPStatus.CONFLICT, WebErrorCode.SETTINGS_CONFLICT) from None
    except OzonCredentialsNotFoundError:
        raise HTTPException(
            HTTPStatus.BAD_GATEWAY, WebErrorCode.OZON_PROMOTIONS_CREDENTIALS_MISSING
        ) from None


@router.post("/api/unit-economics-1c/ozon/promotions/entry/{operation_id}/check")
async def entry_check(
    request: Request, operation_id: UUID, store: str, resources: AsyncResourcesDependency
) -> OzonEntryView:
    entry_access(request, store)
    require_json_write_response(request)
    try:
        service = ozon_promotion_entry_service(resources, store)
        return await service.check(await service.owned(operation_id, request.state.user.id, store))
    except LookupError:
        raise HTTPException(HTTPStatus.NOT_FOUND, WebErrorCode.NOT_FOUND) from None
    except OzonCredentialsNotFoundError:
        raise HTTPException(
            HTTPStatus.BAD_GATEWAY, WebErrorCode.OZON_PROMOTIONS_CREDENTIALS_MISSING
        ) from None


@router.post("/api/unit-economics-1c/ozon/calculator/calculate", dependencies=[Depends(calculator_product)])
async def calculator_scenario(payload: OzonCalculatorRequest) -> OzonCalculatorValues:
    try:
        return calculate_scenario(payload)
    except (ValueError, DecimalException) as error:
        raise HTTPException(422, WebErrorCode.INVALID_CALCULATOR_SCENARIO) from error


@router.post("/api/unit-economics-1c/ozon/calculator/roi", dependencies=[Depends(calculator_product)])
async def calculator_roi(
    payload: OzonCalculatorRoiRequest, resources: AsyncResourcesDependency
) -> OzonCalculatorRoiResult:
    try:
        return calculate_roi(payload, ozon_tariff_service(resources).calculate)
    except (ValueError, DecimalException) as error:
        raise HTTPException(
            HTTPStatus.UNPROCESSABLE_ENTITY, WebErrorCode.INVALID_CALCULATOR_SCENARIO
        ) from error


@router.post("/api/unit-economics-1c/ozon/calculator/target", dependencies=[Depends(calculator_product)])
async def calculator_target(
    payload: OzonCalculatorTargetRequest, resources: AsyncResourcesDependency
) -> OzonCalculatorPriceResult:
    try:
        return calculate_target(payload, ozon_tariff_service(resources).calculate)
    except (ValueError, DecimalException) as error:
        raise HTTPException(
            HTTPStatus.UNPROCESSABLE_ENTITY, WebErrorCode.INVALID_CALCULATOR_SCENARIO
        ) from error


@router.get("/api/unit-economics-1c/ozon/tariffs", response_model=OzonTariffCatalog)
async def tariffs(request: Request, resources: AsyncResourcesDependency) -> OzonTariffCatalog | Response:
    require_preview(request.state.user)
    return commission_tariff_response(request) or ozon_tariff_service(resources).catalog


@router.get("/api/unit-economics-1c/ozon/category")
async def category(
    request: Request, query: Annotated[OzonTariffQuery, Query()], resources: AsyncResourcesDependency
) -> OzonCategorySelection:
    require_preview(request.state.user)
    if query.store not in accessible_stores(request.state.user, Marketplace.OZON):
        raise HTTPException(403, WebErrorCode.FORBIDDEN)
    await require_working_product(resources, query.store, query.article)
    try:
        return await ozon_tariff_service(resources, query.store).category(query.article)
    except (
        OzonApiError,
        OzonCredentialsNotFoundError,
        ValueError,
        CacheBusy,
        CacheInvalidated,
        TimeoutError,
    ):
        raise HTTPException(502, WebErrorCode.OZON_CATEGORY_UNAVAILABLE) from None


@router.get("/api/unit-economics-1c/ozon/cabinets")
async def cabinets(request: Request, resources: AsyncResourcesDependency) -> OzonCabinets:
    require_preview(request.state.user)
    stores = accessible_stores(request.state.user, Marketplace.OZON)
    return OzonCabinets(items=await OzonCabinetRepository(resources.database).views(stores))


@router.get("/api/unit-economics-1c/ozon/related")
async def related_products(
    request: Request, query: Annotated[OzonRelatedQuery, Query()], resources: AsyncResourcesDependency
) -> OzonRelatedProducts:
    require_preview(request.state.user)
    if query.store not in accessible_stores(request.state.user, Marketplace.OZON):
        raise HTTPException(403, WebErrorCode.FORBIDDEN)
    await require_working_product(resources, query.store, query.article)
    try:
        return await ozon_related_service(resources, query.store).related(query.article)
    except LookupError:
        raise HTTPException(404, WebErrorCode.NOT_FOUND) from None
    except (
        OzonApiError,
        OzonCredentialsNotFoundError,
        ValueError,
        CacheBusy,
        CacheInvalidated,
        TimeoutError,
    ):
        raise HTTPException(502, WebErrorCode.OZON_RELATED_UNAVAILABLE) from None


@router.get("/api/unit-economics-1c/ozon/warehouses", response_model=OzonWarehouses)
async def product_warehouses(
    request: Request,
    query: Annotated[OzonWarehouseQuery, Query()],
    resources: AsyncResourcesDependency,
) -> OzonWarehouses | Response:
    require_preview(request.state.user)
    stores = accessible_stores(request.state.user, Marketplace.OZON)
    if query.store not in stores:
        raise HTTPException(HTTPStatus.FORBIDDEN, WebErrorCode.FORBIDDEN)
    service = ozon_warehouse_service(resources)
    cache = resources.ozon_warehouse_cache

    async def lookup(day: date, level: int | None) -> Lookup[JsonBytes]:
        return await cache.lookup(stores, query, day, level, partial(service.read, query, day))

    try:
        if cache.enabled:
            return await cached_json_response(request, cache.today, lookup)
        return await cache.read_uncached(partial(service.read, query, cache.today()))
    except (CacheBusy, CacheInvalidated, TimeoutError, PoolTimeout):
        raise HTTPException(503, "report_temporarily_unavailable", headers={"Retry-After": "1"}) from None
    except LookupError:
        raise HTTPException(HTTPStatus.NOT_FOUND, WebErrorCode.NOT_FOUND) from None


@router.get("/api/unit-economics-1c/ozon/history/settings")
async def history_settings(request: Request, resources: AsyncResourcesDependency) -> OzonChartSettings | None:
    require_preview(request.state.user)
    return await ozon_history_service(resources).chart_settings(int(request.state.user["id"]))


@router.put("/api/unit-economics-1c/ozon/history/settings")
async def save_history_settings(
    request: Request, payload: OzonChartSettings, resources: AsyncResourcesDependency
) -> OzonChartSettings:
    require_preview(request.state.user)
    require_json_write_response(request)
    return await ozon_history_service(resources).save_chart_settings(int(request.state.user["id"]), payload)


@router.get("/api/unit-economics-1c/ozon/history", response_model=OzonHistory)
async def product_history(
    request: Request, query: Annotated[OzonHistoryQuery, Query()], resources: AsyncResourcesDependency
) -> OzonHistory | Response:
    require_preview(request.state.user)
    access = accessible_stores(request.state.user, Marketplace.OZON)
    if query.store not in access:
        raise HTTPException(403, WebErrorCode.FORBIDDEN)
    capacity = resources.ozon_list_cache
    service = ozon_history_service(resources)

    async def lookup(day: date, level: int | None) -> Lookup[JsonBytes]:
        return await capacity.lookup_history(access, query, day, level, partial(service.history, query, day))

    try:
        if capacity.history_enabled:
            return await cached_json_response(request, capacity.today, lookup)
        cache_state("history", CacheState.BYPASS)
        day = capacity.today()
        selection = OzonProductsQuery(
            stores=(query.store,),
            article=query.article,
            period_from=day - timedelta(days=query.days - 1),
            period_to=day,
        )
        return await build_report(
            capacity, partial(service.history, query, day), selection=selection, day=day
        )
    except LookupError:
        raise HTTPException(404, WebErrorCode.NOT_FOUND) from None


@router.get("/api/unit-economics-1c/ozon/promotions")
async def product_promotions(
    request: Request, query: Annotated[OzonPromotionsQuery, Query()], resources: AsyncResourcesDependency
) -> OzonPromotions:
    require_preview(request.state.user)
    if query.store not in accessible_stores(request.state.user, Marketplace.OZON):
        raise HTTPException(HTTPStatus.FORBIDDEN, WebErrorCode.FORBIDDEN)
    await require_working_product(resources, query.store, query.article)
    try:
        return await ozon_promotions_service(resources, query.store).promotions(query.article)
    except LookupError:
        raise HTTPException(HTTPStatus.NOT_FOUND, WebErrorCode.NOT_FOUND) from None
    except OzonCredentialsNotFoundError:
        raise HTTPException(
            HTTPStatus.BAD_GATEWAY, WebErrorCode.OZON_PROMOTIONS_CREDENTIALS_MISSING
        ) from None
    except OzonApiError as error:
        code = (
            WebErrorCode.OZON_PROMOTIONS_ACCESS_DENIED
            if error.status in (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN)
            else WebErrorCode.OZON_PROMOTIONS_UNAVAILABLE
        )
        raise HTTPException(HTTPStatus.BAD_GATEWAY, code) from None
    except (ValueError, TimeoutError):
        raise HTTPException(HTTPStatus.BAD_GATEWAY, WebErrorCode.OZON_PROMOTIONS_UNAVAILABLE) from None


@router.post("/api/unit-economics-1c/ozon/promotions/calculate", dependencies=[Depends(calculator_product)])
async def promotion_scenario(
    payload: OzonPromotionCalculationRequest, resources: AsyncResourcesDependency
) -> OzonPromotionCalculation:
    try:
        settings = await OzonCabinetRepository(resources.database).boost_settings()
        return calculate_promotion(payload, ozon_tariff_service(resources).calculate, settings.values)
    except (ValueError, DecimalException) as error:
        raise HTTPException(
            HTTPStatus.UNPROCESSABLE_ENTITY, WebErrorCode.INVALID_CALCULATOR_SCENARIO
        ) from error


@router.post("/api/unit-economics-1c/ozon/promotions/table", dependencies=[Depends(calculator_product)])
async def promotion_table(
    request: Request, payload: OzonPromotionTableRequest, resources: AsyncResourcesDependency
) -> tuple[OzonPromotionTableRow, ...]:
    require_preview(request.state.user)
    try:
        settings = await OzonCabinetRepository(resources.database).boost_settings()
        return calculate_table(payload, ozon_tariff_service(resources).calculate, settings.values)
    except (ValueError, DecimalException) as error:
        raise HTTPException(
            HTTPStatus.UNPROCESSABLE_ENTITY, WebErrorCode.INVALID_CALCULATOR_SCENARIO
        ) from error


@router.get("/api/unit-economics-1c/ozon/promotions/settings")
async def promotion_settings(request: Request, resources: AsyncResourcesDependency) -> OzonBoostRecord:
    require_preview(request.state.user)
    return await OzonCabinetRepository(resources.database).boost_settings()


@router.put("/api/unit-economics-1c/ozon/promotions/settings")
async def save_promotion_settings(
    request: Request, payload: OzonBoostUpdate, resources: AsyncResourcesDependency
) -> OzonBoostRecord:
    require_preview(request.state.user)
    require_json_write_response(request)
    try:
        return await ozon_cabinet_service(resources).save_boost(payload, request.state.user.full_name)
    except OzonCabinetConflict as error:
        raise HTTPException(HTTPStatus.CONFLICT, WebErrorCode.SETTINGS_CONFLICT) from error


@router.get("/api/unit-economics-1c/ozon/cabinets/{store}")
async def cabinet(request: Request, store: str, resources: AsyncResourcesDependency) -> OzonCabinetRecord:
    require_preview(request.state.user)
    if store not in accessible_stores(request.state.user, Marketplace.OZON):
        raise HTTPException(403, WebErrorCode.FORBIDDEN)
    records = await OzonCabinetRepository(resources.database).settings((store,))
    return records[0]


@router.put("/api/unit-economics-1c/ozon/cabinets/{store}")
async def save_cabinet(
    request: Request,
    store: str,
    payload: OzonCabinetUpdate,
    resources: AsyncResourcesDependency,
) -> OzonCabinetRecord:
    require_preview(request.state.user)
    if store not in accessible_stores(request.state.user, Marketplace.OZON):
        raise HTTPException(403, WebErrorCode.FORBIDDEN)
    require_json_write_response(request)
    try:
        record = await ozon_cabinet_service(resources).save(store, payload, request.state.user.full_name)
        resources.ozon_list_cache.invalidate_store(store)
        return record
    except OzonCabinetConflict as error:
        raise HTTPException(409, WebErrorCode.SETTINGS_CONFLICT) from error


@router.post("/api/unit-economics-1c/ozon/logistics/calculate")
async def logistics_calculation(request: Request, payload: LogisticsScenario) -> LogisticsCalculation:
    require_preview(request.state.user)
    try:
        return calculate_logistics(payload, LOGISTICS_TARIFFS, datetime.now(TIME.moscow_timezone).date())
    except (ValueError, DecimalException) as error:
        raise HTTPException(422, WebErrorCode.INVALID_CALCULATOR_SCENARIO) from error


@router.get("/api/unit-economics-1c/ozon/logistics/tariffs", response_model=LogisticsTariffOptions)
async def logistics_tariffs(request: Request) -> LogisticsTariffOptions | Response:
    require_preview(request.state.user)
    day = datetime.now(TIME.moscow_timezone).date()
    return logistics_tariff_response(day) or tariff_options(LOGISTICS_TARIFFS, day)


@router.get("/api/unit-economics-1c/ozon/catalog")
async def catalog(
    request: Request, resources: AsyncResourcesDependency, stock: OzonStockView = OzonStockView.WORKING
) -> OzonCatalog:
    require_preview(request.state.user)
    stores = accessible_stores(request.state.user, Marketplace.OZON)
    repo = OzonEconomicsRepository(
        resources.database, article_daily_path=settings.ozon_advertising_daily_path
    )
    return await repo.catalog(stores, stock_view=stock)


async def load_table_metrics(
    resources: AsyncResourcesDependency, selection: OzonProductsQuery, custom: bool, day: date
) -> OzonTableMetrics:
    repo = OzonEconomicsRepository(
        resources.database, article_daily_path=settings.ozon_advertising_daily_path, inbound=resources.inbound
    )
    last_complete_day = day - timedelta(days=1) if custom else selection.period_to
    return await repo.metrics(selection, last_complete_day, custom, today=day)


@router.get("/api/unit-economics-1c/ozon/table-version")
async def table_version(
    request: Request,
    query: Annotated[OzonReportVersionRequest, Query()],
    resources: AsyncResourcesDependency,
) -> OzonReportPublication | None:
    require_preview(request.state.user)
    stores = accessible_stores(request.state.user, Marketplace.OZON)
    if query.store and query.store not in stores:
        raise HTTPException(403, WebErrorCode.FORBIDDEN)
    service = resources.ozon_list_cache
    day = service.today()
    selection = query.query_on(stores, day)
    custom = bool(query.date_from)
    policy = getattr(request.state, "json_gzip_policy", None)
    level = policy[1] if policy else None
    if query.view == "metrics" and service.enabled:
        return await service.watch_publication(
            service.cache,
            METRICS_NAMESPACE,
            _metrics_json,
            stores,
            selection,
            custom,
            day,
            level,
            partial(load_table_metrics, resources, selection, custom, day),
        )
    if query.view == "full" and service.full_enabled:
        return await service.watch_publication(
            service.full_cache,
            FULL_NAMESPACE,
            _report_json,
            stores,
            selection,
            custom,
            day,
            level,
            partial(load_products, resources, selection, custom=custom, today=day),
        )
    return None


@router.get("/api/unit-economics-1c/ozon/table-events", response_class=StreamingResponse)
async def table_events(
    request: Request,
    query: Annotated[OzonReportVersionRequest, Query()],
    resources: AsyncResourcesDependency,
) -> StreamingResponse:
    service = resources.ozon_list_cache
    wake = service.publication_event
    ready = await table_version(request, query, resources)

    async def events() -> AsyncIterator[str]:
        nonlocal wake, ready
        last = None
        until = asyncio.get_running_loop().time() + OZON_REPORTS.report_watch_seconds
        while asyncio.get_running_loop().time() < until:
            if ready is not None and ready.version != last:
                yield f"data: {ready.model_dump_json()}\n\n"
                last = ready.version
            else:
                yield ": keepalive\n\n"
            try:
                await asyncio.wait_for(wake.wait(), OZON_REPORTS.report_probe_seconds)
            except TimeoutError:
                pass
            wake = service.publication_event
            ready = await table_version(request, query, resources)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.get("/api/unit-economics-1c/ozon/metrics", response_model=OzonTableMetrics)
async def table_metrics(
    request: Request, query: Annotated[OzonReportRequest, Query()], resources: AsyncResourcesDependency
) -> OzonTableMetrics | Response:
    require_preview(request.state.user)
    stores = accessible_stores(request.state.user, Marketplace.OZON)
    if (query.store and query.store not in stores) or (query.article and not query.store):
        raise HTTPException(403, WebErrorCode.FORBIDDEN)
    service = resources.ozon_list_cache
    custom = bool(query.date_from)

    async def load(selection: OzonProductsQuery, day: date) -> OzonTableMetrics:
        return await load_table_metrics(resources, selection, custom, day)

    if not service.enabled:
        day = service.today()
        selection = query.query_on(stores, day)
        return await build_report_json(
            service, _metrics_json, partial(load, selection, day), day=day, scope=selection.stores
        )

    async def lookup(selection: OzonProductsQuery, day: date, level: int | None) -> Lookup[JsonBytes]:
        return await service.lookup_as(
            service.cache,
            METRICS_NAMESPACE,
            _metrics_json,
            stores,
            selection,
            custom,
            day,
            level,
            partial(load, selection, day),
            requested_version=request.headers.get("X-Ozon-Report-Version"),
        )

    return await cached_response(request, query, stores, service, lookup)


@router.get(
    "/api/unit-economics-1c/ozon/products",
    response_model=OzonProductList,
    summary="Строки таблицы юнит-экономики Ozon",
)
async def product_list(
    request: Request, query: Annotated[OzonProductListRequest, Query()], resources: AsyncResourcesDependency
) -> OzonProductList | Response:
    require_preview(request.state.user)
    stores = accessible_stores(request.state.user, Marketplace.OZON)
    if query.store and query.store not in stores:
        raise HTTPException(403, WebErrorCode.FORBIDDEN)
    service = resources.ozon_list_cache

    async def load(selection: OzonProductsQuery, day: date) -> OzonProductList:
        report = await load_products(
            resources, selection, custom=bool(query.date_from), list_only=True, today=day
        )
        with stage("products.project_list"):
            return OzonProductList.model_validate(report)

    if not service.enabled:
        day = service.today()
        selection = query.query_on(stores, day)
        cache_state("product_list", CacheState.BYPASS)
        return await build_report_json(
            service, _list_json, partial(load, selection, day), day=day, scope=selection.stores
        )

    async def lookup(selection: OzonProductsQuery, day: date, level: int | None) -> Lookup[JsonBytes]:
        return await service.lookup(
            stores, selection, bool(query.date_from), day, level, partial(load, selection, day)
        )

    return await cached_response(request, query, stores, service, lookup)


@router.get("/api/unit-economics-1c/ozon", response_model=OzonProducts | OzonProductDetail)
async def products(
    request: Request, query: Annotated[OzonReportRequest, Query()], resources: AsyncResourcesDependency
) -> OzonProducts | OzonProductDetail | Response:
    require_preview(request.state.user)
    stores = accessible_stores(request.state.user, Marketplace.OZON)
    if (query.store and query.store not in stores) or (query.article and not query.store):
        raise HTTPException(403, WebErrorCode.FORBIDDEN)

    load = partial(load_products, resources, custom=bool(query.date_from))

    async def standard_response() -> Response:
        preferences = EncodingPreferences.read(request.headers)
        standard = resources.ozon_products_cache
        compressed = preferences.prefers_gzip and (
            standard.revision is None or standard.gzip_enabled and "range" not in request.headers
        )
        if not compressed and not preferences.permits("identity"):
            raise HTTPException(406, headers={"Vary": "Accept-Encoding"})
        request.state.ozon_products_representation = True
        for _ in range(2):
            try:
                entry = await standard.get(query.query(stores), load, accepts_gzip=compressed)
                break
            except CacheInvalidated:
                continue
            except (CacheBusy, TimeoutError, PoolTimeout, RevisionUnavailable):
                raise HTTPException(
                    503, "report_temporarily_unavailable", headers={"Retry-After": "1"}
                ) from None
        else:
            raise HTTPException(503, "report_revision_changed", headers={"Retry-After": "1"})
        if (profile := current_profile.get()) is not None and standard.revision is not None:
            profile.cache_metrics.update(
                entry_bytes=len(entry.body) + len(entry.gzip_body),
                legacy_bytes=standard.size,
                report_bytes=resources.ozon_list_cache.legacy_size()
                + sum(c.stats.size for c in resources.ozon_list_cache.caches),
            )
        return prepared_response(
            request,
            JsonBytes(entry.body, entry.gzip_body, entry.identity_size),
            compressed=compressed,
            vary=True,
            identity_streams=getattr(resources.ozon_list_cache, "identity_streams", None),
        )

    service = resources.ozon_list_cache
    if query == OzonReportRequest() and not service.full_enabled:
        standard = resources.ozon_products_cache
        if standard.revision is not None and not standard.gzip_enabled:
            preferences = EncodingPreferences.read(request.headers)
            if not preferences.permits("identity"):
                raise HTTPException(406, headers={"Vary": "Accept-Encoding"})
            return UncompressedReportResponse(resources.ozon_list_cache.identity_streams, standard_response)
        return await standard_response()

    async def detail(selection: OzonProductsQuery, day: date) -> OzonProductDetail:
        return await product_detail(resources, await load(selection, today=day))

    if not service.full_enabled:
        cache_state("products", CacheState.BYPASS)
        day = service.today()
        selection = query.query_on(stores, day)
        if selection.article:
            return await build_report(service, partial(detail, selection, day), selection=selection, day=day)
        if not EncodingPreferences.read(request.headers).permits("identity"):
            policy = getattr(request.state, "json_gzip_policy", None)
            if (
                policy is None
                or "range" in request.headers
                or not EncodingPreferences.read(request.headers).prefers_gzip
            ):
                raise HTTPException(406, headers={"Vary": "Accept-Encoding"})
        prepare = partial(
            build_report_json,
            service,
            _report_json,
            partial(load, selection, today=day),
            day=day,
            scope=selection.stores,
        )
        return UncompressedReportResponse(service.identity_streams, prepare)

    async def lookup(selection: OzonProductsQuery, day: date, level: int | None) -> Lookup[JsonBytes]:
        custom = bool(query.date_from)
        if selection.article:

            def lifetime(item: OzonProductDetail) -> float:
                costs = item.product.new_product_costs
                if costs is not None and costs.logistics is not None and costs.logistics.volume_l is None:
                    return service.dimensions_retry
                return float("inf")

            return await service.lookup_as(
                service.detail_cache,
                DETAIL_NAMESPACE,
                _detail_json,
                stores,
                selection,
                custom,
                day,
                level,
                partial(detail, selection, day),
                lifetime=lifetime,
                requested_version=request.headers.get("X-Ozon-Report-Version"),
            )
        return await service.lookup_as(
            service.full_cache,
            FULL_NAMESPACE,
            _report_json,
            stores,
            selection,
            custom,
            day,
            level,
            partial(load, selection, today=day),
            requested_version=request.headers.get("X-Ozon-Report-Version"),
        )

    prepare = partial(cached_response, request, query, stores, service, lookup)
    if not query.article and getattr(request.state, "json_gzip_policy", None) is None:
        return UncompressedReportResponse(service.identity_streams, prepare)
    return await prepare()


_report_json = TypeAdapter(OzonProducts)
_detail_json = TypeAdapter(OzonProductDetail)
_list_json = TypeAdapter(OzonProductList)
_metrics_json = TypeAdapter(OzonTableMetrics)


async def product_detail(resources: AsyncResourcesDependency, result: OzonProducts) -> OzonProductDetail:
    if not result.products:
        raise HTTPException(404, WebErrorCode.NOT_FOUND)
    product = result.products[0]
    costs = product.new_product_costs
    if costs is not None and costs.logistics is not None and costs.logistics.volume_l is None:
        try:
            costs = await with_new_product_volume(
                costs, product.article, ozon_logistics_client(resources, product.store_slug).dimensions
            )
        except (OzonApiError, OzonCredentialsNotFoundError, ValueError):
            pass
        product = product.model_copy(update={"new_product_costs": costs})
    return OzonProductDetail(product=product)


@router.get(OZON_PAGE, response_model=None)
async def page(
    request: Request, resources: AsyncResourcesDependency, current_user: CurrentUserDependency
) -> Response | OzonProducts | OzonProductDetail:
    if request.query_params.get("data") == "1":
        try:
            query = OzonReportRequest.model_validate(
                {key: value for key, value in request.query_params.items() if key != "data"}
            )
        except ValidationError as error:
            raise HTTPException(422, WebErrorCode.INVALID_PERIOD) from error
        return await products(request, query, resources)

    redirect = await redirect_ozon_to_react(request, resources.database, current_user.id, settings.ui_origin)
    return redirect or HTMLResponse(client_page("economics/ozon/dashboard.html"))


@router.post("/api/unit-economics-1c/ozon/prices/calculate", dependencies=[Depends(calculator_product)])
async def calculate_prices(
    payload: OzonPriceCalculationRequest, resources: AsyncResourcesDependency
) -> OzonPriceCalculation:
    try:
        return ozon_tariff_service(resources).calculate(payload)
    except ValueError as error:
        raise HTTPException(422, WebErrorCode.INVALID_PRICE_CALCULATION) from error


@router.post("/api/unit-economics-1c/ozon/commission/calculate")
async def calculate_commission(request: Request, payload: OzonCommissionRequest) -> OzonCommissionCalculation:
    require_preview(request.state.user)
    return ozon_commissions.calculate(payload)
