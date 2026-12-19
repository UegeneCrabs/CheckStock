from collections.abc import Awaitable
from functools import partial
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import TypeAdapter

from app.access.authentication import is_active_user
from app.access.resources import accessible_stores
from app.config import settings
from app.container import ozon_analytics_service
from app.core.constants import (
    OZON_ANALYTICS,
    HTTPStatus,
    Marketplace,
    OzonAnalyticsReason,
)
from app.dto.ozon_analytics import (
    OzonAnalyticsAnalyzer,
    OzonAnalyticsAuthor,
    OzonAnalyticsCommentChange,
    OzonAnalyticsCommentKey,
    OzonAnalyticsCommentResponse,
    OzonAnalyticsCommentRevisionsResponse,
    OzonAnalyticsConflict,
    OzonAnalyticsEphemerides,
    OzonAnalyticsForecastSettings,
    OzonAnalyticsHistory,
    OzonAnalyticsNoteCreate,
    OzonAnalyticsNoteResponse,
    OzonAnalyticsNoteUpdate,
    OzonAnalyticsRequestError,
    OzonAnalyticsSales,
    OzonAnalyticsSalesQuery,
    OzonAnalyticsWeekQuery,
)
from app.web.client_page import client_page
from app.web.dependencies import AsyncResourcesDependency, CurrentUserDependency
from app.web.ozon_cached_response import build_report_json
from app.web.ozon_react_redirect import redirect_ozon_to_react

router = APIRouter()
_analyzer_json = TypeAdapter(OzonAnalyticsAnalyzer)
_ephemerides_json = TypeAdapter(OzonAnalyticsEphemerides)
_history_json = TypeAdapter(OzonAnalyticsHistory)
_sales_json = TypeAdapter(OzonAnalyticsSales)


def authorize(request: Request) -> tuple[str, ...]:
    if not is_active_user(request.state.user):
        raise HTTPException(HTTPStatus.FORBIDDEN, OzonAnalyticsReason.INACTIVE_USER)
    return accessible_stores(request.state.user, Marketplace.OZON)


def author(request: Request) -> OzonAnalyticsAuthor:
    authorize(request)
    return OzonAnalyticsAuthor(id=request.state.user.id, name=request.state.user.full_name)


async def invoke[Result](operation: Awaitable[Result]) -> Result:
    try:
        return await operation
    except OzonAnalyticsRequestError as error:
        raise HTTPException(error.status, error.reason) from error
    except OzonAnalyticsConflict as error:
        raise HTTPException(HTTPStatus.CONFLICT, OzonAnalyticsReason.CONFLICT) from error


@router.get(OZON_ANALYTICS.forecast_settings_api + "/{store}", response_model=OzonAnalyticsForecastSettings)
async def forecast_settings(
    request: Request, resources: AsyncResourcesDependency, store: str
) -> OzonAnalyticsForecastSettings:
    return await invoke(
        ozon_analytics_service(resources.database, resources.inbound).forecast_settings(
            authorize(request), store
        )
    )


@router.put(OZON_ANALYTICS.forecast_settings_api + "/{store}", response_model=OzonAnalyticsForecastSettings)
async def save_forecast(
    request: Request, resources: AsyncResourcesDependency, store: str, change: OzonAnalyticsForecastSettings
) -> OzonAnalyticsForecastSettings:
    return await invoke(
        ozon_analytics_service(resources.database, resources.inbound).save_forecast(
            authorize(request), store, change, author(request)
        )
    )


@router.get(OZON_ANALYTICS.analyzer_page, response_class=HTMLResponse)
async def analyzer_page(
    request: Request, resources: AsyncResourcesDependency, current_user: CurrentUserDependency
) -> Response:
    authorize(request)
    redirect = await redirect_ozon_to_react(request, resources.database, current_user.id, settings.ui_origin)
    return redirect or HTMLResponse(client_page("analytics/ozon/analyzer.html"))


@router.get(OZON_ANALYTICS.pages + "/ephemerides", response_class=HTMLResponse)
@router.get(OZON_ANALYTICS.pages + "/ephemerides/comments", response_class=HTMLResponse)
async def ephemerides_page(request: Request) -> HTMLResponse:
    authorize(request)
    return HTMLResponse(client_page("analytics/ozon/ephemerides.html"))


@router.get(OZON_ANALYTICS.pages + "/sales-api", response_class=HTMLResponse)
async def sales_page(request: Request) -> HTMLResponse:
    authorize(request)
    return HTMLResponse(client_page("analytics/ozon/sales-api.html"))


@router.get(OZON_ANALYTICS.analyzer_api, response_model=OzonAnalyticsAnalyzer)
async def analyzer(
    request: Request, resources: AsyncResourcesDependency, query: Annotated[OzonAnalyticsWeekQuery, Query()]
) -> Response:
    service = ozon_analytics_service(resources.database, resources.inbound)
    stores = authorize(request)
    return await invoke(
        build_report_json(
            resources.ozon_list_cache, _analyzer_json, partial(service.analyzer, stores, query), scope=stores
        )
    )


@router.get(OZON_ANALYTICS.api + "/ephemerides", response_model=OzonAnalyticsEphemerides)
async def ephemerides(
    request: Request, resources: AsyncResourcesDependency, query: Annotated[OzonAnalyticsWeekQuery, Query()]
) -> Response:
    service = ozon_analytics_service(resources.database, resources.inbound)
    stores = authorize(request)
    return await invoke(
        build_report_json(
            resources.ozon_list_cache,
            _ephemerides_json,
            partial(service.ephemerides, stores, query),
            scope=stores,
        )
    )


@router.get(OZON_ANALYTICS.api + "/ephemerides/comments", response_model=OzonAnalyticsHistory)
async def comment_history(
    request: Request, resources: AsyncResourcesDependency, query: Annotated[OzonAnalyticsWeekQuery, Query()]
) -> Response:
    service = ozon_analytics_service(resources.database, resources.inbound)
    stores = authorize(request)
    return await invoke(
        build_report_json(
            resources.ozon_list_cache, _history_json, partial(service.history, stores, query), scope=stores
        )
    )


@router.get(OZON_ANALYTICS.api + "/sales-api", response_model=OzonAnalyticsSales)
async def sales(
    request: Request, resources: AsyncResourcesDependency, query: Annotated[OzonAnalyticsSalesQuery, Query()]
) -> Response:
    service = ozon_analytics_service(resources.database, resources.inbound)
    stores = authorize(request)
    return await invoke(
        build_report_json(
            resources.ozon_list_cache, _sales_json, partial(service.sales, stores, query), scope=stores
        )
    )


@router.post(OZON_ANALYTICS.analyzer_notes_api, response_model=OzonAnalyticsNoteResponse)
async def add_note(
    request: Request, resources: AsyncResourcesDependency, payload: OzonAnalyticsNoteCreate
) -> OzonAnalyticsNoteResponse:
    return OzonAnalyticsNoteResponse(
        note=await invoke(
            ozon_analytics_service(resources.database, resources.inbound).create_note(
                authorize(request), payload, author(request)
            )
        )
    )


@router.put(OZON_ANALYTICS.analyzer_notes_api + "/{note_id}", response_model=OzonAnalyticsNoteResponse)
async def edit_note(
    request: Request,
    resources: AsyncResourcesDependency,
    note_id: Annotated[int, Path(gt=0)],
    payload: OzonAnalyticsNoteUpdate,
) -> OzonAnalyticsNoteResponse:
    return OzonAnalyticsNoteResponse(
        note=await invoke(
            ozon_analytics_service(resources.database, resources.inbound).update_note(
                authorize(request), note_id, payload, author(request)
            )
        )
    )


@router.put(OZON_ANALYTICS.api + "/ephemerides/comments", response_model=OzonAnalyticsCommentResponse)
async def save_comment(
    request: Request, resources: AsyncResourcesDependency, payload: OzonAnalyticsCommentChange
) -> OzonAnalyticsCommentResponse:
    return OzonAnalyticsCommentResponse(
        comment=await invoke(
            ozon_analytics_service(resources.database, resources.inbound).save_comment(
                authorize(request), payload, author(request)
            )
        )
    )


@router.get(
    OZON_ANALYTICS.api + "/ephemerides/comments/revisions",
    response_model=OzonAnalyticsCommentRevisionsResponse,
)
async def comment_revisions(
    request: Request,
    resources: AsyncResourcesDependency,
    key: Annotated[OzonAnalyticsCommentKey, Query()],
) -> OzonAnalyticsCommentRevisionsResponse:
    return OzonAnalyticsCommentRevisionsResponse(
        revisions=await invoke(
            ozon_analytics_service(resources.database, resources.inbound).comment_revisions(
                authorize(request), key
            )
        )
    )
