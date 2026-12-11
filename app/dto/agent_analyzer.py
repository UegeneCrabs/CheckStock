from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.dto.yandex_analytics import CartSource, MetricQuality, Weights


class AnalyzerValues(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    article: str
    name: str
    stock_units: float | None = Field(validation_alias="stock")
    stock_partial: bool = Field(validation_alias="stockPartial")
    stock_days: float | None = Field(validation_alias="stockDays")
    average_daily_orders: float | None = Field(validation_alias="stockDailyOrders")
    demand_period_complete: bool = Field(validation_alias="stockOrdersComplete")
    turnover_today_rub: float | None = Field(validation_alias="fact")
    turnover_forecast_rub: float | None = Field(validation_alias="forecast")
    forecast_coefficient: float | None = Field(validation_alias="coeff")
    period_ctr_percent: float | None = Field(validation_alias="totalCtr")


class WebsiteAnalyzerRow(AnalyzerValues):
    carts: tuple[int | None, ...]
    impressions: tuple[float | None, ...]
    clicks: tuple[float | None, ...]
    ctr: tuple[float | None, ...]
    weights: Weights
    cart_sources: tuple[CartSource, ...] = Field(default=(), validation_alias="cartSources")
    quality: dict[str, MetricQuality] = Field(default_factory=dict)
    reasons: dict[str, str] = Field(default_factory=dict)


class AnalyzerPeriods(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    traffic_days: tuple[date, ...] = Field(exclude=True)
    week: date
    ctr_period_from: date = Field(validation_alias="period_from")
    ctr_period_to: date = Field(validation_alias="period_to")
    demand_period_from: date = Field(validation_alias="stockPreviousFrom")
    demand_period_to: date = Field(validation_alias="stockPreviousTo")
    turnover_day: date
    coefficient_hour: int
    coefficient_valid_until: datetime | None
    metric_identity: Literal["wb_card", "full_article"]


class AnalyzerTraffic(BaseModel):
    day: date
    carts: int | None
    impressions: float | None
    clicks: float | None
    ctr_percent: float | None
    cart_source: CartSource | None = None
    ctr_quality: MetricQuality | None = None


class AnalyzerProduct(AnalyzerValues):
    model_config = ConfigDict(validate_by_name=True)

    metric_article: str
    traffic: tuple[AnalyzerTraffic, ...]
    period_impressions: float | None
    period_clicks: float | None
    period_ctr_quality: MetricQuality | None
    stock_days_quality: MetricQuality | None
    forecast_unavailable_reason: str | None


class WebsiteAnalyzerSnapshot(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rows: tuple[WebsiteAnalyzerRow, ...]
    traffic_days: tuple[date, ...]
    period_from: date
    period_to: date
    stockPreviousFrom: date
    stockPreviousTo: date
    turnover_day: date
    coefficient_hour: int
    coefficient_valid_until: datetime | None
