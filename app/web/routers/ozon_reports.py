from datetime import date, datetime
from functools import partial
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import TypeAdapter

from app.access.economics_preview import require_preview
from app.access.resources import accessible_stores
from app.application.json_representation import JsonBytes, joined_thread
from app.application.loading_cache import Lookup
from app.container import ozon_cabinet_service, ozon_reports_service
from app.core.constants import OZON_REPORTS, OZON_SCENARIO, TIME, Marketplace, OzonCacheRefreshCause
from app.core.request_profile import CacheState, cache_state
from app.dto.ozon_cabinet import OzonCabinetGoals, OzonCabinetUpdate
from app.dto.ozon_economics import OzonProductsQuery, OzonReportRequest
from app.dto.ozon_reports import (
    OzonFilterResult,
    OzonGoalSettings,
    OzonGoalSettingsChange,
    OzonProfitQuery,
    OzonProfitReport,
    OzonTargetChange,
    OzonTargetConflict,
    OzonTargetExport,
    OzonTargetPreview,
    OzonTargetRecord,
    OzonTargetReport,
)
from app.infrastructure.ozon_cabinet_repository import OzonCabinetConflict, OzonCabinetRepository
from app.infrastructure.ozon_list_cache import TARGET_NAMESPACE
from app.infrastructure.ozon_report_export import build_workbook
from app.web.client_page import client_page
from app.web.dependencies import AsyncResourcesDependency
from app.web.downloads import _download_headers
from app.web.json_gzip import require_json_write_response
from app.web.ozon_cached_response import (
    build_report,
    build_report_json,
    cached_json_response,
    cached_response,
)

router = APIRouter()


def stores_for(request: Request, selected: tuple[str, ...] = ()) -> tuple[str, ...]:
    require_preview(request.state.user)
    allowed = accessible_stores(request.state.user, Marketplace.OZON)
    return selected_stores(allowed, selected)


def selected_stores(allowed: tuple[str, ...], selected: tuple[str, ...]) -> tuple[str, ...]:
    requested = tuple(value.strip().lower() for value in selected if value.strip() and value != "all")
    if any(store not in allowed for store in requested):
        raise HTTPException(403, "forbidden")
    return requested or allowed


@router.get(OZON_REPORTS.pages + "/unit-profit", response_class=HTMLResponse)
async def profit_page(request: Request) -> str:
    stores_for(request)
    return client_page("economics/ozon/unit-profit.html")


@router.get(OZON_REPORTS.pages + "/target-price", response_class=HTMLResponse)
async def target_page(request: Request) -> str:
    stores_for(request)
    return client_page("economics/ozon/target-price.html")


_profit_json = TypeAdapter(OzonProfitReport)


@router.get(OZON_REPORTS.api + "/unit-profit", response_model=OzonProfitReport)
async def profit_data(
    request: Request, query: Annotated[OzonProfitQuery, Query()], resources: AsyncResourcesDependency
) -> OzonProfitReport | Response:
    access = stores_for(request)
    stores = selected_stores(access, query.store)
    cache = resources.ozon_list_cache
    service = ozon_reports_service(resources)

    async def lookup(day: date, level: int | None) -> Lookup[JsonBytes]:
        load = partial(service.profit, query, stores, today=day)
        return await cache.lookup_profit(access, stores, query, day, level, load)

    if cache.profit_enabled:
        return await cached_json_response(request, cache.today, lookup)
    cache_state("unit_profit", CacheState.BYPASS)
    load = partial(service.profit, query, stores)
    return await build_report_json(cache, _profit_json, load, scope=stores)


@router.get(OZON_REPORTS.api + "/unit-profit/filters")
async def profit_filters(
    request: Request, query: Annotated[OzonProfitQuery, Query()], resources: AsyncResourcesDependency
) -> OzonFilterResult:
    stores = stores_for(request, query.store)
    load = partial(ozon_reports_service(resources).filter_options, stores)
    return await build_report(resources.ozon_list_cache, load, scope=stores)


@router.get(OZON_REPORTS.pages + "/unit-profit.xlsx")
async def profit_export(
    request: Request, query: Annotated[OzonProfitQuery, Query()], resources: AsyncResourcesDependency
) -> Response:
    stores = stores_for(request, query.store)

    async def workbook() -> bytes:
        report = await ozon_reports_service(resources).profit(query, stores, export=True)
        return await joined_thread(partial(build_workbook, report))

    body = await build_report(resources.ozon_list_cache, workbook, scope=stores)
    return Response(
        body,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=_download_headers(f"ozon_unit_profit_{query.date_from}_{query.date_to}.xlsx"),
    )


_target_json = TypeAdapter(OzonTargetReport)


@router.get(OZON_REPORTS.api + "/target-price", response_model=OzonTargetReport)
async def target_data(
    request: Request, resources: AsyncResourcesDependency, store: str = "", article: str = ""
) -> OzonTargetReport | Response:
    allowed = stores_for(request)
    stores = selected_stores(allowed, (store,))
    cache = resources.ozon_list_cache
    service = ozon_reports_service(resources)
    query = OzonReportRequest(article=article, period_days=OZON_SCENARIO.advertising_days)
    if not cache.target_enabled:
        cache_state("target_price", CacheState.BYPASS)
        day = cache.today()
        selection = query.query_on(stores, day)
        return await build_report(
            cache, partial(service.target_report, selection, day), selection=selection, day=day
        )

    async def lookup(selection: OzonProductsQuery, day: date, level: int | None) -> Lookup[JsonBytes]:
        return await cache.lookup_as(
            cache.target_cache,
            TARGET_NAMESPACE,
            _target_json,
            allowed,
            selection,
            False,
            day,
            level,
            partial(service.target_report, selection, day),
        )

    return await cached_response(request, query, stores, cache, lookup)


@router.post(OZON_REPORTS.api + "/target-price/{store}/preview")
async def target_preview(
    request: Request, store: str, payload: OzonTargetPreview, resources: AsyncResourcesDependency
) -> OzonTargetReport:
    stores = stores_for(request, (store,))
    cache = resources.ozon_list_cache
    day = cache.today()
    selection = OzonReportRequest(
        article=payload.article, period_days=OZON_SCENARIO.advertising_days
    ).query_on(stores, day)
    report = await build_report(
        cache,
        partial(ozon_reports_service(resources).targets, stores, payload.article, payload),
        selection=selection,
        day=day,
    )
    if not report.rows:
        raise HTTPException(404, "not_found")
    return report


@router.put(OZON_REPORTS.api + "/target-price/{store}/targets")
async def target_save(
    request: Request, store: str, payload: OzonTargetChange, resources: AsyncResourcesDependency
) -> OzonTargetRecord:
    stores_for(request, (store,))
    require_json_write_response(request)
    try:
        record = await ozon_reports_service(resources).save_target(
            store, payload, request.state.user.id, request.state.user.full_name
        )
        resources.ozon_list_cache.invalidate_store(store, cause=OzonCacheRefreshCause.TARGET_SETTINGS)
        return record
    except OzonTargetConflict:
        raise HTTPException(409, "settings_conflict") from None
    except LookupError:
        raise HTTPException(404, "not_found") from None


@router.delete(OZON_REPORTS.api + "/target-price/{store}/targets")
async def target_reset(
    request: Request,
    store: str,
    article: Annotated[str, Query(min_length=1)],
    resources: AsyncResourcesDependency,
    revision: str = "",
) -> OzonTargetRecord:
    return await target_save(request, store, OzonTargetChange(article=article, revision=revision), resources)


@router.get(OZON_REPORTS.api + "/target-price/settings/{store}")
async def goal_settings(
    request: Request, store: str, resources: AsyncResourcesDependency
) -> OzonGoalSettings:
    stores_for(request, (store,))
    record = (await OzonCabinetRepository(resources.database).settings((store,)))[0]
    return OzonGoalSettings(revision=record.revision, values=record.values.goals)


@router.put(OZON_REPORTS.api + "/target-price/settings/{store}")
async def goal_save(
    request: Request, store: str, payload: OzonGoalSettingsChange, resources: AsyncResourcesDependency
) -> OzonGoalSettings:
    stores_for(request, (store,))
    require_json_write_response(request)
    try:
        record = await ozon_cabinet_service(resources).save(
            store,
            OzonCabinetUpdate(
                revision=payload.revision,
                goals=OzonCabinetGoals.model_validate(payload.model_dump(exclude={"revision"})),
            ),
            request.state.user.full_name,
        )
    except OzonCabinetConflict:
        raise HTTPException(409, "settings_conflict") from None
    resources.ozon_list_cache.invalidate_store(store)
    return OzonGoalSettings(revision=record.revision, values=record.values.goals)


@router.post(OZON_REPORTS.api + "/target-price.xlsx")
async def target_export(
    request: Request, payload: OzonTargetExport, resources: AsyncResourcesDependency
) -> Response:
    selected = tuple(dict.fromkeys(row.store_slug for row in payload.rows))
    stores = stores_for(request, selected)
    keys = frozenset((row.store_slug, row.article) for row in payload.rows)
    articles = {article for _, article in keys}
    article = articles.pop() if len(articles) == 1 else ""
    today = resources.ozon_list_cache.today()
    query = OzonReportRequest(article=article, period_days=OZON_SCENARIO.advertising_days).query_on(
        stores, today
    )

    async def workbook() -> bytes:
        report = await ozon_reports_service(resources).target_report(query, today, selected=keys)
        return await joined_thread(partial(build_workbook, report))

    body = await build_report(resources.ozon_list_cache, workbook, day=today, scope=stores)
    return Response(
        body,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=_download_headers(f"ozon_target_price_{datetime.now(TIME.moscow_timezone).date()}.xlsx"),
    )
