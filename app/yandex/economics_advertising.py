"""Calculator DRR over matching advertising/order days in the last closed week."""

from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from operator import attrgetter

from app.dto.yandex_economics import EconomicsRecord
from app.economics.report_sources import ReportSources
from app.repositories import unit_economics_yandex as metrics
from app.yandex.advertising_metrics import BREAKDOWN_SOURCE, AdvertisingBasis, offer_bases


@dataclass(frozen=True, slots=True)
class ArticleAdvertising:
    article: str
    basis: AdvertisingBasis
    spend: float = 0.0


@dataclass(frozen=True, slots=True)
class WeeklyAdvertisingHistory:
    period_from: str
    period_to: str
    dates: list[str]
    complete: bool
    advertising_days: int
    missing_dates: list[str]
    missing_orders_dates: list[str]
    missing_advertising_dates: list[str]
    products: list[ArticleAdvertising]


def calculation_offer_bases(
    history: metrics.CalculationHistory, start: str, end: str
) -> list[ArticleAdvertising]:
    bases: defaultdict[str, AdvertisingBasis] = defaultdict(AdvertisingBasis)
    breakdown_days = {
        day for day in history.breakdown_days & history.advertising.loaded_days if start <= day <= end
    }
    for row in history.advertising.rows:
        if row.day not in breakdown_days:
            continue
        basis = bases[row.article]
        if sales := row.sales_boost:
            spend = sales.spend or 0.0
            basis.sales_spend += spend
            basis.sales_missing |= spend > 0 and sales.attributed_amount is None
            basis.delivery_missing |= spend > 0 and sales.attributed_delivered is None
            basis.sales_revenue += sales.attributed_amount or 0
            basis.boosted_deliveries += sales.attributed_delivered or 0
            basis.deliveries += sales.delivered or 0
        if impressions := row.impressions_boost:
            spend = impressions.spend or 0.0
            basis.impression_spend += spend
            basis.orders_missing |= spend > 0 and row.day not in history.orders.loaded_days
    both = breakdown_days & history.orders.loaded_days
    for row in history.orders.rows:
        if row.day in both:
            basis = bases[row.article]
            basis.order_amount += row.net_amount
            basis.order_count += row.net_count
    return [ArticleAdvertising(article, basis) for article, basis in bases.items()]


def weekly_history(
    store: str, today: date, *, sources: ReportSources | None = None
) -> WeeklyAdvertisingHistory:
    read = sources.read if sources is not None else lambda loader, *args: loader(*args)
    start, end = (today - timedelta(days=7)).isoformat(), (today - timedelta(days=1)).isoformat()
    ads, ad_days = read(metrics.get_history, store, "advertising", start, end)
    orders, order_days = read(metrics.get_history, store, "orders", start, end)
    split_days = set(read(metrics.loaded_day_times, store, BREAKDOWN_SOURCE, start, end)) & ad_days
    expected = metrics.days_between(start, end)
    available = [day for day in expected if day in split_days]
    advertising_days = [day for day in expected if day in ad_days]
    totals: defaultdict[str, float] = defaultdict(float)
    for row in ads:
        if row["day"] in ad_days:
            totals[row["article"]] += float(row.get("spend") or 0)
    bases = offer_bases(ads, orders, split_days, order_days)
    return WeeklyAdvertisingHistory(
        start,
        end,
        available,
        len(available) == 7 and len(order_days) == 7,
        len(advertising_days),
        [day for day in expected if day not in available],
        [day for day in expected if day not in order_days],
        [day for day in expected if day not in split_days],
        [
            ArticleAdvertising(sku, bases.get(sku, AdvertisingBasis()), totals[sku])
            for sku in sorted(bases.keys() | totals.keys())
        ],
    )


def calculation_week(today: date, history: metrics.CalculationHistory) -> WeeklyAdvertisingHistory:
    start, end = (today - timedelta(days=7)).isoformat(), (today - timedelta(days=1)).isoformat()
    expected = metrics.days_between(start, end)
    days = set(expected)
    ad_days = history.advertising.loaded_days & days
    order_days = history.orders.loaded_days & days
    split_days = history.breakdown_days & ad_days
    available = [day for day in expected if day in split_days]
    advertising_days = [day for day in expected if day in ad_days]
    totals: defaultdict[str, float] = defaultdict(float)
    for row in history.advertising.rows:
        if row.day in ad_days:
            totals[row.article] += row.spend or 0.0
    bases = {row.article: row.basis for row in calculation_offer_bases(history, start, end)}
    return WeeklyAdvertisingHistory(
        period_from=start,
        period_to=end,
        dates=available,
        complete=len(available) == 7 and len(order_days) == 7,
        advertising_days=len(advertising_days),
        missing_dates=[day for day in expected if day not in available],
        missing_orders_dates=[day for day in expected if day not in order_days],
        missing_advertising_dates=[day for day in expected if day not in split_days],
        products=[
            ArticleAdvertising(sku, bases.get(sku, AdvertisingBasis()), totals[sku])
            for sku in sorted(bases.keys() | totals.keys())
        ],
    )


class CalculatorAdvertising(EconomicsRecord):
    period_from: str
    period_to: str
    days: int
    expected_days: int
    dates: list[str]
    complete: bool
    advertising_days: int
    advertising_complete: bool
    missing_dates: list[str]
    missing_orders_dates: list[str]
    missing_advertising_dates: list[str]
    spend: float
    advertising_spend: float | None
    orders_amount: float
    orders_count: int
    sales_spend: float | None
    sales_drr: float | None
    impression_spend: float | None
    impressions_drr: float | None
    orders_missing: bool
    delivery_missing: bool
    boosted_deliveries: int | None
    per_delivery: float | None
    buyout_percent: float | None
    drr: float | None
    message: str


def product_drr(
    history: WeeklyAdvertisingHistory, article: str, buyout_percent: float | None
) -> CalculatorAdvertising:
    index = bisect_left(history.products, article, key=attrgetter("article"))
    product = (
        history.products[index]
        if index < len(history.products) and history.products[index].article == article
        else ArticleAdvertising(article, AdvertisingBasis())
    )
    basis = product.basis
    sales_drr, impressions_drr, drr = basis.ratios(buyout_percent)
    known = bool(history.dates)
    spend = round(basis.sales_spend + basis.impression_spend, 2)
    return CalculatorAdvertising(
        period_from=history.period_from,
        period_to=history.period_to,
        days=len(history.dates),
        expected_days=7,
        dates=history.dates,
        complete=history.complete,
        advertising_days=history.advertising_days,
        advertising_complete=history.advertising_days == 7,
        missing_dates=history.missing_dates,
        missing_orders_dates=history.missing_orders_dates,
        missing_advertising_dates=history.missing_advertising_dates,
        spend=spend,
        advertising_spend=round(product.spend, 2) if history.advertising_days else None,
        orders_amount=round(basis.order_amount, 2),
        orders_count=basis.order_count,
        sales_spend=basis.sales_spend if known else None,
        sales_drr=sales_drr if known else None,
        impression_spend=basis.impression_spend if known else None,
        impressions_drr=impressions_drr if known else None,
        orders_missing=basis.orders_missing,
        delivery_missing=basis.delivery_missing,
        boosted_deliveries=basis.boosted_deliveries if known else None,
        per_delivery=basis.per_delivery(buyout_percent) if known else None,
        buyout_percent=buyout_percent,
        drr=drr if known else None,
        message=(
            "Нет разбивки рекламы за последние 7 завершённых дней."
            if not known
            else "Для ДРР не хватает доставок с бустом или оборота с учётом выкупа."
            if drr is None
            else ""
        ),
    )


def apply_calculator_drr(values, origins, weekly, scenario):
    """The calculator distributes ads across bought units on matching days."""
    scenario = scenario or {}
    per_unit = scenario.get("advertising_per_buyout")
    spend = scenario.get("advertising_spend")
    manual_drr = scenario.get("plan_drr") is not None and per_unit is None and spend is None
    manual = per_unit is not None or spend is not None or manual_drr
    price = values.get("seller_price")
    bought = (weekly.get("orders_count") or 0) * (values.get("buyout_percent") or 0) / 100
    if manual_drr:
        per_unit = (
            price * scenario["plan_drr"] / 100 * (values.get("buyout_percent") or 0) / 100
            if price is not None
            else None
        )
    elif not manual:
        per_unit = weekly["per_delivery"]
    elif per_unit is None:
        per_unit = spend / bought if spend is not None and bought > 0 else 0.0 if spend == 0 else None
    drr = (
        scenario["plan_drr"]
        if manual_drr
        else per_unit / price / (values.get("buyout_percent") / 100) * 100
        if per_unit is not None and price and price > 0 and (values.get("buyout_percent") or 0) > 0
        else 0.0
        if per_unit == 0
        else None
    )
    if not manual:
        drr = weekly["drr"]
    values.update(
        advertising_mode="plan" if manual else "weekly",
        advertising_basis="drr" if manual_drr else "per_buyout",
        plan_drr=drr,
        advertising_per_buyout=per_unit,
        advertising_spend=(per_unit * bought if per_unit is not None else None)
        if manual
        else weekly["advertising_spend"],
    )
    origin = (
        "Сценарий"
        if manual
        else f"Последние 7 завершённых дней: разбивка расходов за {weekly['days']} из 7 дней"
    )
    for key in ("plan_drr", "advertising_per_buyout", "advertising_spend", "advertising_mode"):
        origins[key] = origin
