from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer

from app.dto.common import DtoModel

Amount = Annotated[float, Field(ge=0, le=1_000_000_000, allow_inf_nan=False)]
Percent = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
Scheme = Literal["FBY", "FBS"]


class SalesOrderDay(BaseModel):
    model_config = ConfigDict(frozen=True)

    article: str
    day: str
    orders_count: int | None = None
    orders_amount: float | None = None
    cancel_count: int | None = None
    cancel_amount: float | None = None
    sold_count: int | None = None

    @property
    def net_count(self) -> int:
        return max((self.orders_count or 0) - (self.cancel_count or 0), 0)

    @property
    def net_amount(self) -> float:
        return max((self.orders_amount or 0.0) - (self.cancel_amount or 0.0), 0.0)


class AdvertisingFormatDay(BaseModel):
    model_config = ConfigDict(frozen=True)

    spend: float | None = None
    impressions: int | None = None
    clicks: int | None = None
    ordered: int | None = None
    attributed_amount: float | None = None
    attributed_delivered: int | None = None
    delivered: int | None = None
    delivered_amount: float | None = None
    title: str | None = None
    campaigns: list[str] | None = None


class AdvertisingDay(BaseModel):
    model_config = ConfigDict(frozen=True)

    article: str
    # Aggregated advertising snapshots have no day.
    day: str | None = None
    spend: float | None = None
    impressions: int | None = None
    clicks: int | None = None
    sales_boost: AdvertisingFormatDay | None = None
    impressions_boost: AdvertisingFormatDay | None = None
    shelves: AdvertisingFormatDay | None = None


class EconomicsValues(DtoModel):
    seller_price: Amount | None = None
    buyer_price: Amount | None = None
    pay_price: Amount | None = None
    purchase_price: Amount | None = None
    fulfillment_cost: Amount | None = None
    category_id: int | None = Field(default=None, gt=0)
    category_name: str | None = Field(default=None, max_length=500)
    length: Amount | None = None
    width: Amount | None = None
    height: Amount | None = None
    weight: Amount | None = None
    commission_percent: Percent | None = None
    payment_acceptance: Amount | None = None
    acquiring_percent: Percent | None = None
    delivery_cost: Amount | None = None
    delivery_customer: Amount | None = None
    middle_mile: Amount | None = None
    delivery_other: Amount | None = None
    logistics_total: Amount | None = None
    logistics_returns: Amount | None = None
    repeat_delivery: Amount | None = None
    # Explicit calculator scenarios may override the automatic logistics values.
    volume_l: Amount | None = None
    return_middle_mile: Amount | None = None
    return_cost: Amount | None = None
    transit_cost: Amount | None = None
    company_commission_percent: Percent | None = None
    vat_percent: Percent | None = None
    usn_percent: Percent | None = None
    loss_percent: Percent | None = None
    disposal_cost: Amount | None = None
    buyout_percent: Percent | None = None
    # DRR may exceed 100% when advertising costs exceed the bought-out turnover.
    plan_drr: Amount | None = None
    advertising_spend: Amount | None = None
    advertising_per_buyout: Amount | None = None
    advertising_mode: Literal["actual", "plan", "weekly"] | None = None
    campaign_id: int | None = Field(default=None, gt=0)
    frequency: Literal["DAILY", "WEEKLY", "BIWEEKLY", "MONTHLY"] | None = None
    payment_delay_weeks: Literal[0, 1, 2, 4] | None = None


class TargetRate(BaseModel):
    code: str
    percent: float


class StoredValues(EconomicsValues):
    model_config = ConfigDict(extra="allow", frozen=False, str_strip_whitespace=False)

    orders_count: int | None = None
    fulfillment_cost: float | None = None
    target_roi_by_code: (
        Annotated[
            list[TargetRate],
            BeforeValidator(
                lambda data: (
                    [TargetRate(code=key, percent=value) for key, value in data.items()]
                    if isinstance(data, dict)
                    else data
                )
            ),
            PlainSerializer(lambda rates: {rate.code: rate.percent for rate in rates}),
        ]
        | None
    ) = None
    target_roi_percent: float | None = None
    target_drr_percent: float | None = None
    advertising_basis: str | None = None
    net_orders_count: int | None = None
    cancel_count: int | None = None


class SettingsChange(DtoModel):
    scheme: Scheme = "FBY"
    revision: int = Field(ge=0)
    values: EconomicsValues


class CalculationRequest(DtoModel):
    scheme: Scheme = "FBY"
    mode: Literal["current", "calculator"] = "calculator"
    values: EconomicsValues = Field(default_factory=EconomicsValues)
    refresh_tariffs: bool = False
    break_even: bool = False


class SyncRequest(DtoModel):
    scheme: Scheme = "FBY"
    article: str | None = Field(default=None, max_length=500)


class EconomicsRecord(BaseModel):
    model_config = ConfigDict(extra="allow")


class EconomicsOrigins(EconomicsRecord):
    seller_price: str | None = None
    buyer_price: str | None = None
    pay_price: str | None = None
    purchase_price: str | None = None
    fulfillment_cost: str | None = None
    category_id: str | None = None
    category_name: str | None = None
    length: str | None = None
    width: str | None = None
    height: str | None = None
    weight: str | None = None
    commission_percent: str | None = None
    payment_acceptance: str | None = None
    acquiring_percent: str | None = None
    delivery_cost: str | None = None
    delivery_customer: str | None = None
    middle_mile: str | None = None
    delivery_other: str | None = None
    logistics_total: str | None = None
    logistics_returns: str | None = None
    repeat_delivery: str | None = None
    volume_l: str | None = None
    return_middle_mile: str | None = None
    return_cost: str | None = None
    transit_cost: str | None = None
    company_commission_percent: str | None = None
    vat_percent: str | None = None
    usn_percent: str | None = None
    loss_percent: str | None = None
    disposal_cost: str | None = None
    buyout_percent: str | None = None
    plan_drr: str | None = None
    advertising_spend: str | None = None
    advertising_per_buyout: str | None = None
    advertising_mode: str | None = None
    campaign_id: str | None = None
    frequency: str | None = None
    payment_delay_weeks: str | None = None
    orders_count: str | None = None
    net_orders_count: str | None = None
    cancel_count: str | None = None
    advertising_basis: str | None = None


class LogisticsCosts(EconomicsRecord):
    delivery: float | None = None
    returns: float | None = None
    transit: float | None = None
    total: float | None = None
    delivery_customer: float | None = None
    middle_mile: float | None = None
    delivery_other: float | None = None
    return_middle_mile: float | None = None
    return_cost: float | None = None
    transit_cost: float | None = None
    logistics_total: float | None = None
    logistics_returns: float | None = None
    repeat_delivery: float | None = None
    volume_l: float | None = None


class UnitCosts(EconomicsRecord):
    purchase: float | None = None
    fulfillment: float | None = None
    commission: float | None = None
    payment_acceptance: float | None = None
    acquiring: float | None = None
    logistics: float | None = None
    delivery: float | None = None
    transit: float | None = None
    returns: float | None = None
    repeat_delivery: float | None = None
    advertising: float | None = None
    company_commission: float | None = None
    vat: float | None = None
    usn: float | None = None
    loss: float | None = None
    disposal: float | None = None


class EconomicsResult(EconomicsRecord):
    margin: float | None = None
    roi: float | None = None
    margin_percent: float | None = None
    commission_rub: float | None = None
    logistics: LogisticsCosts | None = None
    costs: UnitCosts | None = None
    total_cost: float | None = None
    calculation_version: int | None = None
    basis: str | None = None
    complete: bool | None = None
    status: str | None = None
    messages: list[str] = []
    missing: list[str] = []
    daily_missing: list[str] = []
    daily_messages: list[str] = []
    daily_complete: bool | None = None
    daily_status: str | None = None
    day_profit: float | None = None
    expected_buyouts: float | None = None
    purchase_value: float | None = None
