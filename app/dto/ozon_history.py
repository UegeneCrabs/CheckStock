from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal, Self

from pydantic import Field, model_validator

from app.core.constants import OZON_HISTORY, OzonHistoryField, OzonHistoryPeriod
from app.dto.common import DtoModel
from app.dto.ozon_advertising import AdvertisingSourceStatus
from app.dto.ozon_analytics import AnalyticsNumber, OzonAnalyticsFunnelValue
from app.dto.ozon_cabinet import OzonBuyoutSnapshot, OzonEffectiveBuyout
from app.dto.ozon_economics import OzonTurnoverData
from app.dto.ozon_margin import OzonMarginSnapshot
from app.dto.ozon_prices import PriceValue

ChartMetric = Literal[
    "orders_count",
    "sales_units",
    "card_views",
    "total_views",
    "carts",
    "search_position",
    "cart_conversion",
    "advertising_rub",
    "ad_ctr",
    "margin_percent",
    "planned_margin",
    "supplier_price",
    "order_price",
    "coinvest_percent",
    "price_with_spp_rub",
    "margin_rub",
    "stock_units",
    "drr_percent",
    "previous_orders",
]


class OzonChartSettings(DtoModel):
    order: tuple[ChartMetric, ...] = ()
    visible: tuple[ChartMetric, ...] = ()
    days: OzonHistoryPeriod = OZON_HISTORY.visible_days
    enabled: bool = True

    @model_validator(mode="after")
    def valid_selection(self) -> Self:
        if (
            len(set(self.order)) != len(self.order)
            or len(set(self.visible)) != len(self.visible)
            or not set(self.visible).issubset(self.order)
            or "planned_margin" in self.visible
        ):
            raise ValueError("Некорректный набор показателей графика")
        return self


class OzonHistoryQuery(DtoModel):
    store: str = Field(min_length=1)
    article: str = Field(min_length=1)
    days: OzonHistoryPeriod = OZON_HISTORY.visible_days


class OzonStockDay(DtoModel):
    day: date
    fbo: int | None = None
    fbs: int | None = None
    fulfillment: int | None = None


class OzonPriceDay(DtoModel):
    day: date
    value: PriceValue
    base: PriceValue | None = None
    seller: PriceValue | None = None
    wallet: PriceValue | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonHistoryFunnel:
    items: tuple[OzonAnalyticsFunnelValue, ...] = ()
    complete: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonHistoryEvidence:
    turnover: OzonTurnoverData
    advertising: tuple[AdvertisingSourceStatus, ...]
    stocks: tuple[OzonStockDay, ...]
    prices: tuple[OzonPriceDay, ...]
    buyouts: tuple[OzonBuyoutSnapshot, ...] = ()
    margins: tuple[OzonMarginSnapshot, ...] = ()
    sales: dict[date, int] = field(default_factory=dict)
    funnel: dict[date, OzonHistoryFunnel] = field(default_factory=dict)


class OzonHistoryFunnelSku(DtoModel):
    sku: str = Field(min_length=1)
    search_position: AnalyticsNumber | None
    cart_conversion: AnalyticsNumber | None


class OzonHistoryDay(DtoModel):
    buyout: OzonEffectiveBuyout = OzonEffectiveBuyout()
    buyout_formula_version: int | None = None
    date: date
    orders_count: int | None
    turnover_rub: Decimal | None
    advertising_rub: Decimal | None
    drr_percent: float | None
    buyout_percent: float | None
    stock_units: int | None
    fbo_units: int | None
    fbs_units: int | None
    fulfillment_units: int | None
    price_with_spp_rub: Decimal | None
    margin_rub: Decimal | None = None
    margin_percent: Decimal | None = None
    logistics_estimated: bool = False
    storage_estimated: bool = False
    sales_units: int | None = None
    carts: int | None = None
    card_views: int | None = None
    total_views: int | None = None
    search_position: float | None = None
    cart_conversion: float | None = None
    funnel_skus: tuple[OzonHistoryFunnelSku, ...] = ()
    ad_ctr: float | None = None
    supplier_price: Decimal | None = None
    order_price: Decimal | None = None
    coinvest_percent: Decimal | None = None
    partial_fields: tuple[OzonHistoryField, ...] = ()
    stale_fields: tuple[OzonHistoryField, ...] = ()


class OzonHistory(DtoModel):
    today: date
    period_from: date
    period_to: date
    days: tuple[OzonHistoryDay, ...]
