"""Versioned daily observations and manual overlays, committed as one transaction.

The first source observation is immutable, and manual overlays survive refreshes.
Reads never capture.
"""

import hashlib
import json
from datetime import UTC, date, datetime

from app.economics.daily_calculation import calculate
from app.repositories.core import WRITE_LOCK, get_connection


class Conflict(ValueError):
    pass


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, default=str)


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def now():
    return datetime.now(UTC).isoformat()


def _decode(row, *, inputs_only=False, payload=None):
    saved = json.loads(row["payload_json"]) if payload is None else payload
    # Read only the recorded inputs with their formula version; current settings
    # and remote sources are never consulted by a read/recalculation.
    if inputs_only:
        source, overrides = saved["source"], saved.get("overrides") or {}
        # The report applies today's loaded order/ad coverage before calculating
        # this day. Avoid calculating the same inputs once more just to load it.
        payload = {"source": source, "overrides": overrides, "version": source.get("version"),
                   "values": {**source["values"], **overrides}, "result": {}}
    else:
        payload = resolved(row["marketplace"], saved["source"], saved.get("overrides"), saved.get("original"))
    return {**payload, "revision": row["revision"], "token": str(row["revision"])}


def _select(conn, key):
    return conn.execute(
        "SELECT * FROM economics_daily WHERE marketplace=? AND store_slug=? AND article=? AND day=?",
        key,
    ).fetchone()


def observation(values, *, origins=None, raw=None, captured_at=None, version=None, basis="observed"):
    return {
        "values": values,
        "origins": origins or {},
        "raw": raw or {},
        "captured_at": captured_at or now(),
        "version": version,
        "basis": basis,
    }


def resolved(marketplace, source, overrides=None, original=None):
    overrides = overrides or {}
    values, result = calculate(marketplace, {**source["values"], **overrides}, source.get("version"))
    return {
        "original": original or source,
        "source": source,
        "overrides": overrides,
        "values": values,
        "result": result,
        "version": source.get("version"),
    }


def from_wb(row):
    values = json.loads(row["inputs_json"])
    values.setdefault("orders_count", values.get("advertising_orders_count"))
    source = observation(
        values,
        raw=dict(row),
        captured_at=row["captured_at"],
        version=row["calculation_version"],
        basis="legacy",
    )
    payload = resolved("WB", source)
    return {**payload, "revision": 0, "token": "legacy:" + digest(dict(row))}


def from_yandex(row, *, day_input=False, compact=False, inputs_only=False, payload=None):
    data = json.loads(row["payload_json"]) if payload is None else payload
    values = dict(data.get("values") if day_input else data.get("inputs") or {})
    if not day_input:
        values.update(orders_count=data.get("orders_count"), advertising_spend=data.get("advertising_spend"))
    source = observation(
        values,
        origins=data.get("origins"),
        raw={} if compact else data,
        captured_at=row["updated_at"] if day_input else row["captured_at"],
        version=data.get("version") if day_input else data.get("calculation_version"),
        basis="legacy",
    )
    result = (
        {"source": source, "overrides": {}, "values": values, "result": {}, "version": source["version"]}
        if inputs_only
        else resolved("YANDEX MARKET", source)
    )
    return {**result, "revision": 0, "token": "legacy:" + digest(dict(row))}


def _legacy(conn, key):
    market, store, article, day = key
    if market == "WB":
        row = conn.execute(
            "SELECT * FROM unit_economics_1c_daily_margin_snapshots WHERE store_slug=? AND article=? AND day=?",
            (store, article, day),
        ).fetchone()
        return from_wb(row) if row else None
    row = conn.execute(
        "SELECT * FROM yandex_economics_daily WHERE store_slug=? AND article=? AND day=? AND scheme='COMMON'",
        (store, article, day),
    ).fetchone()
    if row:
        return from_yandex(row)
    row = conn.execute(
        "SELECT * FROM yandex_economics_sources WHERE store_slug=? AND article=? AND source=?",
        (store, article, "day-input:" + day + ":COMMON"),
    ).fetchone()
    return from_yandex(row, day_input=True) if row else None


def get(key):
    with get_connection() as conn:
        row = _select(conn, key)
        data = _decode(row) if row else _legacy(conn, key)
        if data:
            data["source_times"] = source_times(key[0], data["source"])
    return data


def source_times(marketplace, source):
    """Expose actual recorded acquisition times, separately from snapshot time."""
    values, raw = source["values"], source.get("raw") or {}
    if marketplace == "WB":
        result = {
            k: values.get("source_synced_at")
            for k in ("purchase_price", "fulfillment_cost", "team_commission_percent", "turnover_days")
        }
        result.update({k: values.get("price_updated_at") for k in ("retail_price", "customer_price")})
        result.update(
            {
                k: values.get("product_settings_updated_at")
                for k in ("delivery_wb_rub", "return_cost_rub", "volume_l", "storage_wb_rub")
            }
        )
        result.update(
            {
                k: values.get("cabinet_settings_updated_at")
                for k in (
                    "acceptance_coefficient",
                    "wb_extra_tariff_percent",
                    "acquiring_percent",
                    "vat_percent",
                    "usn_percent",
                    "osno_percent",
                    "tax_system",
                )
            }
        )
        reference = raw.get("reference")
        if isinstance(reference, dict) and reference.get("team_commission_percent") is None:
            result["team_commission_percent"] = values.get("cabinet_settings_updated_at")
        if values.get("buyout_default_applied"):
            result["buyout_percent"] = values.get("cabinet_settings_updated_at")
    else:
        prices = raw.get("prices") or {}
        result = {
            "seller_price": prices.get("seller_checked_at"),
            "buyer_price": prices.get("checked_at") or prices.get("spp_checked_at"),
        }
        result.update(
            {k: (raw.get("source_1c") or {}).get("synced_at") for k in ("purchase_price", "fulfillment_cost")}
        )
    metrics = raw.get("daily_metrics") or {}
    for field, name in (("orders_count", "orders"), ("advertising_spend", "advertising")):
        rows = metrics.get(name) or raw.get(name) or []
        stamps = [r.get("updated_at") or r.get("synced_at") for r in rows]
        stamps = [s for s in stamps if s]
        result[field] = max(stamps) if stamps else metrics.get("received_at")
    return result


def records(marketplace, stores, start, end, *, articles=None, compact=False, inputs_only=False, include_reference=False):
    """Reports need calculated inputs, not the original/raw source audit payloads."""
    if not stores or articles is not None and not articles:
        return []
    marks = ",".join("?" for _ in stores)
    article_filter = ""
    parameters = (marketplace, *stores, start, end)
    if articles is not None:
        article_filter = " AND article IN (" + ",".join("?" for _ in articles) + ")"
        parameters += tuple(articles)
    result = []
    with get_connection() as conn:
        # Converting the entire audit archive to jsonb just to discard it was
        # the dominant report cost. Decode once and discard raw data per row,
        # with a server cursor so the full archive is never buffered in memory.
        with conn.stream(
            f"SELECT marketplace,store_slug,article,day,revision,payload_json FROM economics_daily WHERE marketplace=? AND store_slug IN ({marks}) AND day>=? AND day<=?{article_filter}",
            parameters,
        ) as rows:
            for row in rows:
                saved = json.loads(row["payload_json"])
                reference = (saved["source"].get("raw") or {}).get("reference") if include_reference else None
                if compact:
                    saved.pop("original", None)
                    saved["source"].pop("raw", None)
                decoded = {"store_slug": row["store_slug"], "article": row["article"], "day": row["day"], **_decode(row, inputs_only=inputs_only, payload=saved)}
                if include_reference:
                    decoded["reference_json"] = encode(reference) if reference is not None else None
                result.append(decoded)
    return result


def completed_yandex_days(store: str, before: date) -> tuple[date, ...]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT day FROM economics_daily WHERE marketplace=? AND store_slug=? AND day<? "
            "UNION SELECT day FROM yandex_economics_daily WHERE store_slug=? AND scheme='COMMON' AND day<? "
            "UNION SELECT SUBSTR(source,11,10) AS day FROM yandex_economics_sources "
            "WHERE store_slug=? AND source LIKE ? AND SUBSTR(source,11,10)<? ORDER BY day",
            (
                "YANDEX MARKET",
                store,
                before.isoformat(),
                store,
                before.isoformat(),
                store,
                "day-input:%:COMMON",
                before.isoformat(),
            ),
        )
        return tuple(date.fromisoformat(row["day"]) for row in rows)


def day_records(
    marketplace, store, day, *, articles=None, compact=False, inputs_only=False, day_input_bases=None
):
    """Bulk reads, including real legacy records. No synthetic backfill on GET."""
    if articles is not None and not articles:
        return {}
    article_filter = ""
    article_parameters = ()
    if articles is not None:
        article_filter = " AND article IN (" + ",".join("?" for _ in articles) + ")"
        article_parameters = tuple(articles)
    with get_connection() as conn:
        if marketplace == "WB":
            rows = conn.execute(
                "SELECT * FROM unit_economics_1c_daily_margin_snapshots WHERE store_slug=? AND day=?"
                + article_filter,
                (store, day, *article_parameters),
            ).fetchall()
            result = {r["article"]: from_wb(r) for r in rows}
        else:
            rows = conn.execute(
                "SELECT * FROM yandex_economics_sources WHERE store_slug=? AND source=?" + article_filter,
                (store, "day-input:" + day + ":COMMON", *article_parameters),
            )
            result = {}
            for row in rows:
                payload = json.loads(row["payload_json"])
                if day_input_bases is not None and payload.get("basis") not in day_input_bases:
                    continue
                result[row["article"]] = from_yandex(
                    row, day_input=True, compact=compact, inputs_only=inputs_only, payload=payload
                )
            rows = conn.execute(
                "SELECT * FROM yandex_economics_daily WHERE store_slug=? AND day=? AND scheme='COMMON'"
                + article_filter,
                (store, day, *article_parameters),
            )
            result.update(
                {r["article"]: from_yandex(r, compact=compact, inputs_only=inputs_only) for r in rows}
            )
    result.update(
        {
            r["article"]: r
            for r in records(
                marketplace, (store,), day, day, articles=articles, compact=compact, inputs_only=inputs_only
            )
        }
    )
    return result


def first_day(marketplace, store, articles):
    # Restrict the date range to permitted products too (no manager-scope leak).
    if not articles:
        return None
    with get_connection() as conn:
        rows = list(
            conn.execute(
                "SELECT article,MIN(day) AS day FROM economics_daily WHERE marketplace=? AND store_slug=? GROUP BY article",
                (marketplace, store),
            )
        )
        if marketplace == "WB":
            rows += list(
                conn.execute(
                    "SELECT article,MIN(day) AS day FROM unit_economics_1c_daily_margin_snapshots WHERE store_slug=? GROUP BY article",
                    (store,),
                )
            )
        else:
            rows += list(
                conn.execute(
                    "SELECT article,MIN(day) AS day FROM yandex_economics_daily WHERE store_slug=? AND scheme='COMMON' GROUP BY article",
                    (store,),
                )
            )
            rows += list(
                conn.execute(
                    "SELECT article,MIN(SUBSTR(source,11,10)) AS day FROM yandex_economics_sources WHERE store_slug=? AND source LIKE ? GROUP BY article",
                    (store, "day-input:%:COMMON"),
                )
            )
    dates = [r["day"] for r in rows if r["article"] in articles]
    return min(dates) if dates else None


def _write(conn, key, payload, revision):
    timestamp = now()
    if revision:
        result = conn.execute(
            "UPDATE economics_daily SET revision=?,payload_json=?,updated_at=? WHERE marketplace=? AND store_slug=? AND article=? AND day=? AND revision=?",
            (revision + 1, encode(payload), timestamp, *key, revision),
        )
    else:
        result = conn.execute(
            "INSERT INTO economics_daily (marketplace,store_slug,article,day,revision,payload_json,updated_at) VALUES (?,?,?,?,?,?,?) ON CONFLICT(marketplace,store_slug,article,day) DO NOTHING",
            (*key, 1, encode(payload), timestamp),
        )
    if result.rowcount != 1:
        raise Conflict("Дневной снимок изменился во время обновления.")


def capture(key, source):
    """Only called by writers/jobs. CAS also protects concurrent job processes."""
    for attempt in range(3):
        try:
            with WRITE_LOCK, get_connection() as conn:
                row = _select(conn, key)
                old = _decode(row) if row else _legacy(conn, key)

                def comparable(item):
                    return {k: v for k, v in item.items() if k != "captured_at"}

                if old and comparable(old["source"]) == comparable(source):
                    return False
                payload = resolved(key[0], source, (old or {}).get("overrides"), (old or {}).get("original"))
                _write(conn, key, payload, (old or {}).get("revision", 0))
                conn.commit()
            return True
        except Conflict:
            if attempt == 2:
                raise


def refresh_metrics(key, changes, raw):
    """Merge dated metrics into the latest source under CAS, never stale costs."""
    allowed = {"orders_count", "advertising_spend"}
    if key[0] == "YANDEX MARKET":
        allowed.add("cancel_count")
    if changes.keys() - allowed:
        raise ValueError("Обновление дневных метрик не может изменять цену или затраты.")
    for attempt in range(3):
        try:
            with WRITE_LOCK, get_connection() as conn:
                row = _select(conn, key)
                old = _decode(row) if row else _legacy(conn, key)
                if not old or not any(old["source"]["values"].get(k) != v for k, v in changes.items()):
                    return False
                source = {
                    **old["source"],
                    "values": {**old["source"]["values"], **changes},
                    "raw": {**old["source"]["raw"], "daily_metrics": raw},
                }
                payload = resolved(key[0], source, old["overrides"], old["original"])
                _write(conn, key, payload, old["revision"])
                conn.commit()
            return True
        except Conflict:
            if attempt == 2:
                raise


def wb_report_row(row):
    v, r = row["values"], row["result"]
    return {
        "store_slug": row["store_slug"],
        "article": row["article"],
        "day": row["day"],
        "marketplace": "WB",
        "unit_margin": r.get("margin"),
        "purchase_price": v.get("purchase_price"),
        "inputs_json": encode(v),
        "result_json": encode(r),
        "calculation_version": row.get("version") or 3,
        "price_day": v.get("price_day"),
        "captured_at": row["source"]["captured_at"],
        "daily_ledger": True,
        "overrides": row["overrides"],
    }


def yandex_report_row(row):
    v, r = row["values"], row["result"]
    data = {
        "day": row["day"],
        "scheme": "COMMON",
        "inputs": v,
        "origins": row["source"]["origins"],
        "orders_count": v.get("orders_count"),
        "advertising_spend": v.get("advertising_spend"),
        "expected_buyouts": r.get("expected_buyouts"),
        "profit": r.get("day_profit"),
        "purchase_value": r.get("purchase_value"),
        "calculation_version": row.get("version") or 15,
        "missing": r.get("daily_missing", []),
        "unit_missing": r.get("missing", []),
        "complete": r.get("daily_complete", False),
        "messages": r.get("daily_messages", []),
        "unit_messages": r.get("messages", []),
        "overrides": row["overrides"],
    }
    return {
        "store_slug": row["store_slug"],
        "article": row["article"],
        "day": row["day"],
        "scheme": "COMMON",
        "data": data,
        "payload_json": encode(data),
        "captured_at": row["source"]["captured_at"],
    }
