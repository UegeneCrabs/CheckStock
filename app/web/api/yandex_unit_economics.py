from dataclasses import dataclass
from datetime import datetime, timedelta
from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import ConfigDict

from app.access.resources import accessible_stores
from app.core.constants import YANDEX_ECONOMICS_API
from app.core.domain import MOSCOW_TIMEZONE
from app.core.stores import StoreSlug
from app.dto.common import DtoModel
from app.dto.yandex_unit_economics import (
    YandexCalculationsResponse,
    YandexCatalogResponse,
    YandexEconomicsError,
    YandexStockResponse,
)
from app.economics.period import parse_economics_period
from app.economics.yandex import read_api

router = APIRouter(
    tags=["Yandex Market unit economics"],
    responses={
        status: {"model": YandexEconomicsError}
        for status in (
            HTTPStatus.BAD_REQUEST,
            HTTPStatus.UNAUTHORIZED,
            HTTPStatus.FORBIDDEN,
            HTTPStatus.NOT_FOUND,
        )
    },
)


class ProductQuery(DtoModel):
    model_config = ConfigDict(extra="ignore")

    store: str | None = None
    article: str | None = None


class CalculationQuery(ProductQuery):
    period_days: str | None = None
    date_from: str | None = None
    date_to: str | None = None


@dataclass(frozen=True, slots=True)
class ProductSelection:
    stores: tuple[StoreSlug, ...]
    article: str | None


type CatalogHttpResponse = YandexCatalogResponse | JSONResponse
type StockHttpResponse = YandexStockResponse | JSONResponse
type CalculationsHttpResponse = YandexCalculationsResponse | JSONResponse


def _error(status: HTTPStatus, message: str) -> JSONResponse:
    return JSONResponse(YandexEconomicsError(error=message).model_dump(), status_code=status)


def _selection(request: Request, query: ProductQuery) -> ProductSelection | JSONResponse:
    if query.store == "" or query.article == "":
        return _error(HTTPStatus.BAD_REQUEST, "Параметры магазина и артикула не могут быть пустыми")
    if query.article is not None and query.store is None:
        return _error(HTTPStatus.BAD_REQUEST, "Укажите магазин для артикула")
    allowed_stores = accessible_stores(request.state.user, read_api.MARKETPLACE)
    if query.store is None:
        return ProductSelection(tuple(StoreSlug(store) for store in allowed_stores), None)
    store = query.store.lower()
    if store not in allowed_stores:
        return _error(HTTPStatus.FORBIDDEN, "Нет доступа к магазину")
    return ProductSelection((StoreSlug(store),), query.article)


@router.get(YANDEX_ECONOMICS_API.catalog, response_model=YandexCatalogResponse)
async def catalog(request: Request, query: Annotated[ProductQuery, Query()]) -> CatalogHttpResponse:
    selection = _selection(request, query)
    if isinstance(selection, JSONResponse):
        return selection
    rows = await run_in_threadpool(read_api.read_catalog, selection.stores, selection.article)
    if selection.article is not None and not rows:
        return _error(HTTPStatus.NOT_FOUND, "Товар не найден")
    return YandexCatalogResponse(products=rows)


@router.get(YANDEX_ECONOMICS_API.stock, response_model=YandexStockResponse)
async def stock(request: Request, query: Annotated[ProductQuery, Query()]) -> StockHttpResponse:
    selection = _selection(request, query)
    if isinstance(selection, JSONResponse):
        return selection
    rows = await run_in_threadpool(read_api.read_stock, selection.stores, selection.article)
    if selection.article is not None and not rows:
        return _error(HTTPStatus.NOT_FOUND, "Товар не найден")
    return YandexStockResponse(stock=rows)


@router.get(YANDEX_ECONOMICS_API.calculations, response_model=YandexCalculationsResponse)
async def calculate(
    request: Request, query: Annotated[CalculationQuery, Query()]
) -> CalculationsHttpResponse:
    today = datetime.now(MOSCOW_TIMEZONE).date()
    last_complete_day = today - timedelta(days=1)
    period = parse_economics_period(
        last_complete_day, query.period_days, query.date_from, query.date_to, strict_dates=True
    )
    if period.error:
        return _error(HTTPStatus.BAD_REQUEST, period.error)
    selection = _selection(request, query)
    if isinstance(selection, JSONResponse):
        return selection
    rows = await run_in_threadpool(
        read_api.read_calculations, selection.stores, selection.article, period, today
    )
    if selection.article is not None and not rows:
        return _error(HTTPStatus.NOT_FOUND, "Товар не найден")
    return YandexCalculationsResponse(
        calculations=rows,
        period_days=period.days,
        period_from=period.start,
        period_to=period.end,
        period_mode=period.mode,
        last_complete_day=last_complete_day,
    )
