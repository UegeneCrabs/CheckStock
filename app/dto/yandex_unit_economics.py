from datetime import date
from typing import Annotated, Literal

from pydantic import BeforeValidator, ConfigDict, PlainSerializer, WithJsonSchema

from app.dto.common import DtoModel
from app.dto.yandex_economics import Scheme


class YandexProductKey(DtoModel):
    store_slug: str
    article: str


class YandexPrices(DtoModel):
    seller_price: float | None = None
    buyer_price: float | None = None
    pay_price: float | None = None
    spp_percent: float | None = None
    pay_discount_percent: float | None = None
    status: str | None = None
    checked_at: str | None = None
    seller_checked_at: str | None = None
    price_checked_at: str | None = None
    pay_checked_at: str | None = None
    spp_checked_at: str | None = None
    pay_discount_checked_at: str | None = None
    message: str | None = None


class YandexResolvedPrices(YandexPrices):
    buyer_estimated: bool = False
    pay_estimated: bool = False
    is_stale: bool = False
    last_known_buyer_price: float | None = None
    seller_fresh: bool = False


class YandexDisplayPrice(DtoModel):
    current: float | None = None
    with_spp: float | None = None
    with_wallet: float | None = None


class YandexProductTag(DtoModel):
    goal_week: float | None = None
    goal_day: float | None = None
    status: str | None = None
    ends: str | None = None
    code: str | None = None
    fact: float | None = None
    plan: float | None = None


class YandexRelatedProduct(DtoModel):
    article: str
    name: str


class YandexCatalogProduct(YandexProductKey):
    store_name: str
    name: str
    barcode: str | None = None
    image_url: str | None = None
    mp_sku: str | None = None
    mp_product_id: str | None = None
    glued_products: list[YandexRelatedProduct] = []
    rating: float | None = None
    reviews_count: int | None = None
    is_new: bool | None = None
    tag_data: YandexProductTag
    price_check: YandexPrices
    purchase_price: float | None = None
    fulfillment_cost: float | None = None


class YandexPhysicalStock(DtoModel):
    total: int
    fbs: int
    fbo: int
    fulfillment: int
    sellable: int | None
    inbound: int | None
    inbound_partial: bool
    inbound_message: str


class YandexStockProduct(YandexProductKey, YandexPhysicalStock):
    name: str
    barcode: str | None = None


class _YandexLegacyFields(DtoModel):
    # The legacy response also carries fields used only by its JSON consumers.
    model_config = ConfigDict(extra="allow", str_strip_whitespace=False)


class _YandexLoadedPrice(_YandexLegacyFields):
    current: int | float | None
    with_spp: int | float | None


class _YandexLoadedMargin(_YandexLegacyFields):
    margin: int | float | None


class _YandexLoadedCurrentEconomics(_YandexLoadedMargin):
    roi: int | float | None
    period_to: str | None


class _YandexLoadedStock(YandexPhysicalStock, _YandexLegacyFields):
    days: int | float | None
    average_daily_orders: int | float | None


class _YandexLoadedAdvertising(_YandexLegacyFields):
    drr: int | float | None
    per_delivery: int | float | None = None
    impressions: int | None = None
    clicks: int | None = None
    ctr: int | float | None
    cpc: int | float | None
    sales_spend: int | float | None
    sales_revenue: int | float | None
    sales_drr: int | float | None
    impression_spend: int | float | None
    impressions_order_basis: int | float | None
    impressions_drr: int | float | None


class _YandexLoadedTags(YandexProductTag, _YandexLegacyFields):
    pass


class YandexLoadedProduct(YandexProductKey, _YandexLegacyFields):
    name: str
    rating: int | float | None
    reviews_count: int | None
    is_new: bool | None
    price: _YandexLoadedPrice
    current_economics: _YandexLoadedCurrentEconomics
    economics_7d: _YandexLoadedMargin
    advertising: _YandexLoadedAdvertising
    stock: _YandexLoadedStock
    tag_data: _YandexLoadedTags
    data_errors: list[str]


class YandexCoverage(DtoModel):
    days: int
    expected_days: int
    complete: bool
    dates: list[date]
    missing_dates: list[date]
    period_from: date | None
    period_to: date | None


class YandexMarginCoverage(YandexCoverage):
    missing_parameters: dict[date, list[str]]
    unavailable_dates: list[date]
    messages: list[str]


class YandexCurrentIssues(DtoModel):
    margin: list[str] = []
    roi: list[str] = []


class YandexCurrentEconomics(DtoModel):
    margin: float | None
    roi: float | None
    orders: int | None
    buyout_percent: float | None
    advertising_spend: float | None
    period_to: date
    day_profit: float | None
    expected_buyouts: float | None
    day_purchase_value: float | None
    purchase_value: float | None
    complete: bool
    daily_complete: bool
    daily_messages: list[str]
    status: str
    messages: list[str]
    missing: list[str]
    issues: YandexCurrentIssues


class YandexPeriodTotals(DtoModel):
    turnover: float | None
    orders: int | None
    turnover_coverage: YandexCoverage | None
    margin: float | None
    profit: float | None
    roi: float | None
    roi_profit: float | None
    purchase_value: float | None
    roi_purchase_value: float | None
    unallocated_advertising: float


class MissingParametersDay(DtoModel):
    day: date
    codes: list[str]


MissingParameters = Annotated[
    list[MissingParametersDay],
    BeforeValidator(
        lambda data: (
            [MissingParametersDay(day=day, codes=codes) for day, codes in data.items()]
            if isinstance(data, dict)
            else data
        )
    ),
    PlainSerializer(lambda rows: {row.day.isoformat(): row.codes for row in rows}),
    WithJsonSchema(
        {
            "type": "object",
            "propertyNames": {"format": "date"},
            "additionalProperties": {"type": "array", "items": {"type": "string"}},
        }
    ),
]


class YandexCompactCoverage(DtoModel):
    complete: bool
    days: int
    expected_days: int
    missing_parameters: MissingParameters
    unavailable_dates: list[date]


class YandexPeriodEconomics(YandexPeriodTotals):
    coverage: YandexCompactCoverage


class YandexAddressedPeriodEconomics(YandexPeriodTotals):
    margin_coverage: YandexMarginCoverage
    roi_coverage: YandexMarginCoverage
    complete: bool
    messages: list[str]


class YandexAdvertising(DtoModel):
    drr: float | None
    spend: float | None
    ctr: float | None
    cpc: float | None
    impressions: int | None = None
    clicks: int | None = None
    orders_amount: float | None
    sales_spend: float | None
    sales_revenue: float | None
    sales_drr: float | None
    impression_spend: float | None
    impressions_drr: float | None
    impressions_order_basis: float | None
    delivered: int | None
    boosted_deliveries: int | None
    per_delivery: float | None
    buyout_percent: float
    raw_buyout_percent: float | None
    buyout_default_applied: bool
    buyout_period_from: date | None
    buyout_period_to: date | None
    coverage: YandexCoverage
    drr_coverage: YandexCoverage


class YandexStockDemand(DtoModel):
    days: float | None
    orders_21d: int | None
    average_daily_orders: float | None
    coverage: YandexCoverage
    period_days: int
    period_from: date
    period_to: date


class YandexCalculatorResult(DtoModel):
    margin: float | None
    roi: float | None
    margin_percent: float | None
    commission_rub: float | None
    logistics: dict[str, float | None]
    costs: dict[str, float | None]
    total_cost: float
    calculation_version: int
    basis: str
    complete: bool
    status: str
    messages: list[str]
    missing: list[str]


class YandexHistoryDay(DtoModel):
    day: date
    orders_count: int | None
    net_orders_count: int | None
    expected_buyouts: float | None
    advertising_spend: float | None
    profit: float | None
    purchase_value: float | None
    complete: bool
    status: str
    messages: list[str]
    missing: list[str]
    calculation_version: int


class YandexCalculationValues(DtoModel):
    seller_price: float | None = None
    buyer_price: float | None = None
    pay_price: float | None = None
    purchase_price: float | None = None
    fulfillment_cost: float | None = None
    category_id: int | None = None
    category_name: str | None = None
    length: float | None = None
    width: float | None = None
    height: float | None = None
    weight: float | None = None
    commission_percent: float | None = None
    payment_acceptance: float | None = None
    acquiring_percent: float | None = None
    delivery_cost: float | None = None
    delivery_customer: float | None = None
    middle_mile: float | None = None
    delivery_other: float | None = None
    logistics_total: float | None = None
    logistics_returns: float | None = None
    repeat_delivery: float | None = None
    volume_l: float | None = None
    return_middle_mile: float | None = None
    return_cost: float | None = None
    transit_cost: float | None = None
    company_commission_percent: float | None = None
    vat_percent: float | None = None
    usn_percent: float | None = None
    loss_percent: float | None = None
    disposal_cost: float | None = None
    buyout_percent: float | None = None
    plan_drr: float | None = None
    advertising_spend: float | None = None
    advertising_per_buyout: float | None = None
    advertising_mode: str | None = None
    advertising_basis: str | None = None
    campaign_id: int | None = None
    frequency: str | None = None
    payment_delay_weeks: int | None = None


class YandexCalculationDetail(DtoModel):
    scheme: Scheme
    values: YandexCalculationValues
    result: YandexCalculatorResult
    calculator_values: YandexCalculationValues
    calculator_result: YandexCalculatorResult
    history: list[YandexHistoryDay]


class YandexCalculationBase(YandexProductKey):
    price: YandexDisplayPrice
    price_check: YandexResolvedPrices
    current_economics: YandexCurrentEconomics
    advertising: YandexAdvertising
    stock: YandexStockDemand
    data_errors: list[str]


class YandexCalculationProduct(YandexCalculationBase):
    economics_7d: YandexPeriodEconomics


class YandexAddressedCalculation(YandexCalculationBase):
    economics_7d: YandexAddressedPeriodEconomics
    ym_economics: YandexCalculationDetail


class YandexCatalogResponse(DtoModel):
    ok: Literal[True] = True
    products: list[YandexCatalogProduct]


class YandexStockResponse(DtoModel):
    ok: Literal[True] = True
    stock: list[YandexStockProduct]


class YandexCalculationsResponse(DtoModel):
    ok: Literal[True] = True
    calculations: list[YandexAddressedCalculation | YandexCalculationProduct]
    period_days: int
    period_from: date
    period_to: date
    period_mode: Literal["preset", "custom"]
    last_complete_day: date


class YandexEconomicsError(DtoModel):
    ok: Literal[False] = False
    error: str
