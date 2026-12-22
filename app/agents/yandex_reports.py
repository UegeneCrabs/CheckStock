"""Employee read models backed exclusively by the site's Yandex sources."""

from dataclasses import asdict
from typing import NamedTuple

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from app.agents import reports
from app.core.constants import AGENT_YANDEX_PRICE_HISTORY
from app.dto.agent_query import ReportQuery, ReportResponse
from app.dto.identity import SectionName as S
from app.dto.identity import User
from app.dto.yandex_economics import EconomicsOrigins, EconomicsResult, StoredValues
from app.dto.yandex_unit_economics import MissingParameters
from app.economics.yandex import calculations, target_prices
from app.economics.yandex import reports as ym
from app.repositories import unit_economics_yandex as metrics
from app.repositories import yandex_source_values, yandex_storefront
from app.yandex import economics, economics_history
from app.yandex.economics_models import CalculatorAdvertising, EconomicsTariff

MARKETPLACE = "YANDEX MARKET"
ECONOMIC = {
    "product-newness",
    "product-reputation",
    "product-tags",
    "current-economics",
    "profit-calculator",
    "costs",
    "prices",
    AGENT_YANDEX_PRICE_HISTORY,
    "stock-value",
    "profit",
    "target-prices",
    "economics-history",
    "advertising",
}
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


def load(name: str, query: ReportQuery, user: User) -> YandexReportData:
    context = {"basis": "website_yandex", "marketplace": MARKETPLACE}
    allowed = [
        row
        for row in ym.catalog((query.store,), user)
        if not query.manager or str(row.get("manager") or "").casefold() == query.manager.casefold()
    ]
    allowed = reports.filtered(allowed, query)
    if query.article and not allowed:
        raise HTTPException(404, "Товар не найден или недоступен")
    articles = {p["article"] for p in allowed}
    names = {p["article"]: p.get("name") for p in allowed}
    if name == "advertising":
        raw, days = metrics.get_history(query.store, "advertising", str(query.date_from), str(query.date_to))
        missing = sorted(set(metrics.days_between(str(query.date_from), str(query.date_to))) - days)
        context.update(missing_days=missing, complete=not missing, impressions_basis="advertising_only")
        grouped = {}
        for source in raw:
            if source["article"] not in articles:
                continue
            key = source[query.group_by]
            grouped.setdefault(key, []).append(source)
        rows = []
        for key, items in grouped.items():
            row = {query.group_by: key}
            for field in ("spend", "impressions", "clicks"):
                values = [r.get(field) for r in items]
                row[field] = sum(values) if all(v is not None for v in values) else None
            row["ctr_percent"] = (
                row["clicks"] / row["impressions"] * 100
                if row["impressions"] and row["clicks"] is not None
                else None
            )
            row["cpc_rub"] = (
                row["spend"] / row["clicks"] if row["clicks"] and row["spend"] is not None else None
            )
            rows.append(row)
    elif name == "profit":
        rows = ym.load_rows((query.store,), user, query.date_from, query.date_to)
        rows = [
            AgentProfit.model_validate(
                {
                    **row.model_dump(include=set(AgentProfit.model_fields)),
                    "report_margin": row.margin,
                    "report_roi": row.roi,
                    "margin": row.margin if row.margin_complete else None,
                    "roi": row.roi if row.margin_complete else None,
                }
            )
            for row in rows.rows
            if row.article in articles
        ]
        context["basis"] = "period_orders_not_confirmed_sales"
    elif name == "target-prices":
        data = target_prices.load((query.store,), user, article=query.article or "")
        rows = [
            AgentTarget.model_validate(row, from_attributes=True)
            for row in data.rows
            if row.article in articles
        ]
        context.update(period_from=data.period_from, period_to=data.period_to)
    elif name == "profit-calculator":
        data = economics.detail(query.store, query.article, mode="calculator", include_history=False)
        rows = [
            {
                "article": query.article,
                "name": names[query.article],
                "inputs": data.calculator_values,
                "results": data.calculator_result,
                "origins": data.calculator_origins,
                "pricing": data.calculator_pricing,
                "tariff": data.calculator_tariff,
                "advertising": data.calculator_advertising,
            }
        ]
        context.update(mode="saved_calculator", basis="one_unit")
    elif name == "economics-history":
        data = economics_history.product_history(query.store, query.article, "FBY")
        rows = [{**asdict(r), "article": query.article, "day": r.date} for r in data.chart]
        context.update(basis="website_product_chart", max_days=21, current_day_incomplete=True)
    elif name in {"costs", "stock-value"}:
        refs = yandex_source_values.get_values(query.store)
        if name == "costs":
            rows = [
                {
                    "article": a,
                    "name": names[a],
                    **{
                        k: refs.get(a, {}).get(k)
                        for k in (
                            "manager",
                            "purchase_price",
                            "fulfillment_cost",
                            "abc_code",
                            "goal_week",
                            "goal_day",
                            "fact_sales",
                            "plan_sales",
                            "synced_at",
                        )
                    },
                }
                for a in articles
            ]
        else:
            rows = [
                dict(r) for r in reports.filtered(reports.stocks(query), query) if r["article"] in articles
            ]
            for row in rows:
                cost = refs.get(row["article"], {}).get("purchase_price")
                row.update(
                    purchase_price=cost,
                    stock_value_rub=(
                        row["quantity"] * cost
                        if cost is not None and row.get("quantity") is not None
                        else None
                    ),
                )
    elif name == AGENT_YANDEX_PRICE_HISTORY:
        from app.agents.yandex_price_history import history

        rows = [asdict(row) for row in history(query.store, query.date_from, query.date_to, names)]
        context.update(basis="saved_daily_economics_snapshots", coverage="unknown")
    elif name == "prices":
        saved = {
            entry.article: entry.price for entry in yandex_storefront.get_calculation_prices(query.store)
        }
        rows = [
            {
                "article": a,
                "name": names[a],
                **asdict(yandex_storefront.resolved_prices(saved.get(a))),
            }
            for a in articles
        ]
        context["basis"] = "current_storefront_prices"
    else:
        products = calculations.load_products((query.store,), article=query.article or "")
        rows = []
        for product in products:
            if product.article not in articles:
                continue
            row = {"article": product.article, "name": product.name}
            if name == "current-economics":
                current = product.current_economics
                price = product.price
                seller, buyer = price.current, price.with_spp
                # Same price pair and formula as dashboard.calculateSppPercent; Pay is separate.
                spp = (
                    (seller - buyer) / seller * 100
                    if seller is not None and seller > 0 and buyer is not None
                    else None
                )
                row.update(
                    margin_per_unit_rub=current.margin,
                    roi_percent=current.roi,
                    spp_percent=spp,
                    as_of_date=current.period_to,
                    calculation_available=current.margin is not None,
                    has_source_errors=bool(product.data_errors),
                )
            elif name == "product-tags":
                row.update({k: getattr(product.tag_data, k, None) for k in reports.TAG_LABELS})
            elif name == "product-reputation":
                row.update({k: getattr(product, k) for k in ("rating", "reviews_count")})
            else:
                row.update(is_new=product.is_new, sales_days=None, age_known=False)
                if query.is_new is not None and row["is_new"] is not query.is_new:
                    continue
            rows.append(row)
        if name == "product-tags":
            rows = reports.filter_tags(rows, query)
    if name == "profit-calculator":
        rows = [AgentCalculator.model_validate(row) for row in rows]
    elif name not in ("profit", "target-prices"):
        rows = [ProductReportRow.model_validate(row) for row in rows]
    return YandexReportData(rows, ReportContext.model_validate(context))


async def execute(name: str, query: ReportQuery, user: User, *, paginate: bool = True) -> ReportResponse:
    from app.agents.catalog import documentation

    data = await run_in_threadpool(load, name, query, user)
    fields = documentation(name)["marketplace_guides"][MARKETPLACE]["fields"]
    keys = {field["name"].split(".")[0] for field in fields if not field["name"].startswith("context.")}
    rows = [row.model_dump(exclude_unset=True, include=keys) for row in data.rows]
    page_query = query if paginate else query.model_copy(update={"offset": 0, "limit": max(1, len(rows))})
    if page_query.sort_by is None:
        page_query = page_query.model_copy(
            update={
                "sort_by": "day"
                if name in {"economics-history", AGENT_YANDEX_PRICE_HISTORY}
                or (name == "advertising" and query.group_by == "day")
                else "article"
            }
        )
    scalar_fields = {k for row in rows for k, value in row.items() if not isinstance(value, (dict, list))}
    payload = reports.page(rows, page_query, sort_fields=scalar_fields)
    warnings = [
        "Источник — сохранённые данные и расчёты Яндекс Маркета на сайте. Запрос не запускает синхронизацию.",
        "null означает отсутствие данных. Проверяйте полноту расчёта и даты источников; заказы не равны выкупам.",
    ]
    if name == AGENT_YANDEX_PRICE_HISTORY:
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
