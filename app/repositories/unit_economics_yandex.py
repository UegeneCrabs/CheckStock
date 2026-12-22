"""Daily Yandex history and current source snapshots, independent of WB ledgers."""

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import NamedTuple

from sqlalchemy import String, column, null, select, values

from app.dto.yandex_economics import AdvertisingDay, SalesOrderDay
from app.infrastructure.orm import UnitEconomicsYandexDailyMetricRecord, UnitEconomicsYandexLoadedDayRecord
from app.repositories.core import WRITE_LOCK, get_connection, read_connection
from app.yandex.advertising_metrics import BREAKDOWN_SOURCE, SHELF_SOURCE

MARKETPLACE = "YANDEX MARKET"
ORDER_HISTORY_DAYS = 21


def get_snapshots(store_slug: str) -> dict[str, dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM unit_economics_yandex_snapshots WHERE store_slug=?",
            (store_slug,),
        ).fetchall()
    return {row["source"]: _decode_snapshot(dict(row)) for row in rows}


def get_snapshot(store_slug: str, source: str) -> dict:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM unit_economics_yandex_snapshots WHERE store_slug=? AND source=?",
            (store_slug, source),
        ).fetchone()
    return _decode_snapshot(dict(row)) if row else {}


def _decode_snapshot(snapshot: dict) -> dict:
    snapshot["data"] = json.loads(snapshot.pop("data_json") or "null")
    return snapshot


def save_snapshot(
    store_slug: str,
    source: str,
    data: list[dict],
    period_from: str,
    period_to: str,
    now: str,
) -> None:
    with WRITE_LOCK, get_connection() as conn:
        if source == "orders":
            previous = conn.execute(
                "SELECT * FROM unit_economics_yandex_snapshots WHERE store_slug=? AND source='orders'",
                (store_slug,),
            ).fetchone()
            if previous:
                migrate_order_snapshot(conn, dict(previous))
            _replace_daily(conn, store_slug, source, data, period_from, period_to, now)
            data, period_from, period_to = _merge_orders_window(
                dict(previous) if previous else {}, data, period_from, period_to
            )
        conn.execute(
            """
            INSERT INTO unit_economics_yandex_snapshots
                (store_slug, source, period_from, period_to, data_json,
                 last_success_at, last_attempt_at, error)
            VALUES (?, ?, ?, ?, ?, ?, ?, NULL)
            ON CONFLICT(store_slug, source) DO UPDATE SET
                period_from=excluded.period_from, period_to=excluded.period_to,
                data_json=excluded.data_json, last_success_at=excluded.last_success_at,
                last_attempt_at=excluded.last_attempt_at, error=NULL
            """,
            (
                store_slug,
                source,
                period_from,
                period_to,
                json.dumps(data, ensure_ascii=False, allow_nan=False),
                now,
                now,
            ),
        )
        conn.commit()


def _merge_orders_window(
    previous: dict, rows: list[dict], start: str, end: str
) -> tuple[list[dict], str, str]:
    """Bound the compatibility cache; full history lives in the daily tables."""
    old_rows = json.loads(previous.get("data_json") or "null")
    period_from, period_to = start, end
    if old_rows is not None:
        old_start, old_end = previous["period_from"], previous["period_to"]
        if (
            old_start <= (date.fromisoformat(end) + timedelta(days=1)).isoformat()
            and old_end >= (date.fromisoformat(start) - timedelta(days=1)).isoformat()
        ):
            period_from, period_to = min(start, old_start), max(end, old_end)
    cutoff = (date.fromisoformat(period_to) - timedelta(days=ORDER_HISTORY_DAYS - 1)).isoformat()
    merged = {
        (row["article"], row["day"]): row
        for row in old_rows or []
        if not start <= row["day"] <= end and cutoff <= row["day"] <= period_to
    }
    merged.update({(row["article"], row["day"]): row for row in rows if start <= row["day"] <= end})
    return list(merged.values()), max(period_from, cutoff), period_to


def days_between(start: str, end: str) -> list[str]:
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if last < first:
        raise ValueError("Конец периода раньше начала")
    return [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]


def _replace_daily(conn, store: str, source: str, rows: list[dict], start: str, end: str, now: str):
    if source not in {"orders", "advertising", BREAKDOWN_SOURCE, SHELF_SOURCE}:
        raise ValueError("Неизвестный источник дневной истории")
    days = days_between(start, end)
    encoded = []
    keys = set()
    for row in rows:
        key = (row["day"], row["article"])
        if not start <= key[0] <= end or key in keys or not key[1]:
            raise ValueError("Некорректный день или повтор товара в дневном отчёте")
        keys.add(key)
        encoded.append((store, source, *key, json.dumps(row, ensure_ascii=False, allow_nan=False), now))
    conn.execute(
        "DELETE FROM unit_economics_yandex_daily_metrics WHERE store_slug=? AND source=? AND day>=? AND day<=?",
        (store, source, start, end),
    )
    conn.executemany(
        "INSERT INTO unit_economics_yandex_daily_metrics (store_slug,source,day,article,data_json,updated_at) "
        "VALUES (?,?,?,?,?,?)",
        encoded,
    )
    conn.executemany(
        "INSERT INTO unit_economics_yandex_loaded_days (store_slug,source,day,updated_at) VALUES (?,?,?,?) "
        "ON CONFLICT(store_slug,source,day) DO UPDATE SET updated_at=excluded.updated_at",
        [(store, source, day, now) for day in days],
    )


def save_daily(store: str, source: str, rows: list[dict], start: str, end: str, now: str) -> None:
    """Replace only a fully downloaded window, including successful empty days."""
    with WRITE_LOCK, get_connection() as conn:
        _replace_daily(conn, store, source, rows, start, end, now)
        conn.commit()


def save_advertising_day(store: str, rows: list[dict], day: str, now: str) -> None:
    """Track split coverage even when the new reports legitimately contain no rows."""
    with WRITE_LOCK, get_connection() as conn:
        _replace_daily(conn, store, "advertising", rows, day, day, now)
        _replace_daily(conn, store, BREAKDOWN_SOURCE, [], day, day, now)
        conn.commit()


def migrate_order_snapshot(conn, snapshot: dict) -> None:
    """Backfill known days once. Never turn a missing day into a zero or overwrite newer history."""
    if snapshot.get("data_json") is None:
        return
    store = snapshot["store_slug"]
    loaded = {
        row["day"]
        for row in conn.execute(
            "SELECT day FROM unit_economics_yandex_loaded_days WHERE store_slug=? AND source='orders'",
            (store,),
        )
    }
    rows = json.loads(snapshot["data_json"])
    for day in days_between(snapshot["period_from"], snapshot["period_to"]):
        if day not in loaded:
            _replace_daily(
                conn,
                store,
                "orders",
                [r for r in rows if r["day"] == day],
                day,
                day,
                snapshot["last_success_at"],
            )


def get_history(
    store: str, source: str, start: str, end: str, *, article: str | None = None
) -> tuple[list[dict], set[str]]:
    article_filter = " AND article=?" if article is not None else ""
    parameters = (store, source, start, end)
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT data_json FROM unit_economics_yandex_daily_metrics "
            "WHERE store_slug=? AND source=? AND day>=? AND day<=?"
            + article_filter
            + " ORDER BY day,article",
            (*parameters, article) if article is not None else parameters,
        ).fetchall()
        loaded = conn.execute(
            "SELECT day FROM unit_economics_yandex_loaded_days WHERE store_slug=? AND source=? AND day>=? AND day<=?",
            parameters,
        ).fetchall()
    return [json.loads(row["data_json"]) for row in rows], {row["day"] for row in loaded}


@dataclass(slots=True)
class OrderHistory:
    rows: list[SalesOrderDay] = field(default_factory=list)
    loaded_days: set[str] = field(default_factory=set)


@dataclass(slots=True)
class AdvertisingHistory:
    rows: list[AdvertisingDay] = field(default_factory=list)
    loaded_days: set[str] = field(default_factory=set)


@dataclass(slots=True)
class CalculationHistory:
    orders: OrderHistory = field(default_factory=OrderHistory)
    advertising: AdvertisingHistory = field(default_factory=AdvertisingHistory)
    breakdown_days: set[str] = field(default_factory=set)


class CalculationWindow(NamedTuple):
    start: str
    end: str


def _calculation_windows(
    period_start: str, period_end: str, recent_start: str, recent_end: str
) -> tuple[CalculationWindow, ...]:
    if recent_start > recent_end:
        return (CalculationWindow(period_start, period_end),)
    if recent_start <= period_end:
        return (CalculationWindow(min(period_start, recent_start), max(period_end, recent_end)),)
    return (CalculationWindow(period_start, period_end), CalculationWindow(recent_start, recent_end))


def get_calculation_history(
    store: str,
    orders_start: str,
    period_start: str,
    period_end: str,
    today: str,
    *,
    article: str | None = None,
    include_calculator: bool = False,
) -> CalculationHistory:
    current_day = date.fromisoformat(today)
    yesterday = (current_day - timedelta(days=1)).isoformat()
    recent_start = (current_day - timedelta(days=7)).isoformat() if include_calculator else today
    windows = [
        ("orders", orders_start, today),
        *(
            ("advertising", start, end)
            for start, end in _calculation_windows(period_start, period_end, recent_start, today)
        ),
        *(
            (BREAKDOWN_SOURCE, start, end)
            for start, end in _calculation_windows(period_start, period_end, recent_start, yesterday)
        ),
    ]
    window = (
        values(column("source", String), column("first_day", String), column("last_day", String))
        .data(windows)
        .cte("source_window")
    )
    metric = UnitEconomicsYandexDailyMetricRecord.__table__
    loaded = UnitEconomicsYandexLoadedDayRecord.__table__
    facts = (
        select(metric.c.source, metric.c.day, metric.c.article, metric.c.data_json)
        .join_from(window, metric, metric.c.source == window.c.source)
        .where(
            metric.c.store_slug == store,
            metric.c.source != BREAKDOWN_SOURCE,
            metric.c.day.between(window.c.first_day, window.c.last_day),
        )
    )
    if article is not None:
        facts = facts.where(metric.c.article == article)
    confirmations = (
        select(loaded.c.source, loaded.c.day, null().label("article"), null().label("data_json"))
        .join_from(window, loaded, loaded.c.source == window.c.source)
        .where(loaded.c.store_slug == store, loaded.c.day.between(window.c.first_day, window.c.last_day))
    )
    # One statement observes facts and confirmations in the same database snapshot.
    statement = facts.union_all(confirmations).order_by("day", "article")
    history = CalculationHistory()
    with read_connection() as conn:
        for source, day, sku, payload in conn.execute(statement):
            if source == BREAKDOWN_SOURCE:
                history.breakdown_days.add(day)
            elif sku is None:
                daily = history.orders if source == "orders" else history.advertising
                daily.loaded_days.add(day)
            elif source == "orders":
                history.orders.rows.append(SalesOrderDay.model_validate_json(payload))
            else:
                history.advertising.rows.append(AdvertisingDay.model_validate_json(payload))
    return history


def loaded_day_times(store: str, source: str, start: str, end: str) -> dict[str, str]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT day,updated_at FROM unit_economics_yandex_loaded_days "
            "WHERE store_slug=? AND source=? AND day>=? AND day<=?",
            (store, source, start, end),
        ).fetchall()
    return {row["day"]: row["updated_at"] for row in rows}


def orders_subsidy_backfill_window(store: str, today: date) -> tuple[date, date] | None:
    """Find old monetary data; counts and novelty classification remain unchanged."""
    last = today - timedelta(days=7)
    rows, _ = get_history(store, "orders", (today - timedelta(days=365)).isoformat(), last.isoformat())
    legacy = [row["day"] for row in rows if row.get("amount_basis") != "with_subsidy"]
    if not legacy:
        return None
    # Restore the displayed recent periods first, then work backwards.
    last = date.fromisoformat(max(legacy))
    first = max(date.fromisoformat(min(legacy)), last - timedelta(days=6))
    return first, last


def get_buyout_settings(store: str) -> dict:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT buyout_period_days,default_buyout_percent FROM unit_economics_1c_cabinet_settings "
            "WHERE store_slug=? AND marketplace=?",
            (store, MARKETPLACE),
        ).fetchone()
    return dict(row) if row else {"buyout_period_days": 14, "default_buyout_percent": None}


def buyout_window_matches(snapshot: dict, days: int) -> bool:
    return (
        snapshot.get("data") is not None
        and (date.fromisoformat(snapshot["period_to"]) - date.fromisoformat(snapshot["period_from"])).days + 1
        == days
    )


def save_buyout_settings(
    store: str, period: int, default: float | None, now: str, user_id: int, user_name: str
):
    with WRITE_LOCK, get_connection() as conn:
        conn.execute(
            "INSERT INTO unit_economics_1c_cabinet_settings "
            "(store_slug,marketplace,buyout_period_days,default_buyout_percent,updated_at,updated_by_user_id,updated_by_name) "
            "VALUES (?,?,?,?,?,?,?) ON CONFLICT(store_slug,marketplace) DO UPDATE SET "
            "buyout_period_days=excluded.buyout_period_days,default_buyout_percent=excluded.default_buyout_percent,"
            "updated_at=excluded.updated_at,updated_by_user_id=excluded.updated_by_user_id,updated_by_name=excluded.updated_by_name",
            (store, MARKETPLACE, period, default, now, user_id, user_name),
        )
        conn.commit()


def record_error(store_slug: str, source: str, error: str, now: str) -> None:
    """Keep the last successful payload and its actual period on any API failure."""
    with WRITE_LOCK, get_connection() as conn:
        conn.execute(
            """
            INSERT INTO unit_economics_yandex_snapshots (store_slug, source, last_attempt_at, error)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(store_slug, source) DO UPDATE SET
                last_attempt_at=excluded.last_attempt_at, error=excluded.error
            """,
            (store_slug, source, now, error),
        )
        conn.commit()


def get_daily_orders(
    store_slug: str, date_from: str, date_to_exclusive: str, *, article: str | None = None
) -> list[SalesOrderDay]:
    article_filter = " AND article=?" if article is not None else ""
    parameters = (store_slug, MARKETPLACE, date_from, date_to_exclusive)
    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT article, substr(ordered_at, 1, 10) AS day,
                   SUM(quantity) AS orders_count, SUM(order_amount) AS orders_amount,
                   SUM(cancelled_quantity) AS cancel_count,
                   SUM(cancelled_amount) AS cancel_amount,
                   SUM(sold_quantity) AS sold_count
              FROM sales_order_lines
             WHERE store_slug=? AND marketplace=? AND ordered_at>=? AND ordered_at<?{article_filter}
             GROUP BY article, substr(ordered_at, 1, 10)
            """,
            (*parameters, article) if article is not None else parameters,
        ).fetchall()
    return [SalesOrderDay.model_validate(dict(row)) for row in rows if row["article"] is not None]
