"""Resolve dated YM inputs against local complete source days and manual overlays."""

from dataclasses import dataclass
from typing import NewType

from app.dto.yandex_economics import AdvertisingDay, EconomicsRecord, SalesOrderDay, StoredValues
from app.economics.completeness import describe
from app.economics.daily_calculation import calculate
from app.yandex.economics_calculation import VERSION


def resolve_day(day, saved, order, ad, orders_known, ads_known):
    inputs = dict(saved.get("inputs") or {})
    overrides = saved.get("overrides") or {}
    count = overrides.get("orders_count", int(order.get("orders_count") or 0) if orders_known else None)
    spend = overrides.get("advertising_spend", float(ad.get("spend") or 0) if ads_known else None)
    cancellations = int(order.get("cancel_count") or 0) if orders_known else inputs.get("cancel_count", 0)
    inputs.update(orders_count=count, cancel_count=cancellations, advertising_spend=spend)
    version = saved.get("calculation_version") or VERSION
    values, result = calculate("YANDEX MARKET", inputs, version)
    missing = result["daily_missing"]
    return {**saved, "day": day, "inputs": values, "result": result,
            "orders_count": count, "net_orders_count": values["net_orders_count"],
            "advertising_spend": spend, "expected_buyouts": result["expected_buyouts"],
            "profit": result["day_profit"], "purchase_value": result["purchase_value"],
            "missing": missing, "complete": result["daily_complete"], "status": result["daily_status"],
            "messages": ["Не учтены / неизвестны: " + ", ".join(describe(missing, day))] if missing else [],
            "calculation_version": version}


def resolve_period(days, saved, orders, ads, order_days, ad_days):
    return {day: resolve_day(day, saved.get(day, {}), orders.get(day, {}), ads.get(day, {}),
                             day in order_days, day in ad_days) for day in days}


class SavedCalculationDay(EconomicsRecord):
    day: str
    inputs: StoredValues
    overrides: StoredValues
    calculation_version: int | None


@dataclass(frozen=True, slots=True)
class CalculationPeriodSources:
    days: list[str]
    saved: list[SavedCalculationDay]
    orders: list[SalesOrderDay]
    advertising: list[AdvertisingDay]
    order_days: set[str]
    advertising_days: set[str]


CalculationParameter = NewType("CalculationParameter", str)


@dataclass(frozen=True, slots=True)
class CalculationDay:
    day: str
    advertising_spend: float | None
    profit: float | None
    purchase_value: float | None
    missing: list[CalculationParameter]
    orders_count: int | None
    net_orders_count: int | None
    expected_buyouts: float | None
    complete: bool
    status: str
    calculation_version: int


def resolve_calculation_period(sources: CalculationPeriodSources) -> list[CalculationDay]:
    saved_days = {row.day: row for row in sources.saved}
    orders = {row.day: row for row in sources.orders}
    advertising = {row.day: row for row in sources.advertising}
    days = []
    for day in sources.days:
        saved = saved_days.get(day)
        inputs = saved.inputs.model_dump(exclude_unset=True) if saved else {}
        overrides = saved.overrides.model_dump(exclude_unset=True) if saved else {}
        order = orders.get(day)
        ad = advertising.get(day)
        orders_known = day in sources.order_days
        ads_known = day in sources.advertising_days
        order_count = order.orders_count if order else None
        ad_spend = ad.spend if ad else None
        cancel_count = order.cancel_count if order else None
        count = overrides.get("orders_count", (order_count or 0) if orders_known else None)
        spend = overrides.get("advertising_spend", (ad_spend or 0.0) if ads_known else None)
        cancellations = (cancel_count or 0) if orders_known else inputs.get("cancel_count", 0)
        inputs.update(orders_count=count, cancel_count=cancellations, advertising_spend=spend)
        version = (saved.calculation_version if saved else None) or VERSION
        values, result = calculate("YANDEX MARKET", inputs, version)
        days.append(
            CalculationDay(
                day=day,
                advertising_spend=spend,
                profit=result["day_profit"],
                purchase_value=result["purchase_value"],
                missing=result["daily_missing"],
                orders_count=count,
                net_orders_count=values["net_orders_count"],
                expected_buyouts=result["expected_buyouts"],
                complete=result["daily_complete"],
                status=result["daily_status"],
                calculation_version=version,
            )
        )
    return days
