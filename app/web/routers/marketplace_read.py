from dataclasses import dataclass
from datetime import date, datetime, timedelta
from http import HTTPStatus
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
from pydantic import ConfigDict

from app.access import resources
from app.access.economics_preview import can_preview
from app.container import (
    marketplace_ozon_repository,
    marketplace_wb_repository,
    marketplace_yandex_repository,
)
from app.core.constants import MARKETPLACE_READ_API, TIME, Marketplace
from app.core.stores import StoreSlug
from app.dto.common import DtoModel
from app.dto.identity import User
from app.dto.marketplace_read import (
    MarketplaceReadError,
    OzonMarketplaceProductsResponse,
    OzonMarketplaceTurnoverResponse,
    WbMarketplaceProductsResponse,
    WbMarketplaceTurnoverResponse,
    YandexMarketplaceProductsResponse,
    YandexMarketplaceTurnoverResponse,
)
from app.economics.period import EconomicsPeriod, parse_economics_period
from app.web.dependencies import AsyncResourcesDependency, CurrentUserDependency

router = APIRouter(
    tags=["API v2"],
    responses={
        status: {"model": MarketplaceReadError}
        for status in (
            HTTPStatus.BAD_REQUEST,
            HTTPStatus.UNAUTHORIZED,
            HTTPStatus.FORBIDDEN,
            HTTPStatus.NOT_FOUND,
        )
    },
)


class StoreQuery(DtoModel):
    model_config = ConfigDict(extra="ignore")

    store: str | None = None


class TurnoverQuery(StoreQuery):
    period_days: str | None = None
    date_from: str | None = None
    date_to: str | None = None


class YandexTurnoverQuery(TurnoverQuery):
    scope: Literal["unit_economics"] | None = None


@dataclass(frozen=True, slots=True)
class TurnoverWindow:
    period: EconomicsPeriod
    today: date
    last_complete_day: date


type MarketplaceReadResponse[Response: DtoModel] = Response | JSONResponse


def _error(status: HTTPStatus, message: str) -> JSONResponse:
    return JSONResponse(MarketplaceReadError(error=message).model_dump(), status_code=status)


def _stores(user: User, market: Marketplace, query: StoreQuery) -> tuple[StoreSlug, ...] | JSONResponse:
    if market == Marketplace.OZON and not can_preview(user):
        return _error(HTTPStatus.NOT_FOUND, "Страница не найдена")
    if query.store == "":
        return _error(HTTPStatus.BAD_REQUEST, "Параметр магазина не может быть пустым")
    allowed = resources.accessible_stores(user, market)
    if query.store is None:
        return tuple(StoreSlug(store) for store in allowed)
    store = query.store.lower()
    if store not in allowed:
        return _error(HTTPStatus.FORBIDDEN, "Нет доступа к магазину")
    return (StoreSlug(store),)


def _window(query: TurnoverQuery) -> TurnoverWindow | JSONResponse:
    today = datetime.now(TIME.moscow_timezone).date()
    yesterday = today - timedelta(days=1)
    period = parse_economics_period(
        yesterday, query.period_days, query.date_from, query.date_to, strict_dates=True
    )
    if period.error:
        return _error(HTTPStatus.BAD_REQUEST, period.error)
    return TurnoverWindow(period, today, yesterday)


@router.get(MARKETPLACE_READ_API.yandex_products, response_model=YandexMarketplaceProductsResponse)
async def yandex_products(
    query: Annotated[StoreQuery, Query()], user: CurrentUserDependency, db: AsyncResourcesDependency
) -> MarketplaceReadResponse[YandexMarketplaceProductsResponse]:
    stores = _stores(user, Marketplace.YANDEX_MARKET, query)
    if isinstance(stores, JSONResponse):
        return stores
    return YandexMarketplaceProductsResponse(
        products=await marketplace_yandex_repository(db.database).products(stores),
    )


@router.get(MARKETPLACE_READ_API.ozon_products, response_model=OzonMarketplaceProductsResponse)
async def ozon_products(
    query: Annotated[StoreQuery, Query()], user: CurrentUserDependency, db: AsyncResourcesDependency
) -> MarketplaceReadResponse[OzonMarketplaceProductsResponse]:
    stores = _stores(user, Marketplace.OZON, query)
    if isinstance(stores, JSONResponse):
        return stores
    return OzonMarketplaceProductsResponse(
        products=await marketplace_ozon_repository(db.database).products(stores),
    )


@router.get(MARKETPLACE_READ_API.wb_products, response_model=WbMarketplaceProductsResponse)
async def wb_products(
    query: Annotated[StoreQuery, Query()], user: CurrentUserDependency, db: AsyncResourcesDependency
) -> MarketplaceReadResponse[WbMarketplaceProductsResponse]:
    stores = _stores(user, Marketplace.WB, query)
    if isinstance(stores, JSONResponse):
        return stores
    return WbMarketplaceProductsResponse(
        products=await marketplace_wb_repository(db.database).products(stores),
    )


@router.get(MARKETPLACE_READ_API.yandex_turnover, response_model=YandexMarketplaceTurnoverResponse)
async def yandex_turnover(
    query: Annotated[YandexTurnoverQuery, Query()],
    user: CurrentUserDependency,
    db: AsyncResourcesDependency,
) -> MarketplaceReadResponse[YandexMarketplaceTurnoverResponse]:
    stores = _stores(user, Marketplace.YANDEX_MARKET, query)
    if isinstance(stores, JSONResponse):
        return stores
    window = _window(query)
    if isinstance(window, JSONResponse):
        return window
    period = window.period
    return YandexMarketplaceTurnoverResponse(
        period_days=period.days,
        period_from=period.start,
        period_to=period.end,
        period_mode=period.mode,
        last_complete_day=window.last_complete_day,
        turnovers=await marketplace_yandex_repository(db.database).turnovers(
            stores, period, window.today, unit_economics=query.scope == "unit_economics"
        ),
    )


@router.get(MARKETPLACE_READ_API.ozon_turnover, response_model=OzonMarketplaceTurnoverResponse)
async def ozon_turnover(
    query: Annotated[TurnoverQuery, Query()], user: CurrentUserDependency, db: AsyncResourcesDependency
) -> MarketplaceReadResponse[OzonMarketplaceTurnoverResponse]:
    stores = _stores(user, Marketplace.OZON, query)
    if isinstance(stores, JSONResponse):
        return stores
    window = _window(query)
    if isinstance(window, JSONResponse):
        return window
    period = window.period
    return OzonMarketplaceTurnoverResponse(
        period_days=period.days,
        period_from=period.start,
        period_to=period.end,
        period_mode=period.mode,
        last_complete_day=window.last_complete_day,
        turnovers=await marketplace_ozon_repository(db.database).turnovers(stores, period, window.today),
    )


@router.get(MARKETPLACE_READ_API.wb_turnover, response_model=WbMarketplaceTurnoverResponse)
async def wb_turnover(
    query: Annotated[TurnoverQuery, Query()], user: CurrentUserDependency, db: AsyncResourcesDependency
) -> MarketplaceReadResponse[WbMarketplaceTurnoverResponse]:
    stores = _stores(user, Marketplace.WB, query)
    if isinstance(stores, JSONResponse):
        return stores
    window = _window(query)
    if isinstance(window, JSONResponse):
        return window
    period = window.period
    return WbMarketplaceTurnoverResponse(
        period_days=period.days,
        period_from=period.start,
        period_to=period.end,
        period_mode=period.mode,
        last_complete_day=window.last_complete_day,
        turnovers=await marketplace_wb_repository(db.database).turnovers(stores, period, window.today),
    )
