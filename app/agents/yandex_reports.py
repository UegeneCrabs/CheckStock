"""Employee read models backed exclusively by the site's Yandex sources."""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Literal, NamedTuple, assert_never

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from app.agents import reports, yandex_price_history
from app.core.constants import AGENT_YANDEX_PRICE_HISTORY
from app.core.stores import StoreSlug
from app.dto.agent_query import ReportQuery, ReportResponse, TagColumn
from app.dto.identity import SectionName as S
from app.dto.identity import User
from app.dto.yandex_economics import EconomicsOrigins, EconomicsResult, StoredValues
from app.dto.yandex_unit_economics import MissingParameters, YandexLoadedProduct, YandexProductTag
from app.economics.yandex import calculations, target_prices
from app.economics.yandex import reports as ym
from app.repositories import unit_economics_yandex as metrics
from app.repositories import yandex_source_values, yandex_storefront
from app.yandex import economics, economics_history
from app.yandex.economics_advertising import CalculatorAdvertising
from app.yandex.economics_models import EconomicsTariff

MARKETPLACE = "YANDEX MARKET"


class YandexEconomicReport(StrEnum):
    PRODUCT_NEWNESS = "product-newness"
    PRODUCT_REPUTATION = "product-reputation"
    PRODUCT_TAGS = "product-tags"
    CURRENT_ECONOMICS = "current-economics"
    PROFIT_CALCULATOR = "profit-calculator"
    COSTS = "costs"
    PRICES = "prices"
    PRICE_HISTORY = AGENT_YANDEX_PRICE_HISTORY
    STOCK_VALUE = "stock-value"
    PROFIT = "profit"
    TARGET_PRICES = "target-prices"
    ECONOMICS_HISTORY = "economics-history"
    ADVERTISING = "advertising"


ECONOMIC = {name.value for name in YandexEconomicReport}
SHARED = {"stock-history", "orders", "inbound-supplies", "supply-arrivals", "stock-cost-report"}
SUPPORTED = ECONOMIC | SHARED
SECTION_MAP = {
    S.ANALYZER: S.YANDEX_ANALYZER,
    S.UNIT_ECONOMICS_WB: S.UNIT_ECONOMICS_YANDEX,
    S.REPORT_UNIT_PROFIT: S.REPORT_UNIT_PROFIT_YANDEX,
    S.REPORT_TARGET_PRICE: S.REPORT_TARGET_PRICE_YANDEX,
}


def section_for(section, marketplace):
    return SECTION_MAP.get(section, section) if marketplace == MARKETPLACE else section


def economic_filter(rows, user, store, manager=None):
    allowed = {
        row["article"]
        for row in ym.catalog((store,), user)
        if not manager or str(row.get("manager") or "").casefold() == manager.casefold()
    }
    return [row for row in rows if row.get("article") in allowed]


def source_status(store):
    return reports.read(
        "SELECT source, COUNT(*) AS records, MIN(day) AS first_observed, MAX(day) AS last_observed, "
        "MAX(updated_at) AS updated_at FROM unit_economics_yandex_daily_metrics "
        "WHERE store_slug=? GROUP BY source",
        (store,),
    )


class ReportContext(BaseModel):
    basis: str
    marketplace: str
    missing_days: list[str] | None = None
    complete: bool | None = None
    impressions_basis: str | None = None
    period_from: str | None = None
    period_to: str | None = None
    mode: str | None = None
    max_days: int | None = None
    current_day_incomplete: bool | None = None
    coverage: str | None = None


class WarehouseBalance(BaseModel):
    warehouse: str | None
    quantity: int | float | None
    updated_at: str | None


class ProductReportRow(BaseModel):
    article: str | None = None
    day: str | None = None
    name: str | None = None
    manager: str | None = None
    abc_code: str | None = None
    synced_at: str | None = None
    as_of_date: str | None = None
    date: str | None = None
    label: str | None = None
    status: str | None = None
    checked_at: str | None = None
    price_checked_at: str | None = None
    code: str | None = None
    ends: str | None = None
    scheme: str | None = None
    warehouse: str | None = None
    source: str | None = None
    updated_at: str | None = None
    captured_at: str | None = None
    seller_price_origin: str | None = None
    buyer_price_origin: str | None = None
    pay_price_origin: str | None = None
    spend: int | float | None = None
    impressions: int | float | None = None
    clicks: int | float | None = None
    ctr_percent: int | float | None = None
    cpc_rub: int | float | None = None
    purchase_price: int | float | None = None
    fulfillment_cost: int | float | None = None
    goal_week: int | float | None = None
    goal_day: int | float | None = None
    fact_sales: int | float | None = None
    plan_sales: int | float | None = None
    margin_per_unit_rub: int | float | None = None
    roi_percent: int | float | None = None
    spp_percent: int | float | None = None
    margin_rub: int | float | None = None
    turnover_rub: int | float | None = None
    advertising_rub: int | float | None = None
    stock_units: int | float | None = None
    drr_percent: int | float | None = None
    orders_count: int | float | None = None
    buyout_percent: int | float | None = None
    fbs_units: int | float | None = None
    fbo_units: int | float | None = None
    fulfillment_units: int | float | None = None
    seller_price: int | float | None = None
    buyer_price: int | float | None = None
    pay_price: int | float | None = None
    sales_days: int | float | None = None
    rating: int | float | None = None
    reviews_count: int | float | None = None
    fact: int | float | None = None
    plan: int | float | None = None
    quantity: int | float | None = None
    stock_value_rub: int | float | None = None
    has_source_errors: bool | None = None
    calculation_available: bool | None = None
    margin_complete: bool | None = None
    is_new: bool | None = None
    age_known: bool | None = None
    messages: list[str] | None = None
    warehouse_breakdown: list[WarehouseBalance] | None = None


class AgentProfit(BaseModel):
    article: str
    store_slug: str
    store_name: str
    subject: str
    funnel_period_from: str
    funnel_period_to: str
    status: str
    name: str | None
    manager: str | None
    orders_count: int | float | None
    orders_amount: int | float | None
    cancel_amount: int | float | None
    net_orders_amount: int | float | None
    advertising_spend: int | float | None
    margin: int | float | None
    roi: int | float | None
    report_margin: int | float | None
    cancel_count: int | float | None
    net_orders_count: int | float | None
    buyout_percent: int | float | None
    impressions: int | float | None
    clicks: int | float | None
    ctr: int | float | None
    cpc: int | float | None
    drr: int | float | None
    report_roi: int | float | None
    expected_buyout_amount: int | float | None
    buyout_orders_count: int | float | None
    margin_orders_count: int | float | None
    purchase_value: int | float | None
    roi_purchase_value: int | float | None
    advertising_per_unit: int | float | None
    margin_complete: bool
    purchase_complete: bool
    margin_missing_days: list[str]
    orders_missing_days: list[str]
    ads_missing_days: list[str]
    messages: list[str]
    missing_parameters: MissingParameters


class AgentTarget(BaseModel):
    article: str
    store_slug: str
    manager: str | None
    code: str | None
    target_price: float | None
    current_price: float | None
    target_retail_price: float | None
    target_spp_price: float | None
    target_actual_roi: float | None
    target_roi: float | None
    target_drr: float | None
    current_roi: float | None
    current_drr: float | None
    target_overridden: bool
    target_warnings: list[str]
    current_drr_warnings: list[str]


class AgentCalculator(BaseModel):
    article: str
    name: str | None
    inputs: StoredValues
    results: EconomicsResult
    origins: EconomicsOrigins
    pricing: yandex_storefront.ResolvedArticlePrices
    tariff: EconomicsTariff
    advertising: CalculatorAdvertising


class YandexReportData(NamedTuple):
    rows: list[ProductReportRow | AgentProfit | AgentTarget | AgentCalculator]
    context: ReportContext


class CatalogEntry(BaseModel):
    article: str
    name: str | None = None
    manager: str | None = None
    barcode: str | None = None
    vendor_code: str | None = None
    product_name: str | None = None
    warehouse: str | None = None
    scheme: str | None = None


class SourceCosts(BaseModel):
    manager: str | None = None
    purchase_price: int | float | None = None
    fulfillment_cost: int | float | None = None
    abc_code: str | None = None
    goal_week: int | float | None = None
    goal_day: int | float | None = None
    fact_sales: int | float | None = None
    plan_sales: int | float | None = None
    synced_at: str | None = None


class AdvertisingEntry(BaseModel):
    article: str
    day: str
    spend: int | float | None = None
    impressions: int | float | None = None
    clicks: int | float | None = None


class SearchFields(NamedTuple):
    name: str | None = None
    barcode: str | None = None
    vendor_code: str | None = None
    product_name: str | None = None


def _matches_filters(
    query: ReportQuery,
    article: str | None,
    search_fields: SearchFields,
    warehouse: str | None,
    scheme: str | None,
) -> bool:
    term = query.search.casefold() if query.search else None
    return (
        (query.article is None or article == query.article)
        and (query.warehouse is None or warehouse == query.warehouse)
        and (query.scheme is None or scheme == query.scheme)
        and (term is None or any(term in (field or "").casefold() for field in (article, *search_fields)))
    )


@dataclass(frozen=True, slots=True)
class TagFilter:
    column: TagColumn
    value: float | str
    operator: Literal["eq", "gte", "lte"]

    def matches(self, tags: YandexProductTag) -> bool:
        actual = _tag_value(tags, self.column)
        if actual is None:
            return False
        if isinstance(self.value, str):
            return str(actual).casefold() == self.value
        if not isinstance(actual, (float, int)):
            return False
        if self.operator == "eq":
            return actual == self.value
        return actual >= self.value if self.operator == "gte" else actual <= self.value


def _tag_filter(query: ReportQuery) -> TagFilter | None:
    column, value, operator = query.tag_column, query.tag_value, query.tag_operator
    if column is None and value is None and operator == "eq":
        return None
    if column is None or value is None:
        raise ValueError("Укажите tag_column и tag_value вместе")
    if column in {"goal_week", "goal_day", "fact", "plan"}:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Числовой фильтр должен быть конечным числом")
        return TagFilter(column, number, operator)
    if operator != "eq":
        raise ValueError("Для текстовых колонок поддерживается только eq")
    return TagFilter(column, value.casefold(), operator)


def _sum_known(values: list[int | float | None]) -> int | float | None:
    known = [value for value in values if value is not None]
    return sum(known) if len(known) == len(values) else None


def _advertising_row(
    key: str, items: list[AdvertisingEntry], group_by: Literal["article", "day"]
) -> ProductReportRow:
    spend = _sum_known([item.spend for item in items])
    impressions = _sum_known([item.impressions for item in items])
    clicks = _sum_known([item.clicks for item in items])
    row = ProductReportRow(
        spend=spend,
        impressions=impressions,
        clicks=clicks,
        ctr_percent=clicks / impressions * 100 if impressions and clicks is not None else None,
        cpc_rub=spend / clicks if clicks and spend is not None else None,
    )
    if group_by == "day":
        row.day = key
    else:
        row.article = key
    return row


def _profit_row(row: ym.ProfitRow) -> AgentProfit:
    return AgentProfit(
        article=row.article,
        store_slug=row.store_slug,
        store_name=row.store_name,
        subject=row.subject,
        funnel_period_from=row.funnel_period_from,
        funnel_period_to=row.funnel_period_to,
        status=row.status,
        name=row.name,
        manager=row.manager,
        orders_count=row.orders_count,
        orders_amount=row.orders_amount,
        cancel_amount=row.cancel_amount,
        net_orders_amount=row.net_orders_amount,
        advertising_spend=row.advertising_spend,
        margin=row.margin if row.margin_complete else None,
        roi=row.roi if row.margin_complete else None,
        report_margin=row.margin,
        cancel_count=row.cancel_count,
        net_orders_count=row.net_orders_count,
        buyout_percent=row.buyout_percent,
        impressions=row.impressions,
        clicks=row.clicks,
        ctr=row.ctr,
        cpc=row.cpc,
        drr=row.drr,
        report_roi=row.roi,
        expected_buyout_amount=row.expected_buyout_amount,
        buyout_orders_count=row.buyout_orders_count,
        margin_orders_count=row.margin_orders_count,
        purchase_value=row.purchase_value,
        roi_purchase_value=row.roi_purchase_value,
        advertising_per_unit=row.advertising_per_unit,
        margin_complete=row.margin_complete,
        purchase_complete=row.purchase_complete,
        margin_missing_days=row.margin_missing_days,
        orders_missing_days=row.orders_missing_days,
        ads_missing_days=row.ads_missing_days,
        messages=row.messages,
        missing_parameters=row.missing_parameters,
    )


def _current_economics(product: YandexLoadedProduct) -> ProductReportRow:
    current = product.current_economics
    seller, buyer = product.price.current, product.price.with_spp
    # Same price pair and formula as dashboard.calculateSppPercent; Pay is separate.
    spp = (seller - buyer) / seller * 100 if seller is not None and seller > 0 and buyer is not None else None
    return ProductReportRow(
        article=product.article,
        name=product.name,
        margin_per_unit_rub=current.margin,
        roi_percent=current.roi,
        spp_percent=spp,
        as_of_date=current.period_to,
        calculation_available=current.margin is not None,
        has_source_errors=bool(product.data_errors),
    )


def _tag_row(product: YandexLoadedProduct) -> ProductReportRow:
    tags = product.tag_data
    return ProductReportRow(
        article=product.article,
        name=product.name,
        goal_week=tags.goal_week,
        goal_day=tags.goal_day,
        status=tags.status,
        ends=tags.ends,
        code=tags.code,
        fact=tags.fact,
        plan=tags.plan,
    )


def _tag_value(tags: YandexProductTag, column: TagColumn) -> float | str | None:
    match column:
        case "goal_week":
            return tags.goal_week
        case "goal_day":
            return tags.goal_day
        case "status":
            return tags.status
        case "ends":
            return tags.ends
        case "code":
            return tags.code
        case "fact":
            return tags.fact
        case "plan":
            return tags.plan


def _allowed_catalog(store: StoreSlug, query: ReportQuery, user: User) -> list[CatalogEntry]:
    raw_catalog: Iterable[object] = ym.catalog((store,), user)  # type: ignore[no-untyped-call]
    catalog = [CatalogEntry.model_validate(raw) for raw in raw_catalog]
    manager = query.manager
    allowed = [
        item
        for item in catalog
        if (manager is None or (item.manager or "").casefold() == manager.casefold())
        and _matches_filters(
            query,
            item.article,
            SearchFields(item.name, item.barcode, item.vendor_code, item.product_name),
            item.warehouse,
            item.scheme,
        )
    ]
    if query.article is not None and not allowed:
        raise HTTPException(404, "Товар не найден или недоступен")
    return allowed


class ReportPeriod(NamedTuple):
    start: date
    end: date


def _required_period(query: ReportQuery) -> ReportPeriod:
    start, end = query.date_from, query.date_to
    if start is None or end is None:
        detail = "Укажите обе даты" if start is not None or end is not None else "Укажите date_from и date_to"
        raise HTTPException(422, detail)
    return ReportPeriod(start, end)


def _required_product(query: ReportQuery, allowed: list[CatalogEntry]) -> CatalogEntry:
    if query.article is None:
        raise HTTPException(422, "Укажите article")
    return allowed[-1]


def _load_advertising(
    store: StoreSlug,
    period: ReportPeriod,
    allowed: list[CatalogEntry],
    group_by: Literal["article", "day"],
    context: ReportContext,
) -> list[ProductReportRow]:
    start_day, end_day = period.start.isoformat(), period.end.isoformat()
    raw_rows, days = metrics.get_history(store, "advertising", start_day, end_day)
    context.missing_days = sorted(set(metrics.days_between(start_day, end_day)) - days)
    context.complete = not context.missing_days
    context.impressions_basis = "advertising_only"
    articles = {item.article for item in allowed}
    grouped: dict[str, list[AdvertisingEntry]] = {}
    for raw in raw_rows:
        entry = AdvertisingEntry.model_validate(raw)
        if entry.article in articles:
            key = entry.day if group_by == "day" else entry.article
            grouped.setdefault(key, []).append(entry)
    return [_advertising_row(key, items, group_by) for key, items in grouped.items()]


def _load_profit(
    store: StoreSlug, period: ReportPeriod, allowed: list[CatalogEntry], user: User
) -> list[AgentProfit]:
    articles = {item.article for item in allowed}
    report = ym.load_rows((store,), user, period.start, period.end)
    return [_profit_row(row) for row in report.rows if row.article in articles]


def _load_target_prices(
    store: StoreSlug, query: ReportQuery, allowed: list[CatalogEntry], user: User, context: ReportContext
) -> list[AgentTarget]:
    articles = {item.article for item in allowed}
    targets = target_prices.load((store,), user, article=query.article or "")
    context.period_from = targets.period_from
    context.period_to = targets.period_to
    return [
        AgentTarget.model_validate(row, from_attributes=True)
        for row in targets.rows
        if row.article in articles
    ]


def _load_calculator(store: StoreSlug, product: CatalogEntry) -> AgentCalculator:
    calculator = economics.detail(store, product.article, mode="calculator", include_history=False)
    return AgentCalculator(
        article=product.article,
        name=product.name,
        inputs=calculator.calculator_values,
        results=calculator.calculator_result,
        origins=calculator.calculator_origins,
        pricing=calculator.calculator_pricing,
        tariff=calculator.calculator_tariff,
        advertising=calculator.calculator_advertising,
    )


def _load_economics_history(store: StoreSlug, product: CatalogEntry) -> list[ProductReportRow]:
    chart = economics_history.product_history(store, product.article, "FBY")
    rows = []
    for point in chart.chart:
        row = ProductReportRow.model_validate(point, from_attributes=True)
        row.article = product.article
        row.day = point.date
        rows.append(row)
    return rows


def _load_prices(store: StoreSlug, allowed: list[CatalogEntry]) -> list[ProductReportRow]:
    products = {item.article: item for item in allowed}
    saved = {entry.article: entry.price for entry in yandex_storefront.get_calculation_prices(store)}
    rows = []
    for product in products.values():
        prices = yandex_storefront.resolved_prices(saved.get(product.article))
        row = ProductReportRow.model_validate(prices, from_attributes=True)
        row.article = product.article
        row.name = product.name
        rows.append(row)
    return rows


def _cost_row(product: CatalogEntry, cost: SourceCosts) -> ProductReportRow:
    return ProductReportRow(
        article=product.article,
        name=product.name,
        manager=cost.manager,
        purchase_price=cost.purchase_price,
        fulfillment_cost=cost.fulfillment_cost,
        abc_code=cost.abc_code,
        goal_week=cost.goal_week,
        goal_day=cost.goal_day,
        fact_sales=cost.fact_sales,
        plan_sales=cost.plan_sales,
        synced_at=cost.synced_at,
    )


def _load_stock_costs(
    name: Literal[YandexEconomicReport.COSTS, YandexEconomicReport.STOCK_VALUE],
    store: StoreSlug,
    query: ReportQuery,
    allowed: list[CatalogEntry],
) -> list[ProductReportRow]:
    products = {item.article: item for item in allowed}
    costs = {
        article: SourceCosts.model_validate(raw)
        for article, raw in yandex_source_values.get_values(store).items()
        if article in products
    }
    if name is YandexEconomicReport.COSTS:
        unknown = SourceCosts()
        return [_cost_row(product, costs.get(product.article, unknown)) for product in products.values()]

    rows = []
    for raw in reports.stocks(query):
        stock = ProductReportRow.model_validate(raw)
        if stock.article is None or stock.article not in products:
            continue
        if not _matches_filters(
            query, stock.article, SearchFields(name=stock.name), stock.warehouse, stock.scheme
        ):
            continue
        source = costs.get(stock.article)
        price = source.purchase_price if source is not None else None
        stock.purchase_price = price
        stock.stock_value_rub = (
            stock.quantity * price if price is not None and stock.quantity is not None else None
        )
        rows.append(stock)
    return rows


type ProductReport = Literal[
    YandexEconomicReport.CURRENT_ECONOMICS,
    YandexEconomicReport.PRODUCT_TAGS,
    YandexEconomicReport.PRODUCT_REPUTATION,
    YandexEconomicReport.PRODUCT_NEWNESS,
]


def _load_product_rows(
    name: ProductReport, store: StoreSlug, query: ReportQuery, allowed: list[CatalogEntry]
) -> list[ProductReportRow]:
    articles = {item.article for item in allowed}
    products = calculations.load_products((store,), article=query.article or "")
    condition = _tag_filter(query) if name is YandexEconomicReport.PRODUCT_TAGS else None
    rows = []
    for product in products:
        if product.article not in articles:
            continue
        match name:
            case YandexEconomicReport.CURRENT_ECONOMICS:
                rows.append(_current_economics(product))
            case YandexEconomicReport.PRODUCT_TAGS:
                if condition is None or condition.matches(product.tag_data):
                    rows.append(_tag_row(product))
            case YandexEconomicReport.PRODUCT_REPUTATION:
                rows.append(
                    ProductReportRow(
                        article=product.article,
                        name=product.name,
                        rating=product.rating,
                        reviews_count=product.reviews_count,
                    )
                )
            case YandexEconomicReport.PRODUCT_NEWNESS:
                if query.is_new is None or product.is_new is query.is_new:
                    rows.append(
                        ProductReportRow(
                            article=product.article,
                            name=product.name,
                            is_new=product.is_new,
                            sales_days=None,
                            age_known=False,
                        )
                    )
    return rows


def load(name: YandexEconomicReport, query: ReportQuery, user: User) -> YandexReportData:
    if query.store is None:
        raise HTTPException(422, "Укажите store или точный article")
    store = StoreSlug(query.store)
    allowed = _allowed_catalog(store, query, user)
    context = ReportContext(basis="website_yandex", marketplace=MARKETPLACE)
    rows: list[ProductReportRow | AgentProfit | AgentTarget | AgentCalculator] = []

    match name:
        case YandexEconomicReport.ADVERTISING:
            rows.extend(_load_advertising(store, _required_period(query), allowed, query.group_by, context))
        case YandexEconomicReport.PROFIT:
            rows.extend(_load_profit(store, _required_period(query), allowed, user))
            context.basis = "period_orders_not_confirmed_sales"
        case YandexEconomicReport.PRICE_HISTORY:
            period = _required_period(query)
            names = {item.article: item.name for item in allowed}
            rows.extend(
                ProductReportRow.model_validate(row, from_attributes=True)
                for row in yandex_price_history.history(store, period.start, period.end, names)
            )
            context.basis = "saved_daily_economics_snapshots"
            context.coverage = "unknown"
        case YandexEconomicReport.TARGET_PRICES:
            rows.extend(_load_target_prices(store, query, allowed, user, context))
        case YandexEconomicReport.PROFIT_CALCULATOR:
            rows.append(_load_calculator(store, _required_product(query, allowed)))
            context.mode = "saved_calculator"
            context.basis = "one_unit"
        case YandexEconomicReport.ECONOMICS_HISTORY:
            rows.extend(_load_economics_history(store, _required_product(query, allowed)))
            context.basis = "website_product_chart"
            context.max_days = 21
            context.current_day_incomplete = True
        case YandexEconomicReport.COSTS | YandexEconomicReport.STOCK_VALUE:
            rows.extend(_load_stock_costs(name, store, query, allowed))
        case YandexEconomicReport.PRICES:
            rows.extend(_load_prices(store, allowed))
            context.basis = "current_storefront_prices"
        case (
            YandexEconomicReport.CURRENT_ECONOMICS
            | YandexEconomicReport.PRODUCT_TAGS
            | YandexEconomicReport.PRODUCT_REPUTATION
            | YandexEconomicReport.PRODUCT_NEWNESS
        ):
            rows.extend(_load_product_rows(name, store, query, allowed))
        case _:
            assert_never(name)
    return YandexReportData(rows, context)


async def execute(name: str, query: ReportQuery, user: User, *, paginate: bool = True) -> ReportResponse:
    return await run_in_threadpool(
        _build_response, YandexEconomicReport(name), query, user, paginate=paginate
    )


def _build_response(
    report: YandexEconomicReport, query: ReportQuery, user: User, *, paginate: bool
) -> ReportResponse:
    from app.agents.catalog import documentation

    data = load(report, query, user)
    fields = documentation(report.value)["marketplace_guides"][MARKETPLACE]["fields"]
    keys = {field["name"].split(".")[0] for field in fields if not field["name"].startswith("context.")}
    rows = [row.model_dump(exclude_unset=True, include=keys) for row in data.rows]
    page_query = query if paginate else query.model_copy(update={"offset": 0, "limit": max(1, len(rows))})
    if page_query.sort_by is None:
        page_query = page_query.model_copy(
            update={
                "sort_by": "day"
                if report in {YandexEconomicReport.ECONOMICS_HISTORY, YandexEconomicReport.PRICE_HISTORY}
                or (report is YandexEconomicReport.ADVERTISING and query.group_by == "day")
                else "article"
            }
        )
    scalar_fields = {k for row in rows for k, value in row.items() if not isinstance(value, (dict, list))}
    payload = reports.page(rows, page_query, sort_fields=scalar_fields)
    warnings = [
        "Источник — сохранённые данные и расчёты Яндекс Маркета на сайте. Запрос не запускает синхронизацию.",
        "null означает отсутствие данных. Проверяйте полноту расчёта и даты источников; заказы не равны выкупам.",
    ]
    if report is YandexEconomicReport.PRICE_HISTORY:
        warnings.append(
            "Время сохранения снимка не подтверждает время наблюдения каждой цены: значения могут быть более ранними или расчётными. Снимки не являются средними или гарантированными ценами на конец дня. Пустая дата означает отсутствие снимка. Сегодняшний день неполный."
        )
    return ReportResponse.model_validate(
        reports.envelope(
            query,
            {**payload, "context": data.context.model_dump(exclude_unset=True)},
            warnings,
        )
    )
