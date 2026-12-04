"""Calculator DRR over matching advertising/order days in the last closed week."""

from collections import defaultdict
from datetime import timedelta

from app.repositories import unit_economics_yandex as metrics
from app.yandex.advertising_metrics import BREAKDOWN_SOURCE, AdvertisingBasis, offer_bases


def weekly_history(store, today, *, sources=None):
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
    return {
        "period_from": start,
        "period_to": end,
        "days": len(available),
        "expected_days": 7,
        "dates": available,
        "complete": len(available) == 7 and len(order_days) == 7,
        "advertising_days": len(advertising_days),
        "advertising_complete": len(advertising_days) == 7,
        "missing_dates": [day for day in expected if day not in available],
        "missing_orders_dates": [day for day in expected if day not in order_days],
        "missing_advertising_dates": [day for day in expected if day not in split_days],
        "products": offer_bases(ads, orders, split_days, order_days),
        "advertising_totals": dict(totals),
    }


def product_drr(history, article, buyout_percent):
    basis = history["products"].get(article, AdvertisingBasis())
    sales_drr, impressions_drr, drr = basis.ratios(buyout_percent)
    known = bool(history["days"])
    spend = round(basis.sales_spend + basis.impression_spend, 2)
    return {
        **{key: value for key, value in history.items() if key not in {"products", "advertising_totals"}},
        "spend": spend,
        "advertising_spend": round(history["advertising_totals"].get(article, 0.0), 2)
        if history["advertising_days"]
        else None,
        "orders_amount": round(basis.order_amount, 2),
        "orders_count": basis.order_count,
        "sales_spend": basis.sales_spend if known else None,
        "sales_drr": sales_drr if known else None,
        "impression_spend": basis.impression_spend if known else None,
        "impressions_drr": impressions_drr if known else None,
        "orders_missing": basis.orders_missing,
        "delivery_missing": basis.delivery_missing,
        "boosted_deliveries": basis.boosted_deliveries if known else None,
        "per_delivery": basis.per_delivery(buyout_percent) if known else None,
        "buyout_percent": buyout_percent,
        "drr": drr if known else None,
        "message": (
            "Нет разбивки рекламы за последние 7 завершённых дней."
            if not known
            else "Для ДРР не хватает доставок с бустом или оборота с учётом выкупа."
            if drr is None
            else ""
        ),
    }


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
