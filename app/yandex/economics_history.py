"""Daily YM series for the shared WB-style 14-day chart (plus a comparison week)."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from math import isfinite

from app.core.domain import MOSCOW_TIMEZONE
from app.repositories import catalog, stock_history
from app.repositories import unit_economics_yandex as metrics
from app.repositories import yandex_economics as repository
from app.yandex import economics
from app.yandex import economics_shared as shared
from app.yandex.advertising_metrics import BREAKDOWN_SOURCE, AdvertisingBasis
from app.yandex.economics_calculation import VERSION
from app.yandex.economics_days import resolve_day
from app.yandex.economics_models import EconomicsHistoryDay, YandexArticle
from app.yandex.order_basis import net_amount


def _chart_price(data):
    values = data.get("inputs") or data.get("values") or {}
    value = values.get("buyer_price")
    try:
        price = float(value) if value is not None else None
    except (TypeError, ValueError):
        price = None
    if price is not None and not isfinite(price):
        price = None
    return {
        "price_with_spp_rub": price,
        "price_with_spp_estimated": bool(
            price is not None
            and (
                (data.get("pricing") or {}).get("buyer_estimated")
                or "Расчётная" in str((data.get("origins") or {}).get("buyer_price", ""))
            )
        ),
    }


def _chart_prices_by_day(rows, article):
    """Prices survive legacy model merging; conflicting model prices stay unknown."""
    grouped = defaultdict(dict)
    for row in rows:
        if row["article"] == article and row["scheme"] in (shared.SCHEME, *shared.SOURCE_SCHEMES):
            grouped[row["day"]][row["scheme"]] = row["data"]
    result = {}
    for day, models in grouped.items():
        if shared.SCHEME in models:
            result[day] = _chart_price(models[shared.SCHEME])
            continue
        prices = [_chart_price(data) for data in models.values()]
        known = [item for item in prices if item["price_with_spp_rub"] is not None]
        distinct = {item["price_with_spp_rub"] for item in known}
        result[day] = {
            "price_with_spp_rub": next(iter(distinct)) if len(distinct) == 1 else None,
            "price_with_spp_estimated": len(distinct) == 1
            and any(item["price_with_spp_estimated"] for item in known),
        }
    return result


@dataclass(frozen=True, slots=True)
class ChartPoint:
    date: str
    label: str
    orders_count: int | None
    turnover_rub: float | None
    price_with_spp_rub: float | None
    price_with_spp_estimated: bool
    buyout_percent: float | None
    advertising_rub: float | None
    drr_percent: float | None
    delivered_count: int | None
    sales_boost_rub: float | None
    impressions_boost_rub: float | None
    margin_rub: float | None
    margin_complete: bool
    messages: list[str]
    fbs_units: int | None
    fbo_units: int | None
    fulfillment_units: int | None
    stock_units: int | None


@dataclass(frozen=True, slots=True)
class ProductEconomicsHistory:
    history: list[EconomicsHistoryDay]
    chart: list[ChartPoint]
    today: str
    scheme: str


def product_history(
    store: str, article: str, scheme: str, *, today: date | None = None
) -> ProductEconomicsHistory:
    """Read local history only; opening the chart never loads APIs or saves snapshots."""
    today = today or datetime.now(MOSCOW_TIMEZONE).date()
    start, end = (today - timedelta(days=20)).isoformat(), today.isoformat()
    saved_rows = repository.history(
        store, (today - timedelta(days=30)).isoformat(), today.isoformat(), articles=(article,)
    )
    history = shared.history(saved_rows, article)
    chart_prices = _chart_prices_by_day(saved_rows, article)
    closed = {row["day"]: row for row in history}
    history_start = (today - timedelta(days=30)).isoformat()
    ads, ads_days = metrics.get_history(store, "advertising", history_start, end, article=article)
    split_days = set(metrics.loaded_day_times(store, BREAKDOWN_SOURCE, history_start, end)) & ads_days
    orders, order_days = metrics.get_history(store, "orders", history_start, end, article=article)
    ads = {row["day"]: row for row in ads if row["article"] == article}
    orders = {row["day"]: row for row in orders if row["article"] == article}
    history = [
        EconomicsHistoryDay.model_validate(
            resolve_day(
                row["day"],
                row,
                orders.get(row["day"], {}),
                ads.get(row["day"], {}),
                row["day"] in order_days,
                row["day"] in ads_days,
            )
        )
        for row in history
    ]
    stocks = {
        row["day"]: row
        for row in stock_history.get_daily_stock_history(
            (store,), metrics.MARKETPLACE, start, end, article=article
        )
        if row["article"] == article
    }
    current_stock = next(
        (
            row
            for row in catalog.get_stock_items(store, metrics.MARKETPLACE, ("fbs", "fbo"), article=article)
            if row["article"] == article
        ),
        {},
    )
    cache = economics.context(store, articles=(YandexArticle(article),))
    current = economics.current_inputs(store, article, scheme, today=today, state_cache=cache)
    sources = {
        row.source: row.values
        for row in cache.sources
        if row.article == article and row.values.basis in {"today_prices", "today_observations"}
    }
    live = {"inputs": current.values.model_dump(exclude_unset=True), "calculation_version": VERSION}
    chart = []
    for day in metrics.days_between(start, end):
        saved = closed.get(day, {})
        source = sources.get("day-input:" + day + ":" + shared.SCHEME)
        baseline = (
            live
            if day == end
            else {
                "inputs": source.values.model_dump(exclude_unset=True) if source and source.values else {},
                "calculation_version": (source.version if source else None) or VERSION,
            }
        )
        resolved = resolve_day(
            day, saved or baseline, orders.get(day, {}), ads.get(day, {}), day in order_days, day in ads_days
        )
        inputs = resolved["inputs"]
        buyout = inputs.get("buyout_percent")
        count, spend, profit = resolved["net_orders_count"], resolved["advertising_spend"], resolved["profit"]
        amount = net_amount(orders.get(day, {})) if day in order_days else None
        basis = AdvertisingBasis(order_amount=amount or 0)
        if day in split_days:
            basis.add_advertising(ads.get(day, {}), orders_loaded=day in order_days)
        day_price = chart_prices.get(day)
        if day_price is None:
            day_price = (
                _chart_price(
                    {
                        "values": live["inputs"],
                        "origins": current.origins.model_dump(exclude_unset=True),
                        "pricing": {"buyer_estimated": current.pricing.buyer_estimated},
                    }
                )
                if day == end
                else _chart_price(source.model_dump(exclude_unset=True) if source else {})
            )

        stock = stocks.get(day, {})
        quantities = {}
        for key, source_key in (("fbs", "fbs_stock"), ("fbo", "fbo_stock"), ("fulfillment", "ff_available")):
            value = stock.get(key)
            if value is None and day == end:
                value = current_stock.get(source_key)
            quantities[key + "_units"] = int(value) if value is not None else None
        available_stock = [value for value in quantities.values() if value is not None]
        chart.append(
            ChartPoint(
                date=day,
                label=day[8:10] + "." + day[5:7],
                orders_count=count,
                turnover_rub=amount,
                **day_price,
                buyout_percent=buyout,
                advertising_rub=round(spend, 2) if spend is not None else None,
                drr_percent=basis.ratios(buyout)[2] if day in split_days else None,
                delivered_count=basis.deliveries if day in split_days else None,
                sales_boost_rub=round(basis.sales_spend, 2) if day in split_days else None,
                impressions_boost_rub=round(basis.impression_spend, 2) if day in split_days else None,
                margin_rub=profit,
                margin_complete=resolved["complete"],
                messages=resolved["messages"],
                **quantities,
                stock_units=sum(available_stock) if available_stock else None,
            )
        )
    return ProductEconomicsHistory(history=history, chart=chart, today=end, scheme=scheme)
