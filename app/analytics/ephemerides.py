"""Two calendar weeks of saved WB data. No collection or writes on GET."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app import db
from app.analytics import analyzer
from app.core.constants import WEB
from app.core.domain import MOSCOW_TIMEZONE
from app.core.stores import STORES
from app.dto.ephemerides_goal import WeeklyGoalState
from app.exports import stock_sheet_inbound
from app.repositories import ephemerides as repository


@dataclass(slots=True, kw_only=True)
class WeeklyConversion:
    numerator: int | None = None
    denominator: int | None = None
    known_days: int = 0

    def add_day(self, *, numerator: int | None, denominator: int | None) -> None:
        if numerator is None or denominator is None:
            return
        self.numerator = (self.numerator or 0) + numerator
        self.denominator = (self.denominator or 0) + denominator
        self.known_days += 1

    @property
    def percent(self) -> float | None:
        return analyzer.ratio(self.numerator, self.denominator)


@dataclass(frozen=True, slots=True, kw_only=True)
class WeeklyTurnover:
    fact: float | None
    forecast: float | None
    known_days: int


def _weekly_turnover(
    amounts: tuple[float | None, ...], *, ongoing: bool, today_forecast: float | None
) -> WeeklyTurnover:
    known = [amount for amount in amounts if amount is not None]
    fact = round(sum(known), 2) if known else None
    forecast = None
    if known and len(known) == len(amounts):
        if not ongoing:
            forecast = fact
        elif today_forecast is not None:
            forecast = round((sum(known[:-1]) + today_forecast) * WEB.week_days / len(known), 2)
    return WeeklyTurnover(fact=fact, forecast=forecast, known_days=len(known))


def _stock_tag_value(value: str | None) -> str | None:
    if value is None:
        return None
    return str(value).strip() or None


def monday(day):
    return day - timedelta(days=day.weekday())


def week_info(day):
    year, number, _ = day.isocalendar()
    return {
        "start": day.isoformat(),
        "end": (day + timedelta(days=6)).isoformat(),
        "year": year,
        "number": number,
    }


def catalog(stores, user, *, sources=None):
    references = (
        sources.references
        if sources
        else analyzer.index(db.get_unit_economics_1c_product_reference_rows(stores))
    )
    result = []
    for store in stores:
        for product in sources.products[store] if sources else db.get_stock_items(store, "WB"):
            article = str(product["article"])
            reference = references.get((store, article), {})
            if analyzer.permitted(reference.get("manager"), user):
                result.append(
                    {
                        "id": f"{store}:{article}",
                        "store_slug": store,
                        "article": article,
                        "name": product.get("name") or article,
                        "barcode": product.get("barcode") or "",
                        "image": product.get("image_url") or "",
                        "project": STORES[store]["name"],
                        "manager": reference.get("manager") or "",
                        "category": reference.get("category") or "",
                        "code": reference.get("abc_code") or "",
                        "fbs": product.get("fbs_stock"),
                        "fbo": product.get("fbo_stock"),
                        "stockUpdated": product.get("mp_updated_at"),
                    }
                )
    return sorted(result, key=lambda row: (row["project"], row["name"].casefold(), row["article"]))


def attach_comments(rows, stores, start, end):
    permitted = {(row["store_slug"], row["article"]): row for row in rows}
    for row in rows:
        row["comments"] = {}
    for comment in repository.comments(stores, start.isoformat(), end.isoformat()):
        row = permitted.get((comment["store_slug"], comment["article"]))
        if row is not None:
            row["comments"][comment["week"] + ":" + comment["kind"]] = comment


def history(stores, week, user):
    weeks = [week_info(week - timedelta(weeks=i)) for i in range(12)]
    rows = catalog(stores, user)
    attach_comments(rows, stores, date.fromisoformat(weeks[-1]["start"]), week)
    return {"ok": True, "rows": rows, "weeks": weeks}


def load(
    stores,
    week,
    user,
    *,
    today=None,
    manual_goals: Mapping[tuple[str, str, date], WeeklyGoalState] | None = None,
):
    today = today or datetime.now(MOSCOW_TIMEZONE).date()
    week = monday(week)
    previous = week - timedelta(days=7)
    end = min(today, week + timedelta(days=6))
    trend_end = min(today - timedelta(days=1), week + timedelta(days=6))
    trend_days = tuple((trend_end - timedelta(days=offset)).isoformat() for offset in range(2, -1, -1))
    saved_goals = manual_goals or {}
    summary_days = tuple((week + timedelta(days=i)).isoformat() for i in range((end - week).days + 1))
    # Reuse the analyzer's established ROI/DRR/coverage rules, without its daily notes.
    sources = analyzer.Sources(stores, previous, today, last_week=week, include_reference=True)
    comparisons = [
        analyzer.load(
            stores, start, user, today=today, include_notes=False, sources=sources, include_current_roi=False
        )
        for start in (previous, week)
    ]
    source_rows = [{row["id"]: row for row in item["rows"]} for item in comparisons]
    rows = catalog(stores, user, sources=sources)
    saved_references = [
        row for daily in sources.snapshots.values() for row in daily.values() if "reference_json" in row
    ]
    prices, references = repository.dated_sources(
        stores, previous.isoformat(), end.isoformat(), references=saved_references
    )
    prices = analyzer.daily_index(prices)
    references = analyzer.daily_index(references)
    coverage = sources.coverage
    stock_snapshot = repository.weekly_stock(stores, week.isoformat())
    inbound = {
        store: stock_sheet_inbound.load(store, "WB", sources.products[store]).quantities for store in stores
    }
    weekly_metrics = [
        analyzer.calculations.load_product_metrics(
            stores,
            period_days=(last - start).days + 1,
            today=last,
        )
        if (last := min(today - timedelta(days=1), start + timedelta(days=6))) >= start
        else {}
        for start in (previous, week)
    ]
    for row in rows:
        key = (row["store_slug"], row["article"])
        nm_key = (key[0], key[1].partition(" / ")[0].strip())
        row["nm_id"] = nm_key[1]
        frozen = stock_snapshot.get(key, {})
        for field in ("fbs", "fbo", "ff", "fromCustomer"):
            row[field] = frozen.get(field)
        row["stockUpdated"] = frozen.get("captured_at")
        row["transitUpdated"] = frozen.get("captured_at")
        row["stockWeek"] = week.isoformat()
        row["inboundFbo"] = inbound[key[0]].get(key[1])
        stock = (row["fbs"], row["fbo"])
        row["stock"] = analyzer.total(stock)
        row["stockPartial"] = any(value is None for value in stock)
        order_rows = sources.orders.get(nm_key, {})
        covered_days = coverage[key[0]]["orders"]
        for idx, name in enumerate(("previous", "current")):
            start = (previous, week)[idx]
            last = min(today, start + timedelta(days=6))
            days = [(start + timedelta(days=i)).isoformat() for i in range((last - start).days + 1)]
            source = source_rows[idx].get(row["id"], {})
            candidates = [price for day, price in prices[key].items() if day in days]
            price = candidates[-1] if candidates else {}
            ongoing = start == monday(today)
            reference = {}
            if not ongoing:
                for day in reversed(days):
                    saved = references[key].get(day, {}).get("reference_json")
                    if saved:
                        reference = json.loads(saved)
                        break
            goal = source.get("goal") if ongoing else reference.get("goal_week")
            if name == "current":
                status = source.get("stockStatus") if ongoing else reference.get("stock_status")
                ends = source.get("stockEnds") if ongoing else reference.get("stock_end_week")
                row["stockStatus"] = _stock_tag_value(status)
                row["stockEnds"] = _stock_tag_value(ends)

            cart_conversion = WeeklyConversion()
            order_conversion = WeeklyConversion()
            for day in days:
                if day not in covered_days or day not in order_rows:
                    continue
                daily = order_rows[day]
                carts = daily.get("cart_count")
                cart_conversion.add_day(numerator=carts, denominator=daily.get("open_count"))
                order_conversion.add_day(numerator=daily.get("orders_count"), denominator=carts)
            retail, customer = price.get("retail_price"), price.get("customer_price_with_spp")
            saved_goal = saved_goals.get((*key, start))
            if saved_goal is not None and saved_goal.applied_quantity is not None:
                goal = saved_goal.applied_quantity
            metrics = weekly_metrics[idx].get(nm_key)
            completed = start + timedelta(days=6) < today
            fact_days = {day for day in days if day < today.isoformat()}
            known_days = fact_days & covered_days
            fact = (
                metrics["net_orders_count" if completed else "orders_count"]
                if metrics
                else 0
                if known_days
                else None
            )
            if known_days != fact_days:
                fact = (
                    sum(
                        int(item.get("orders_count") or 0)
                        - (int(item.get("cancel_count") or 0) if completed else 0)
                        for item in (metrics or {}).get("daily", [])
                        if item.get("date") in known_days
                    )
                    if known_days
                    else None
                )
            row[name] = {
                "spp": analyzer.ratio(retail - customer, retail) if retail and customer is not None else None,
                "wallet": price.get("customer_price_with_wallet"),
                "price": retail,
                "priceDay": price.get("day"),
                "goal": goal,
                "fact": fact,
                "factNet": completed,
                "turnover": goal * retail if goal is not None and retail is not None else None,
                "impressions": source.get("weights", {}).get("impressions"),
                "ctr": source.get("totalCtr"),
                "roi": source.get("roi"),
                "drr": source.get("drr"),
                "cartConversion": cart_conversion.percent,
                "orderConversion": order_conversion.percent,
                "weights": {
                    **source.get("weights", {}),
                    "cartOpens": cart_conversion.denominator,
                    "cartAdds": cart_conversion.numerator,
                    "orderCarts": order_conversion.denominator,
                    "orderCount": order_conversion.numerator,
                },
                "coverage": {
                    **source.get("coverage", {}),
                    "orders": len(known_days),
                    "cartConversionDetails": {
                        "known": cart_conversion.known_days,
                        "expected": len(days),
                        "complete": cart_conversion.known_days == len(days),
                    },
                    "orderConversionDetails": {
                        "known": order_conversion.known_days,
                        "expected": len(days),
                        "complete": order_conversion.known_days == len(days),
                    },
                },
            }
        saved_goal = saved_goals.get((*key, week))
        row["current"]["newGoal"] = saved_goal.quantity if saved_goal is not None else None
        row["newGoalVersion"] = saved_goal.version if saved_goal is not None else 0
        current = source_rows[1].get(row["id"], {})
        row["rating"] = current.get("rating")
        row["dayTurnover"] = {
            key: current.get(key) for key in ("plan", "fact", "forecast", "difference", "deviation")
        }
        row["current"]["salesTrend"] = [
            order_rows[day].get("net_orders_count")
            if day in order_rows
            else 0
            if day in covered_days
            else None
            for day in trend_days
        ]
        turnover = _weekly_turnover(
            tuple(
                order_rows[day].get("orders_amount")
                if day in order_rows
                else 0
                if day in covered_days
                else None
                for day in summary_days
            ),
            ongoing=end == today,
            today_forecast=current.get("forecast"),
        )
        row["weekTurnover"] = {
            "plan": row["current"]["turnover"],
            "fact": turnover.fact,
            "forecast": turnover.forecast,
            "coverage": {"orders": turnover.known_days, "expected": len(summary_days)},
        }
    rows.sort(key=lambda row: analyzer.turnover_sort_key(row, row["dayTurnover"]["fact"]))
    weeks = [week_info(week - timedelta(weeks=i)) for i in range(6)]
    attach_comments(rows, stores, week - timedelta(weeks=5), week)
    return {
        "ok": True,
        "rows": rows,
        "current": week_info(week),
        "previous": week_info(previous),
        "weeks": weeks,
        "today": today.isoformat(),
        "through": end.isoformat(),
        "trendDays": trend_days,
        "loaded_at": comparisons[1]["loaded_at"],
    }
