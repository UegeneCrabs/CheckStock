from typing import Annotated

from fastapi import HTTPException, Query, Request

from app.access.economics_preview import require_preview
from app.access.resources import accessible_stores
from app.core.constants import HTTPStatus, Marketplace, OzonProductWorkState, WebErrorCode
from app.dto.ozon_stock import OzonProductQuery
from app.infrastructure.async_resources import AsyncResources
from app.infrastructure.ozon_stock_repository import OzonStockRepository
from app.web.dependencies import AsyncResourcesDependency


async def require_working_product(resources: AsyncResources, store: str, article: str) -> None:
    state = await OzonStockRepository(resources.database).work_state(store, article)
    if state == OzonProductWorkState.NOT_FOUND:
        raise HTTPException(HTTPStatus.NOT_FOUND, WebErrorCode.NOT_FOUND)
    if state == OzonProductWorkState.NO_STOCK:
        raise HTTPException(HTTPStatus.CONFLICT, WebErrorCode.OZON_PRODUCT_NO_STOCK)


async def calculator_product(
    request: Request, product: Annotated[OzonProductQuery, Query()], resources: AsyncResourcesDependency
) -> None:
    require_preview(request.state.user)
    if product.store not in accessible_stores(request.state.user, Marketplace.OZON):
        raise HTTPException(HTTPStatus.FORBIDDEN, WebErrorCode.FORBIDDEN)
    await require_working_product(resources, product.store, product.article)
