from typing import Annotated
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException, Query, Request

from app.access.economics_preview import require_preview
from app.access.resources import accessible_stores
from app.application.ozon_price_changes import OzonPriceChangeService
from app.container import ozon_price_change_service
from app.core.constants import (
    OZON_PRICE_CHANGES,
    HTTPStatus,
    Marketplace,
    OzonPriceChangeIssue,
    OzonPriceChangeState,
    WebErrorCode,
)
from app.dto.ozon_price_changes import (
    OzonPriceChangeBusyError,
    OzonPriceChangeConfirm,
    OzonPriceChangeHistory,
    OzonPriceChangeRequest,
    OzonPriceChangeView,
    OzonPriceLimits,
)
from app.dto.ozon_promotions import OzonPromotionsQuery
from app.infrastructure.ozon_price_changes_repository import OzonPriceChangeRepository
from app.ozon.api import OzonApiError
from app.ozon.tokens import OzonCredentialsNotFoundError
from app.web.dependencies import AsyncResourcesDependency
from app.web.json_gzip import require_json_write_response
from app.web.ozon_product_access import require_working_product

router = APIRouter(prefix=OZON_PRICE_CHANGES.api)


def authorize(request: Request, store: str) -> None:
    require_preview(request.state.user)
    if store not in accessible_stores(request.state.user, Marketplace.OZON):
        raise HTTPException(HTTPStatus.FORBIDDEN, WebErrorCode.FORBIDDEN)


@router.post("/preview")
async def preview(
    request: Request,
    payload: OzonPriceChangeRequest,
    resources: AsyncResourcesDependency,
) -> OzonPriceChangeView:
    authorize(request, payload.store)
    require_json_write_response(request)
    await require_working_product(resources, payload.store, payload.article)
    try:
        return await ozon_price_change_service(resources, payload.store).preview(
            payload,
            request.state.user.id,
            request.state.user.full_name,
        )
    except OzonPriceChangeBusyError:
        raise HTTPException(HTTPStatus.CONFLICT, WebErrorCode.OZON_PRICE_CHANGE_IN_PROGRESS) from None
    except OzonCredentialsNotFoundError:
        raise HTTPException(HTTPStatus.BAD_GATEWAY, OzonPriceChangeIssue.ACCESS_DENIED) from None


@router.get("/limits")
async def limits(
    request: Request,
    query: Annotated[OzonPromotionsQuery, Query()],
    resources: AsyncResourcesDependency,
) -> OzonPriceLimits:
    authorize(request, query.store)
    await require_working_product(resources, query.store, query.article)
    try:
        return await ozon_price_change_service(resources, query.store).limits(query.article)
    except OzonCredentialsNotFoundError:
        raise HTTPException(HTTPStatus.BAD_GATEWAY, OzonPriceChangeIssue.ACCESS_DENIED) from None
    except (OzonApiError, ValueError, TimeoutError, httpx.TransportError):
        raise HTTPException(HTTPStatus.BAD_GATEWAY, OzonPriceChangeIssue.UNAVAILABLE) from None


@router.get("")
async def history(
    request: Request,
    query: Annotated[OzonPromotionsQuery, Query()],
    resources: AsyncResourcesDependency,
) -> OzonPriceChangeHistory:
    authorize(request, query.store)
    repository = OzonPriceChangeRepository(resources.database)
    operations = await repository.history(query.store, query.article, request.state.user.id)
    reservation = await repository.reservation(query.store, query.article)
    return OzonPriceChangeHistory(
        items=tuple(OzonPriceChangeService.view(item) for item in operations),
        price_change_in_progress=bool(reservation.owner or reservation.conflict),
    )


@router.post("/{operation_id}/confirm")
async def confirm(
    request: Request,
    operation_id: UUID,
    store: str,
    payload: OzonPriceChangeConfirm,
    resources: AsyncResourcesDependency,
) -> OzonPriceChangeView:
    authorize(request, store)
    try:
        service = ozon_price_change_service(resources, store)
        operation = await service.owned(operation_id, request.state.user.id, store)
        require_json_write_response(request)
        if operation.state == OzonPriceChangeState.PREPARED:
            await require_working_product(resources, store, operation.request.article)
        result = await service.begin(operation)
        if result.start:
            execution = service.execute(operation_id)
            try:
                resources.spawn(execution, name=OZON_PRICE_CHANGES.api + "/" + str(operation_id))
            except RuntimeError:
                execution.close()
                return await service.launch_failed(operation_id)
        return result.view
    except LookupError:
        raise HTTPException(HTTPStatus.NOT_FOUND, WebErrorCode.NOT_FOUND) from None
    except OzonPriceChangeBusyError:
        raise HTTPException(HTTPStatus.CONFLICT, WebErrorCode.OZON_PRICE_CHANGE_IN_PROGRESS) from None
    except OzonCredentialsNotFoundError:
        raise HTTPException(HTTPStatus.BAD_GATEWAY, OzonPriceChangeIssue.ACCESS_DENIED) from None


@router.post("/{operation_id}/check")
async def check(
    request: Request,
    operation_id: UUID,
    store: str,
    resources: AsyncResourcesDependency,
) -> OzonPriceChangeView:
    authorize(request, store)
    try:
        service = ozon_price_change_service(resources, store)
        operation = await service.owned(operation_id, request.state.user.id, store)
        require_json_write_response(request)
        return await service.check(operation)
    except LookupError:
        raise HTTPException(HTTPStatus.NOT_FOUND, WebErrorCode.NOT_FOUND) from None
    except OzonCredentialsNotFoundError:
        raise HTTPException(HTTPStatus.BAD_GATEWAY, OzonPriceChangeIssue.ACCESS_DENIED) from None
