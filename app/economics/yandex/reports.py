"""YM report rows from local daily records; reads never backfill history."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app import db
from app.access.authentication import is_active_user
from app.core.domain import MOSCOW_TIMEZONE
from app.core.stores import STORES, StoreSlug
from app.dto.identity import User
from app.dto.yandex_economics import StoredValues
from app.dto.yandex_unit_economics import MissingParameters
from app.economics.report_sources import ReportSources
from app.economics.yandex.calculations import MARKETPLACE, load_products
from app.repositories import unit_economics_yandex as metrics
from app.repositories import yandex_assortment, yandex_source_values
from app.repositories import yandex_economics as repository
from app.repositories.stock_history import get_products_with_stock_history
from app.yandex import economics
from app.yandex import economics_shared as shared
from app.yandex.advertising_metrics import total_offer_basis
from app.yandex.economics_calculation import VERSION, aggregate, calculate
from app.yandex.economics_days import resolve_period
from app.yandex.economics_models import EconomicsHistoryDay, EconomicsState, YandexArticle
from app.yandex.order_basis import net_amount


def permitted(manager, user):
    return is_active_user(user)


def catalog(stores, user, *, sources=None):
    """The same active assortment and manager scope as YM economics."""
    sources = sources or ReportSources()
    rows = []
    for store in stores:
        active = sources.read(yandex_assortment.active_articles, store)
        source = sources.read(yandex_source_values.get_values, store)
        saved = sources.read(repository.current_sources, store)
        for product in sources.read(db.get_catalog_items, store, MARKETPLACE):
            article = str(product["article"])
            reference = source.get(article, {})
            if article not in active or not permitted(reference.get("manager"), user):
                continue
            category = saved.get((article, "category"), {}).get("values", {})
            fallback = saved.get((article, "catalog"), {}).get("values", {})
            rows.append(
                {
                    **product,
                    "store_slug": store,
                    "store_name": STORES[store]["name"],
                    "manager": reference.get("manager") or None,
                    "subject": category.get("category_name")
                    or fallback.get("category_name")
                    or "Без предмета",
                    "code": str(reference.get("abc_code") or "").strip().upper(),
                }
            )
    return rows


class CatalogItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    store_slug: str
    store_name: str
    article: str
    name: str | None = None
    image_url: str | None = None
    manager: str | None
    subject: str
    code: str


class FilterArticle(BaseModel):
    article: str
    name: str | None
    store_slug: str
    store_name: str
    image_url: str | None


class FilterValues(BaseModel):
    subjects: list[str]
    managers: list[str]
    articles: list[FilterArticle]


class ManagerScope(BaseModel):
    restricted: bool
    matched: bool


class FilterOptions(BaseModel):
    filters: FilterValues
    manager_scope: ManagerScope


def filter_options(rows: list[CatalogItem]) -> FilterOptions:
    return FilterOptions(
        filters=FilterValues(
            subjects=sorted({row.subject for row in rows}),
            managers=sorted({row.manager for row in rows if row.manager}),
            articles=[
                FilterArticle.model_validate(row, from_attributes=True)
                for row in sorted(rows, key=lambda row: ((row.name or "").casefold(), row.article))
            ],
        ),
        manager_scope=ManagerScope(restricted=False, matched=bool(rows)),
    )


def logistics_breakdown(result):
    logistics = result.get("logistics", {})
    components = {
        "logistics_delivery": logistics.get("delivery"),
        "logistics_returns": logistics.get("returns"),
        "logistics_repeat_delivery": logistics.get("repeat_delivery", 0.0),
        "logistics_transit": logistics.get("transit"),
    }
    total = logistics.get("total")
    return {
        **components,
        "logistics_adjustment": round(total - sum(components.values()), 2)
        if total is not None and all(value is not None for value in components.values())
        else None,
        "logistics": total,
    }


class DailyCalculation(BaseModel):
    date: str
    available: bool
    complete: bool
    status: str
    missing: list[str]
    messages: list[str]
    snapshot_available: bool
    orders_count: int | None
    net_orders_count: int | None
    calculation_version: int
    advertising_spend: float | None
    buyout_percent: float | None
    expected_buyouts: float | None
    advertising_per_unit: float | None
    net_profit: float | None
    day_profit: float | None
    day_purchase_value: float | None
    net_revenue: float | None
    logistics_delivery: float | None
    logistics_returns: float | None
    logistics_repeat_delivery: float | None
    logistics_transit: float | None
    logistics_adjustment: float | None
    logistics: float | None
    vat_value: float | None
    usn_value: float | None
    payment_acceptance: float | None
    acquiring_value: float | None
    commission_value: float | None
    team_commission_value: float | None
    fulfillment_expense: float | None
    total_cost: float | None
    loss: float | None
    disposal: float | None
    customer_price: float | None
    retail_price: float | None
    pay_price: float | None
    team_commission_percent: float | None
    vat_percent: float | None
    usn_percent: float | None
    acquiring_percent: float | None
    commission_percent: float | None
    fulfillment_cost: float | None
    purchase_price: float | None
    loss_percent: float | None
    disposal_cost: float | None


class ProfitAdvertising(BaseModel):
    sales_spend: float | None = None
    sales_revenue: float | None = None
    sales_drr: float | None = None
    impression_spend: float | None = None
    impressions_order_basis: float | None = None
    impressions_drr: float | None = None
    drr: float | None = None


class ProfitMetrics(BaseModel):
    orders_count: int | None
    net_orders_count: int | None
    stock: int | None
    stock_fbs: int | None
    stock_fbo: int | None
    stock_fulfillment: int | None
    buyout_orders_count: int | None
    orders_amount: int | float | None
    cancel_count: int | float | None
    cancel_amount: int | float | None
    net_orders_amount: int | float | None
    buyout_percent: int | float | None
    expected_buyout_amount: int | float | None
    stock_days: int | float | None
    stock_average_daily_orders: int | float | None
    impressions: int | float | None
    clicks: int | float | None
    ctr: int | float | None
    cpc: int | float | None
    advertising_spend: int | float | None
    drr: int | float | None
    margin: int | float | None
    purchase_value: int | float | None
    roi: int | float | None
    margin_orders_count: int | float | None
    roi_purchase_value: int | float | None
    advertising_drr: ProfitAdvertising
    margin_complete: bool
    purchase_complete: bool
    status: str
    margin_missing_days: list[str]
    messages: list[str]
    unavailable_days: list[str]
    orders_missing_days: list[str]
    ads_missing_days: list[str]


class ProfitRow(CatalogItem, ProfitMetrics):
    marketplace: str
    missing_parameters: MissingParameters
    funnel_period_from: str
    funnel_period_to: str
    daily_calculations: list[DailyCalculation]
    advertising_per_unit: float | None
    retail_price: float | None
    customer_price: float | None
    pay_price: float | None
    purchase_cost: float | None
    fulfillment_cost: float | None
    commission_percent: float | None
    delivery_with_returns: float | None
    acquiring_percent: float | None
    payment_acceptance: float | None
    vat_percent: float | None
    usn_percent: float | None
    team_commission_percent: float | None
    commission_value: float | None
    acquiring_value: float | None
    vat_value: float | None
    usn_value: float | None


class ProfitTotals(ProfitMetrics):
    buyout_count: int | None
    buyout_amount: float | None
    covered_products: int
    product_count: int
    unavailable_products: list[str]
    margin_undercovered_days: list[str] | None = None


class ProfitCategory(ProfitTotals):
    row_kind: str
    name: str
    article: None
    image_url: str
    subject: str
    store_slug: str
    store_name: str
    manager: str | None
    daily_calculations: list[DailyCalculation]


def daily_row(saved: EconomicsHistoryDay) -> DailyCalculation:
    day = saved.day
    values = saved.inputs or StoredValues()
    buyout = values.buyout_percent
    count, spend, bought = saved.orders_count, saved.advertising_spend, saved.expected_buyouts
    result = (
        calculate(
            {**values.model_dump(exclude_unset=True), "advertising_mode": "actual"},
            advertising_spend=spend,
            orders_count=saved.net_orders_count,
            version=saved.calculation_version,
        )
        if values.model_fields_set
        else {}
    )
    costs = result.get("costs", {})
    row = {
        "date": day,
        "available": saved.profit is not None,
        "complete": saved.complete,
        "status": saved.status,
        "missing": saved.missing,
        "messages": saved.messages,
        "snapshot_available": bool(values.model_fields_set),
        "orders_count": count,
        "net_orders_count": saved.net_orders_count,
        "advertising_spend": spend,
        "buyout_percent": buyout,
        "expected_buyouts": bought,
        "advertising_per_unit": round(spend / bought, 2)
        if bought and spend is not None
        else 0.0
        if spend == 0
        else None,
        "net_profit": result.get("margin") if bought else None,
        "day_profit": saved.profit,
        "day_purchase_value": saved.purchase_value,
        "net_revenue": None
        if not bought or result.get("margin") is None or values.purchase_price is None
        else round(result["margin"] + values.purchase_price, 2),
        **logistics_breakdown(result),
        "vat_value": costs.get("vat"),
        "usn_value": costs.get("usn"),
        "calculation_version": saved.calculation_version,
        "payment_acceptance": values.payment_acceptance,
        "acquiring_value": costs.get("acquiring"),
        "commission_value": costs.get("commission"),
        "team_commission_value": costs.get("company_commission"),
        "fulfillment_expense": costs.get("fulfillment", 0.0 if costs else None),
        "total_cost": result.get("total_cost"),
        "loss": costs.get("loss"),
        "disposal": costs.get("disposal"),
    }
    for key, source in {
        "customer_price": "buyer_price",
        "retail_price": "seller_price",
        "pay_price": "pay_price",
        "team_commission_percent": "company_commission_percent",
        **{
            key: key
            for key in (
                "vat_percent",
                "usn_percent",
                "acquiring_percent",
                "commission_percent",
                "fulfillment_cost",
                "purchase_price",
                "loss_percent",
                "disposal_cost",
            )
        },
    }.items():
        row[key] = getattr(values, source)
    return DailyCalculation.model_validate(row)


@dataclass(frozen=True, slots=True)
class ProfitDailySources:
    store_slug: str
    article: str
    saved: list[EconomicsHistoryDay]


@dataclass(frozen=True, slots=True)
class ProfitState:
    store_slug: str
    article: str
    state: EconomicsState


@dataclass(frozen=True, slots=True)
class ProfitFilters:
    subjects: set[str]
    managers: set[str]
    articles: set[str]


@dataclass(slots=True)
class ProfitReport:
    rows: list[ProfitRow] = field(default_factory=list)
    eligible: list[CatalogItem] = field(default_factory=list)
    details: list[ProfitDailySources] = field(default_factory=list)
    states: list[ProfitState] = field(default_factory=list)


def load_rows(
    stores: tuple[StoreSlug, ...],
    user: User | None,
    start: date,
    end: date,
    *,
    today: date | None = None,
    article: str = "",
    include_details: bool = False,
    selected_keys: set[tuple[StoreSlug, YandexArticle]] | None = None,
    for_target_price: bool = False,
    sources: ReportSources | None = None,
    filters: ProfitFilters | None = None,
    collect_details: bool = False,
) -> ProfitReport:
    today = today or datetime.now(MOSCOW_TIMEZONE).date()
    sources = sources or ReportSources()
    identities = {(row["store_slug"], row["article"]): row for row in catalog(stores, user, sources=sources)}
    products = load_products(
        stores,
        date_from=start,
        date_to=end,
        today=today,
        include_economics=False,
        article=article,
        include_inactive=True,
        allow_current_day=True,
        sources=sources,
    )
    days = metrics.days_between(start.isoformat(), end.isoformat())
    stocked_in_period = (
        get_products_with_stock_history(stores, MARKETPLACE, days[0], days[-1])
        if not for_target_price
        else set()
    )
    caches = {}
    for store in stores:
        orders, order_days = sources.read(metrics.get_history, store, "orders", days[0], days[-1])
        ads, ad_days = sources.read(metrics.get_history, store, "advertising", days[0], days[-1])
        by_order, by_ad = defaultdict(dict), defaultdict(dict)
        for row in orders:
            by_order[row["article"]][row["day"]] = row
        for row in ads:
            by_ad[row["article"]][row["day"]] = row
        by_history = defaultdict(list)
        articles = tuple(product.article for product in products if product.store_slug == store)
        for row in repository.history(store, days[0], days[-1], articles=articles):
            by_history[row["article"]].append(row)
        caches[store] = (
            economics.context(store, sources=sources, include_day_inputs=False),
            by_history,
            by_order,
            order_days,
            by_ad,
            ad_days,
        )
    report = ProfitReport()
    for product in products:
        store, article = product.store_slug, product.article
        identity = identities.get((store, article))
        if identity is None or (selected_keys is not None and (store, article) not in selected_keys):
            continue
        context, history, orders, order_days, ads, ad_days = caches[store]
        stocked = any((getattr(product.stock, key) or 0) > 0 for key in ("fbs", "fbo", "fulfillment"))
        if for_target_price:
            turnover = sum(net_amount(row) for row in orders[article].values())
            if not (stocked or (product.stock.inbound or 0) > 0 or turnover > 0):
                continue
        else:
            activity = [
                *orders[article].values(),
                *ads[article].values(),
                *(row["data"] for row in history[article]),
            ]
            has_orders_or_ads = any(
                (row.get("orders_count") or 0) > 0
                or (row.get("spend") or row.get("advertising_spend") or 0) > 0
                for row in activity
            )
            has_live_stock = start <= today <= end and stocked
            if not (has_orders_or_ads or has_live_stock or (store, article) in stocked_in_period):
                continue
        if collect_details:
            report.eligible.append(CatalogItem.model_validate(identity))
        if filters is not None and any(
            selected and str(identity.get(field) or "").casefold() not in selected
            for selected, field in (
                (filters.subjects, "subject"),
                (filters.managers, "manager"),
                (filters.articles, "article"),
            )
        ):
            continue
        state = economics.effective(store, article, "FBY", state_cache=context, estimate_tariff=True)
        if for_target_price:
            report.states.append(ProfitState(store, article, state))
        values = state.values
        saved = {row["day"]: row for row in shared.history(history[article], article)}
        if today.isoformat() in days:
            key = today.isoformat()
            live = economics.current_inputs(store, article, "FBY", today=today, state_cache=context)
            if key not in saved:
                saved[key] = {
                    "day": key,
                    "inputs": live.values.model_dump(exclude_unset=True),
                    "calculation_version": VERSION,
                }
        saved = resolve_period(days, saved, orders[article], ads[article], order_days, ad_days)
        period = aggregate(list(saved.values()), days)
        daily = []
        if collect_details or include_details:
            detail_context = ProfitDailySources(
                store, article, [EconomicsHistoryDay.model_validate(item) for item in saved.values()]
            )
            if collect_details:
                report.details.append(detail_context)
            if include_details:
                daily = daily_details(detail_context)
        known_orders = [row for day, row in orders[article].items() if day in order_days]
        order_totals = {
            key: round(sum(float(row.get(key) or 0) for row in known_orders), 2) if order_days else None
            for key in ("orders_count", "orders_amount", "cancel_count", "cancel_amount")
        }
        order_totals["orders_count"] = (
            sum(row["orders_count"] for row in saved.values() if row["orders_count"] is not None)
            if any(row["orders_count"] is not None for row in saved.values())
            else None
        )
        expected_amounts = [
            net_amount(orders[article].get(day, {})) * saved[day]["inputs"]["buyout_percent"] / 100
            for day in days
            if day in order_days and saved[day]["inputs"].get("buyout_percent") is not None
        ]
        expected_amount = sum(expected_amounts) if expected_amounts else None
        weights = [
            (row["inputs"]["buyout_percent"], row["net_orders_count"])
            for row in saved.values()
            if row["net_orders_count"] is not None and row["inputs"].get("buyout_percent") is not None
        ]
        weight = sum(count for _, count in weights)
        period_buyout = (
            round(sum(percent * count for percent, count in weights) / weight, 2) if weight else None
        )
        stock, ad = product.stock, product.advertising
        known_spend = [
            row["advertising_spend"] for row in saved.values() if row["advertising_spend"] is not None
        ]
        spend = round(sum(known_spend), 2) if known_spend else None
        bought = sum(
            float(row.get("expected_buyouts") or 0) for row in saved.values() if row.get("profit") is not None
        )
        current = calculate(values.model_dump(exclude_unset=True), without_advertising=True)
        costs = current.get("costs", {})
        row = {
            **identity,
            **order_totals,
            "marketplace": MARKETPLACE,
            "net_orders_count": sum(
                row["net_orders_count"] for row in saved.values() if row["net_orders_count"] is not None
            )
            if order_totals["orders_count"] is not None
            else None,
            "net_orders_amount": round(order_totals["orders_amount"] - order_totals["cancel_amount"], 2)
            if order_days
            else None,
            "buyout_percent": period_buyout,
            "buyout_orders_count": weight,
            "expected_buyout_amount": round(expected_amount, 2) if expected_amount is not None else None,
            "stock": stock.total,
            "stock_fbs": stock.fbs,
            "stock_fbo": stock.fbo,
            "stock_fulfillment": stock.fulfillment,
            "stock_days": stock.days,
            "stock_average_daily_orders": stock.average_daily_orders,
            **{key: getattr(ad, key) for key in ("impressions", "clicks", "ctr", "cpc")},
            "advertising_spend": spend,
            "advertising_per_unit": round(ad.per_delivery, 2) if ad.per_delivery is not None else None,
            "drr": ad.drr,
            "advertising_drr": {
                key: getattr(ad, key)
                for key in (
                    "sales_spend",
                    "sales_revenue",
                    "sales_drr",
                    "impression_spend",
                    "impressions_order_basis",
                    "impressions_drr",
                )
            },
            "margin": period["margin"],
            "purchase_value": period["purchase_value"],
            "roi": period["roi"],
            "margin_orders_count": round(bought, 2),
            "margin_complete": period["complete"],
            "margin_missing_days": period["coverage"]["missing_dates"],
            "missing_parameters": period["missing_parameters"],
            "messages": period["messages"],
            "status": period["status"],
            "unavailable_days": period["unavailable_days"],
            "purchase_complete": period["purchase_complete"],
            "roi_purchase_value": period["roi_purchase_value"],
            "daily_calculations": daily,
            "funnel_period_from": days[0],
            "funnel_period_to": days[-1],
            "orders_missing_days": [day for day in days if saved[day]["orders_count"] is None],
            "ads_missing_days": [day for day in days if saved[day]["advertising_spend"] is None],
            "retail_price": values.seller_price,
            "customer_price": values.buyer_price,
            "pay_price": values.pay_price,
            "purchase_cost": values.purchase_price,
            "fulfillment_cost": values.fulfillment_cost,
            "commission_percent": values.commission_percent,
            "delivery_with_returns": current.get("logistics", {}).get("total"),
            "acquiring_percent": values.acquiring_percent,
            "payment_acceptance": values.payment_acceptance,
            "vat_percent": values.vat_percent,
            "usn_percent": values.usn_percent,
            "team_commission_percent": values.company_commission_percent,
            **{
                key + "_value": costs.get(source)
                for key, source in [
                    ("commission", "commission"),
                    ("acquiring", "acquiring"),
                    ("vat", "vat"),
                    ("usn", "usn"),
                ]
            },
        }
        report.rows.append(ProfitRow.model_validate(row))
    report.rows.sort(
        key=lambda row: (-(row.orders_amount or 0), str(row.name or "").casefold(), row.article),
    )
    return report


def daily_details(context: ProfitDailySources) -> list[DailyCalculation]:
    return [daily_row(item) for item in context.saved]


def totals(rows: list[ProfitRow]) -> ProfitTotals:
    """Share WB weighted formulas while retaining unknown YM source values."""
    from app.economics.reporting import _unit_profit_report_totals

    result = _unit_profit_report_totals([row.model_dump(exclude_unset=True) for row in rows])
    ad_basis = total_offer_basis(row.advertising_drr.model_dump(exclude_unset=True) for row in rows)
    result["drr"] = ad_basis.get("drr")
    result["advertising_drr"] = ad_basis
    for keys in (
        (
            "orders_count",
            "orders_amount",
            "cancel_count",
            "cancel_amount",
            "net_orders_count",
            "net_orders_amount",
        ),
        ("advertising_spend", "impressions", "clicks", "ctr", "cpc"),
        ("stock_average_daily_orders", "stock_days"),
    ):
        if rows and all(getattr(row, keys[0]) is None for row in rows):
            for key in keys:
                result[key] = None
    result["orders_missing_days"] = sorted({day for row in rows for day in row.orders_missing_days})
    result["ads_missing_days"] = sorted({day for row in rows for day in row.ads_missing_days})
    return ProfitTotals.model_validate(result)


def categories(rows: list[ProfitRow]) -> list[ProfitCategory]:
    from app.economics.reporting import _unit_profit_category_rows

    grouped = defaultdict(list)
    for row in rows:
        grouped[row.subject].append(row)
    summary = _unit_profit_category_rows(
        [row.model_dump(exclude={"daily_calculations"}, exclude_unset=True) for row in rows]
    )
    return [
        ProfitCategory.model_validate(
            {**item, **totals(grouped[item["subject"]]).model_dump(exclude_unset=True)}
        )
        for item in summary
    ]
