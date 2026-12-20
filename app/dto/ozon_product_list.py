from datetime import date
from decimal import Decimal

from pydantic import model_validator

from app.core.constants import InboundAvailability
from app.dto.common import DtoModel
from app.dto.ozon_economics import OzonDataIssue, OzonFulfillmentBalance, OzonPeriodEconomics, OzonTag
from app.dto.ozon_newness import OzonNewness


class OzonListCoverage(DtoModel):
    days: int
    expected_days: int
    complete: bool
    stale: bool


class OzonListPrice(DtoModel):
    current: float | None
    with_spp: float | None


class OzonListMarginDay(DtoModel):
    day: date
    missing: tuple[str, ...]
    issues: tuple[str, ...]


class OzonListCurrentEconomics(DtoModel):
    turnover: float | None
    turnover_coverage: OzonListCoverage | None
    margin: float | None
    roi: float | None
    orders: int | None
    net_orders_count: int | None
    day_profit: Decimal | None
    expected_buyouts: Decimal | None
    day_purchase_value: Decimal | None
    purchase_value: Decimal | None
    buyout_percent: float | None
    advertising_spend: float | None
    period_to: str | None
    complete: bool
    daily_complete: bool
    calculation: OzonListMarginDay | None


class OzonListMarginCoverage(OzonListCoverage):
    missing_dates: tuple[str, ...]


class OzonListDiagnosticDays(DtoModel):
    days: tuple[date, ...]
    missing: tuple[str, ...]
    issues: tuple[str, ...]


class OzonListPeriodEconomics(DtoModel):
    period_from: str
    period_to: str
    turnover: float | None
    margin: float | None
    roi: float | None
    complete: bool
    turnover_coverage: OzonListCoverage | None
    margin_coverage: OzonListMarginCoverage | None
    roi_coverage: OzonListMarginCoverage | None
    purchase_value: Decimal | None
    roi_purchase_value: Decimal | None
    diagnostic_days: tuple[OzonListDiagnosticDays, ...]

    @model_validator(mode="before")
    @classmethod
    def from_period(cls, value: object) -> object:
        if not isinstance(value, OzonPeriodEconomics):
            return value
        dates: dict[tuple[tuple[str, ...], tuple[str, ...]], list[date]] = {}
        for day in value.daily:
            if day.missing or day.issues:
                dates.setdefault((day.missing, day.issues), []).append(day.day)
        fields = {name: getattr(value, name) for name in cls.model_fields if name != "diagnostic_days"}
        fields["diagnostic_days"] = tuple(
            OzonListDiagnosticDays(days=tuple(days), missing=missing, issues=issues)
            for (missing, issues), days in dates.items()
        )
        return fields


class OzonListBuyout(DtoModel):
    default_applied: bool
    stale: bool
    period_from: date | None
    period_to: date | None


class OzonListDrr(DtoModel):
    turnover: Decimal | None
    spend: Decimal | None
    buyout_percent: float | None
    buyout: OzonListBuyout
    drr: float | None
    coverage: OzonListCoverage


class OzonListSpend(DtoModel):
    amount: Decimal | None
    complete: bool
    stale: bool


class OzonListAdvertising(DtoModel):
    drr: float | None
    spend: float | None
    ctr: float | None
    cpc: float | None
    click_spend: Decimal | None
    impressions: int | None
    clicks: int | None
    coverage: OzonListCoverage | None
    traffic_coverage: OzonListCoverage | None
    drr_coverage: OzonListCoverage | None
    drr_basis: OzonListDrr | None
    spend_summary: OzonListSpend | None


class OzonListStock(DtoModel):
    total: int | None
    fbs: int | None
    fbo: int | None
    fulfillment: int | None
    fulfillment_locations: tuple[OzonFulfillmentBalance, ...]
    inbound: int | None
    inbound_partial: bool
    inbound_state: InboundAvailability
    days: float | None
    state: str | None
    period_days: int
    orders_21d: int | None
    average_daily_orders: float | None
    coverage: OzonListCoverage | None


class OzonProductListItem(DtoModel):
    id: str
    marketplace: str
    store_slug: str
    store_name: str
    article: str
    name: str
    barcode: str | None
    image_url: str | None
    mp_sku: str | None
    mp_product_id: str | None
    rating: float | None
    reviews_count: int | None
    tag: str | None
    tag_data: OzonTag
    is_new: bool | None
    sales_days: int | None
    newness: OzonNewness
    price: OzonListPrice
    current_economics: OzonListCurrentEconomics
    economics_7d: OzonListPeriodEconomics
    advertising: OzonListAdvertising
    stock: OzonListStock
    data_issues: tuple[OzonDataIssue, ...]
    stock_paused: bool = False
    calculation_incomplete: bool = False


class OzonProductList(DtoModel):
    ok: bool
    products: tuple[OzonProductListItem, ...]
    period_days: int
    period_from: date
    period_to: date
    period_mode: str
    last_complete_day: date
