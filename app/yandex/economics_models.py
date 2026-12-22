import json
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field, fields
from operator import attrgetter
from typing import Annotated, NewType

from pydantic import BaseModel, BeforeValidator, Field, PlainSerializer

from app.dto.yandex_economics import (
    AdvertisingDay,
    EconomicsOrigins,
    EconomicsRecord,
    EconomicsResult,
    SalesOrderDay,
    StoredValues,
)
from app.dto.yandex_unit_economics import MissingParameters, YandexCurrentIssues
from app.repositories.yandex_storefront import ArticlePrice, ResolvedArticlePrices
from app.yandex.economics_advertising import CalculatorAdvertising, WeeklyAdvertisingHistory

YandexArticle = NewType("YandexArticle", str)


class TariffParameter(EconomicsRecord):
    name: str
    value: str | float | int | bool | None


class TariffService(EconomicsRecord):
    type: str
    amount: int | float | str
    currency: str | None = None
    parameters: list[TariffParameter] | None = None


class TariffSignature(EconomicsRecord):
    seller_price: float | None = None
    category_id: int | None = None
    length: float | None = None
    width: float | None = None
    height: float | None = None
    weight: float | None = None
    campaign_id: int | None = None
    scheme: str | None = None
    quote_source: str | None = None


class TariffParameters(EconomicsRecord):
    campaignId: int | None = None


class CategoryNode(EconomicsRecord):
    id: int
    name: str


class EconomicsCategory(EconomicsRecord):
    category_id: int | None = None
    category_name: str | None = None
    path: list[CategoryNode] | None = None
    leaf: bool | None = None


class CommissionOffer(EconomicsRecord):
    categoryId: int | None = None
    price: float
    quantity: int | None = None
    length: float
    width: float
    height: float
    weight: float


class CommissionParameters(EconomicsRecord):
    priceDependence: str | None = None
    priceFrom: str | float | None = None
    priceTo: str | float | None = None


class CommissionQuote(EconomicsRecord):
    offer: CommissionOffer
    parameters: CommissionParameters
    campaign_id: int
    proportional: bool
    commission_percent: float
    amount: float | None = None


class CategoryCommission(EconomicsRecord):
    valid: bool
    category_id: int | None = None
    checked_at: str | None = None
    status: str | None = None
    quotes: list[CommissionQuote] | None = None


class SourceValues(EconomicsRecord):
    length: float | None = None
    width: float | None = None
    height: float | None = None
    weight: float | None = None
    path: list[CategoryNode] | None = None
    quotes: list[CommissionQuote] | None = None
    category_id: int | None = None
    category_name: str | None = None
    purchase_price: float | None = None
    fulfillment_cost: float | None = None
    values: StoredValues | None = None
    basis: str | None = None
    version: int | None = None
    signature: TariffSignature | None = None
    services: list[TariffService] | None = None
    components: StoredValues | None = None


class EconomicsSource(EconomicsRecord):
    article: str
    source: str
    values: SourceValues
    updated_at: str


class MigrationSource(BaseModel):
    article: str
    source: str
    values: Annotated[str, BeforeValidator(json.dumps), PlainSerializer(json.loads)]
    updated_at: str


@dataclass(frozen=True, slots=True)
class TariffMatch:
    record: EconomicsSource | None = None
    valid: bool = False
    approximate: bool = False


class SettingsRecord(EconomicsRecord):
    article: str
    scheme: str
    values: StoredValues
    revision: int = 0
    updated_at: str | None = None


class ImportedValues(EconomicsRecord):
    article: str
    purchase_price: float | None = None
    fulfillment_cost: float | None = None


class PriceRecord(EconomicsRecord):
    article: str
    seller_price: float | None = None
    buyer_price: float | None = None
    pay_price: float | None = None

    def observation(self) -> ArticlePrice:
        return ArticlePrice(**{item.name: getattr(self, item.name, None) for item in fields(ArticlePrice)})


class BuyoutSettings(EconomicsRecord):
    buyout_period_days: int | None = None
    default_buyout_percent: float | None = None


class ArticleBuyout(EconomicsRecord):
    article: str
    buyout_percent: float | None = None


class BuyoutSnapshot(EconomicsRecord):
    period_from: str | None = None
    period_to: str | None = None
    data: list[ArticleBuyout] | None = None


class LedgerDay(EconomicsRecord):
    article: str
    values: StoredValues
    overrides: StoredValues


def article_rows[
    T: EconomicsSource
    | SettingsRecord
    | PriceRecord
    | ImportedValues
    | LedgerDay
    | ArticleBuyout
    | MigrationSource
](rows: list[T], article: str) -> list[T]:
    key = attrgetter("article")
    return rows[bisect_left(rows, article, key=key) : bisect_right(rows, article, key=key)]


@dataclass(slots=True)
class EconomicsContext:
    sources: list[EconomicsSource]
    settings: list[SettingsRecord]
    migrations: list[MigrationSource] = field(default_factory=list)
    source_1c: list[ImportedValues] = field(default_factory=list)
    prices: list[PriceRecord] = field(default_factory=list)
    buyout: BuyoutSnapshot = field(default_factory=BuyoutSnapshot)
    buyout_settings: BuyoutSettings = field(default_factory=BuyoutSettings)
    day_records: list[LedgerDay] = field(default_factory=list)
    day_records_day: str | None = None
    advertising_week: WeeklyAdvertisingHistory | None = None

    def __post_init__(self) -> None:
        for rows in (
            self.sources,
            self.settings,
            self.source_1c,
            self.prices,
            self.migrations,
            self.buyout.data or [],
            self.day_records,
        ):
            rows.sort(key=attrgetter("article"))

    def observed_price(self, article: str) -> ArticlePrice | None:
        rows = article_rows(self.prices, article)
        return rows[0].observation() if rows else None


class EconomicsHistoryDay(EconomicsRecord):
    day: str
    scheme: str | None = None
    inputs: StoredValues | None = None
    overrides: StoredValues | None = None
    result: EconomicsResult = Field(default_factory=EconomicsResult)
    orders_count: int | None = None
    net_orders_count: int | None = None
    advertising_spend: float | None = None
    expected_buyouts: float | None = None
    profit: float | None = None
    purchase_value: float | None = None
    missing: list[str] = []
    messages: list[str] = []
    complete: bool | None = None
    status: str | None = None
    calculation_version: int | None = None


class PeriodCoverage(EconomicsRecord):
    days: int
    expected_days: int
    complete: bool
    missing_parameters: MissingParameters
    unavailable_dates: list[str]


class PeriodResult(EconomicsRecord):
    margin: float | None
    roi: float | None
    purchase_value: float | None
    roi_purchase_value: float | None
    coverage: PeriodCoverage
    complete: bool
    messages: list[str]
    unallocated_advertising: float | None


class TariffFailure(BaseModel):
    key: str
    error: str


TariffFailures = Annotated[
    list[TariffFailure],
    BeforeValidator(
        lambda data: (
            [TariffFailure(key=k, error=v) for k, v in data.items()] if isinstance(data, dict) else data
        )
    ),
    PlainSerializer(lambda failures: {item.key: item.error for item in failures}),
]


@dataclass(frozen=True, slots=True)
class CurrentDayMetrics:
    spend: float | None
    orders: int | None
    cancel_count: int | None
    issues: list[str]


@dataclass(frozen=True, slots=True)
class CurrentMetricHistory:
    ads: list[AdvertisingDay]
    ads_days: set[str]
    orders: list[SalesOrderDay]
    order_days: set[str]


@dataclass(frozen=True, slots=True)
class CapturedEconomics:
    captured: int


class EconomicsTariff(BaseModel):
    valid: bool
    approximate: bool
    services: list[TariffService]
    source_scheme: str | None = None
    stale: bool | None = None
    updated_at: str | None = None


class TariffQuote(BaseModel):
    components: StoredValues
    services: list[TariffService]
    signature: TariffSignature
    campaign_id: int | None
    parameters: TariffParameters
    api_payment_transfer_percent: float | None
    approximate: bool


class StoreTariffRefresh(BaseModel):
    updated: int
    missing: TariffFailures
    selected: int
    skipped_inactive: int


class EconomicsSettings(BaseModel):
    ok: bool = True
    article: str
    scheme: str
    revision: int
    overrides: StoredValues
    values: StoredValues
    origins: EconomicsOrigins
    articles: list[str]


class EconomicsState(BaseModel):
    values: StoredValues
    origins: EconomicsOrigins
    revision: int
    overrides: StoredValues
    cabinet_revision: int
    pricing: ResolvedArticlePrices
    category: EconomicsCategory
    category_commission: CategoryCommission
    tariff: EconomicsTariff
    result: EconomicsResult = Field(default_factory=EconomicsResult)


class EconomicsDetail(EconomicsState):
    scheme: str
    shared_schemes: bool
    advertising_spend: float | None
    orders_count: int | None
    net_orders_count: int | None
    advertising_day: str
    mode: str
    calculator_values: StoredValues
    calculator_origins: EconomicsOrigins
    calculator_result: EconomicsResult
    calculator_pricing: ResolvedArticlePrices
    calculator_tariff: EconomicsTariff
    calculator_advertising: CalculatorAdvertising
    day_result: EconomicsResult | None = None
    current_issues: YandexCurrentIssues | None = None
    period: PeriodResult | None = None
    history: list[EconomicsHistoryDay] | None = None
    break_even_scenario: StoredValues | None = None
    category_scenario: StoredValues | None = None
