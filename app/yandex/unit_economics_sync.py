"""Read Yandex reports into a separate cache without changing the existing ledgers."""

import json
import math
import time
import urllib.parse
import urllib.request
import zipfile
from collections import defaultdict
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from threading import Lock

from app.config import settings
from app.core.constants import YANDEX_ORDERS
from app.core.domain import MOSCOW_TIMEZONE
from app.core.logging_config import tagged_logger
from app.core.stores import STORES
from app.jobs import locks as sync_locks
from app.orders.normalizers import yandex as order_normalizer
from app.repositories import unit_economics_yandex as repository
from app.repositories import yandex_report_limits as report_limits
from app.yandex import api, tokens
from app.yandex.accounts import resolve_business_id
from app.yandex.advertising_metrics import BREAKDOWN_SOURCE, IMPRESSIONS, SALES, SHELF_SOURCE, FormatMetrics

logger = tagged_logger(__name__, "yandex", "unit_economics_sync")
SYNC_INTERVAL_SECONDS = {
    "orders": 15 * 60,
    "reputation": 24 * 60 * 60,
    "advertising": 15 * 60,
    "buyout": 4 * 60 * 60,
}
RECENT_ORDER_DAYS = 7
SOURCES = ("orders", "reputation", "advertising", "buyout")
_REPORT_LOCKS: dict[int, Lock] = {}
_REPORT_LOCKS_GUARD = Lock()
_REPORT_INTERVALS = {
    "boost-consolidated": 120,
    "shows-boost": 120,
    "shows-sales": 600,
    "goods-feedback": 600,
}
# Poll the same generated report for ten minutes, without spending generation quota again.
_EXTENDED_REPORT_POLLING = {"goods-feedback", "boost-consolidated", "shows-boost", "shelf-statistics"}
_STORE_LOCKS = {(slug, source): Lock() for slug in STORES for source in SOURCES}


def _number(value: object) -> float:
    try:
        result = float(str(value).replace("\u00a0", "").replace(" ", "").replace(",", "."))
    except (TypeError, ValueError) as error:
        raise ValueError("В отчёте ЯМ отсутствует числовой показатель") from error
    if not math.isfinite(result) or result < 0:
        raise ValueError("В отчёте ЯМ некорректный числовой показатель")
    return result


def _report_rows(value: object, identifier: str) -> Iterator[dict[str, object]]:
    if isinstance(value, dict):
        if identifier in value:
            yield value
        else:
            for child in value.values():
                yield from _report_rows(child, identifier)
    elif isinstance(value, list):
        for child in value:
            yield from _report_rows(child, identifier)


def _strict_report_rows(value: object, identifier: str) -> list[dict[str, object]]:
    if isinstance(value, list):
        rows: list[dict[str, object]] = []
        for item in value:
            if not isinstance(item, dict) or any(not isinstance(key, str) for key in item):
                raise ValueError("invalid_report_row")
            rows.append(dict(item))
        return rows
    if isinstance(value, dict):
        if identifier in value:
            return [dict(value)]
        if not value:
            return []
        if any(not isinstance(child, (dict, list)) for child in value.values()):
            raise ValueError("invalid_report_wrapper")
        return [row for child in value.values() for row in _strict_report_rows(child, identifier)]
    raise ValueError("invalid_report_structure")


def download_report(
    url: str, sheet: str, identifier: str, *, strict_rows: bool = False
) -> list[dict[str, object]]:
    if urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("ЯМ не вернул HTTPS-ссылку на отчёт")
    with urllib.request.urlopen(url, timeout=settings.rnp_report_download_timeout_seconds) as response:
        content = response.read()
    rows: list[dict[str, object]] = []
    with zipfile.ZipFile(BytesIO(content)) as archive:
        names = [name for name in archive.namelist() if name.rsplit("/", 1)[-1] == sheet + ".json"]
        if len(names) != 1:
            raise ValueError(f"В отчёте ЯМ не найден лист {sheet}")
        data = json.loads(archive.read(names[0]).decode("utf-8-sig"))
        rows.extend(_strict_report_rows(data, identifier) if strict_rows else _report_rows(data, identifier))
        if (
            not rows
            and data not in ([], {})
            and not (isinstance(data, dict) and any(value == [] for value in data.values()))
        ):
            raise ValueError(f"Неизвестная структура отчёта ЯМ: {sheet}")
    return rows


def load_report(
    api_key: str,
    report: str,
    payload: dict[str, int | str],
    sheet: str,
    identifier: str,
    *,
    strict_rows: bool = False,
) -> list[dict[str, object]]:
    """Serialize report generation per business while allowing orders to sync independently.

    Count from completion, including retries and network delay, so the next generation cannot land inside the server's quota window."""
    business_id = int(payload["businessId"])
    with _REPORT_LOCKS_GUARD:
        report_lock = _REPORT_LOCKS.setdefault(business_id, Lock())
    interval = _REPORT_INTERVALS.get(report, 120)
    attempts = 0
    while True:
        with report_lock:
            try:
                handle = sync_locks.acquire(f"yandex-reports:{business_id}")
            except sync_locks.SyncJobBusyError:
                delay = 1.0
            else:
                try:
                    delay = report_limits.remaining(business_id, report)
                    if delay <= 0:
                        # Reserve before the request so --reload/crashes cannot erase the quota window.
                        report_limits.defer(
                            business_id, report, datetime.now(UTC) + timedelta(seconds=interval + 5)
                        )
                        attempts += 1
                        retry_at = None
                        retry_delay = interval + 5
                        try:
                            return _load_report(
                                api_key, report, payload, sheet, identifier, strict_rows=strict_rows
                            )
                        except api.YandexApiError as error:
                            retry_at = error.retry_at
                            if error.status in (420, 429):
                                retry_delay *= 2 ** (attempts - 1)
                            if not error.retryable or attempts == 3:
                                raise
                            delay = max(
                                retry_delay,
                                (retry_at - datetime.now(UTC)).total_seconds() + 5 if retry_at else 0,
                            )
                            logger.warning(
                                "ЯМ %s: повтор после ошибки %s через %.0f с (кабинет %s)",
                                report,
                                error.status or "сети",
                                delay,
                                business_id,
                            )
                        finally:
                            deadline = datetime.now(UTC) + timedelta(seconds=retry_delay)
                            if retry_at:
                                deadline = max(deadline, retry_at + timedelta(seconds=5))
                            report_limits.defer(business_id, report, deadline)
                finally:
                    handle.close()
        # A quota wait must not block other report types for this business.
        # Recheck the deadline under the lock after waking up.
        time.sleep(min(delay, 30))


def _load_report(
    api_key: str,
    report: str,
    payload: dict[str, int | str],
    sheet: str,
    identifier: str,
    *,
    strict_rows: bool = False,
) -> list[dict[str, object]]:
    generated = api.request(
        f"/v2/reports/{report}/generate", api_key, payload=payload, params={"format": "JSON"}
    )
    report_id = generated.get("reportId")
    if not report_id:
        raise ValueError("ЯМ не вернул идентификатор отчёта")
    poll_attempts = settings.rnp_report_poll_attempts
    poll_interval = settings.rnp_report_poll_interval_seconds
    if report in _EXTENDED_REPORT_POLLING:
        poll_attempts, poll_interval = 121, 5
    for attempt in range(poll_attempts):
        info = api.request(f"/v2/reports/info/{report_id}", api_key, method="GET")
        if info.get("status") == "DONE":
            return download_report(str(info.get("file") or ""), sheet, identifier, strict_rows=strict_rows)
        if info.get("status") == "FAILED":
            raise RuntimeError("ЯМ не смог сформировать отчёт")
        if attempt + 1 < poll_attempts:
            time.sleep(poll_interval)
    raise TimeoutError("Отчёт ЯМ ещё формируется")


def load_reputation(api_key: str, business_id: int) -> list[dict]:
    rows = load_report(api_key, "goods-feedback", {"businessId": business_id}, "paid_opinion_models", "sku")
    result = {}
    for row in rows:
        sku = str(row["sku"]).strip()
        rating = _number(row["rating"]) if row.get("rating") not in (None, "", "—", "-") else None
        if rating is not None and rating > 5:
            raise ValueError("Некорректный рейтинг ЯМ")
        count = int(_number(row["currentOpinionCount"]))
        result[sku] = {"sku": sku, "rating": rating, "reviews_count": count}
    return list(result.values())


def _advertising_number(row: dict, field: str) -> float:
    value = row[field]  # A missing column is a schema error, unlike an explicit null.
    if value is None and field in {"clicks", "clicksVendorWithFee"}:
        value = 0
    elif value is None and field == "cost":
        # shows-boost can omit a sub-kopeck cost (observed: 1 show, CPM 4.97).
        # Accept zero only if even the upper rounding bound of CPM proves it.
        # Other null monetary values remain unknown and must fail the import.
        shows = Decimal(str(_number(row.get("shows"))))
        cpm_upper = Decimal(str(_number(row.get("cpm")))) + Decimal("0.005")
        if shows * cpm_upper / 1000 < Decimal("0.005"):
            value = 0
    return _number(value)


def _optional_advertising_number(row: dict[str, object], field: str) -> float | None:
    value = row.get(field)
    if value in (None, "", "-", "—"):
        return None
    return _number(value)


def _optional_advertising_count(row: dict[str, object], field: str) -> int | None:
    value = _optional_advertising_number(row, field)
    if value is None:
        return None
    if not value.is_integer():
        raise ValueError(f"В рекламном отчёте ЯМ нецелое значение {field}")
    return int(value)


def _offer_advertising_metrics(row: dict[str, object], kind: str) -> FormatMetrics:
    sales = kind == SALES
    return {
        "spend": _advertising_number(row, "billedAmount" if sales else "cost"),
        "impressions": int(_advertising_number(row, "showsWithFee" if sales else "shows")),
        "clicks": int(_advertising_number(row, "clicksVendorWithFee" if sales else "clicks")),
        "ordered": _optional_advertising_count(row, "orderItemsWithFee" if sales else "orderedCount"),
        "attributed_amount": _optional_advertising_number(
            row, "ordersGvmDeliveredWithFee" if sales else "orderedAmount"
        ),
        "attributed_delivered": _optional_advertising_count(row, "orderItemsDeliveredWithFee")
        if sales
        else None,
        "delivered": _optional_advertising_count(row, "orderItemsDelivered") if sales else None,
        "delivered_amount": _optional_advertising_number(row, "ordersGvmDelivered") if sales else None,
        "title": str(row.get("offerName") or ""),
        "campaigns": [str(row["salesCampaignNames"])] if row.get("salesCampaignNames") else [],
    }


def _sum_if_known[T: (int, float)](left: T | None, right: T | None) -> T | None:
    return left + right if left is not None and right is not None else None


def _merge_offer_advertising(left: FormatMetrics, right: FormatMetrics) -> FormatMetrics:
    return {
        "spend": left["spend"] + right["spend"],
        "impressions": left["impressions"] + right["impressions"],
        "clicks": left["clicks"] + right["clicks"],
        "ordered": _sum_if_known(left["ordered"], right["ordered"]),
        "attributed_amount": _sum_if_known(left["attributed_amount"], right["attributed_amount"]),
        "attributed_delivered": _sum_if_known(left["attributed_delivered"], right["attributed_delivered"]),
        "delivered": _sum_if_known(left["delivered"], right["delivered"]),
        "delivered_amount": _sum_if_known(left["delivered_amount"], right["delivered_amount"]),
        "title": left["title"] or right["title"],
        "campaigns": list(dict.fromkeys(left["campaigns"] + right["campaigns"])),
    }


def load_advertising(api_key: str, business_id: int, start: date, end: date) -> list[dict]:
    payload: dict[str, int | str] = {
        "businessId": business_id,
        "dateFrom": start.isoformat(),
        "dateTo": end.isoformat(),
    }
    boost = load_report(api_key, "boost-consolidated", payload, "business_boost_consolidated", "shopSku")
    shows = load_report(
        api_key,
        "shows-boost",
        {**payload, "attributionType": "CLICKS"},
        "business_shows_boost_consolidated_offers",
        "offerId",
    )
    grouped: dict[str, dict[str, FormatMetrics]] = defaultdict(dict)
    for kind, rows, identifier in (
        (SALES, boost, "shopSku"),
        (IMPRESSIONS, shows, "offerId"),
    ):
        for index, row in enumerate(rows, start=1):
            article = str(row.get(identifier) or "").strip()
            try:
                if not article:
                    raise ValueError("Отсутствует SKU")
                item = _offer_advertising_metrics(row, kind)
                previous = grouped[article].get(kind)
                grouped[article][kind] = (
                    item if previous is None else _merge_offer_advertising(previous, item)
                )
            except (KeyError, ValueError) as error:
                raise ValueError(f"Отчёт ЯМ {kind} за {start} — {end}, строка {index}: {error}") from error
    return [
        {
            "article": article,
            **formats,
            "spend": round(sum(item["spend"] for item in formats.values()), 2),
            "impressions": sum(item["impressions"] for item in formats.values()),
            "clicks": sum(item["clicks"] for item in formats.values()),
        }
        for article, formats in grouped.items()
    ]


def load_shelves(api_key: str, business_id: int, start: date, end: date) -> list[dict]:
    rows = load_report(
        api_key,
        "shelf-statistics",
        {
            "businessId": business_id,
            "dateFrom": start.isoformat(),
            "dateTo": end.isoformat(),
            "attributionType": "CLICKS",
        },
        "shelfs_statistics_summary",
        "incutId",
        strict_rows=True,
    )
    return [
        {
            "article": str(row["incutId"]),
            "day": date.fromisoformat(str(row["date"])).isoformat(),
            "title": str(row.get("title") or row["incutId"]),
            "spend": _optional_advertising_number(row, "realCost"),
            "impressions": _optional_advertising_count(row, "impressions"),
            "clicks": _optional_advertising_count(row, "clicks"),
            "ordered": _optional_advertising_count(row, "ordered"),
            "attributed_amount": _optional_advertising_number(row, "orderedAmount"),
        }
        for row in rows
    ]


def refresh_shelves(store: str, api_key: str, business_id: int, start: date, end: date) -> None:
    loaded = repository.loaded_day_times(store, SHELF_SOURCE, start.isoformat(), end.isoformat())
    now = datetime.now(UTC)
    if len(loaded) == (end - start).days + 1 and all(
        now - datetime.fromisoformat(updated) < timedelta(hours=4) for updated in loaded.values()
    ):
        return
    try:
        rows = load_shelves(api_key, business_id, start, end)
        repository.save_daily(store, SHELF_SOURCE, rows, start.isoformat(), end.isoformat(), now.isoformat())
    except (api.YandexApiError, OSError, KeyError, ValueError, RuntimeError, zipfile.BadZipFile) as error:
        repository.record_error(store, SHELF_SOURCE, str(error)[:700], now.isoformat())


def load_orders(store_slug: str, api_key: str, business_id: int, start: date, end: date) -> list[dict]:
    orders = api.get_business_orders(
        api_key, business_id, start.isoformat(), (end + timedelta(days=1)).isoformat()
    )
    supported = []
    for order in orders:
        program = str(order.get("programType") or "").strip().upper()
        if not program:
            raise ValueError("В заказе ЯМ отсутствует схема работы")
        if program in YANDEX_ORDERS.programs:
            created = order.get("creationDate") or order.get("createdAt")
            if not created or not (order.get("orderId") or order.get("id")):
                raise ValueError("В заказе ЯМ отсутствует дата или идентификатор")
            datetime.fromisoformat(str(created).replace("Z", "+00:00"))
            items = order.get("items")
            if not isinstance(items, list) or not items:
                raise ValueError("В заказе ЯМ отсутствует состав товаров")
            normalized_items = []
            for product in items:
                quantity = product.get("count")
                if (
                    not (product.get("offerId") or product.get("shopSku"))
                    or type(quantity) is not int
                    or quantity < 0
                ):
                    raise ValueError("Некорректный товар заказа ЯМ")
                statuses = product.get("itemStatuses") or []
                if not isinstance(statuses, list) or any(
                    not isinstance(status, dict)
                    or not status.get("status")
                    or type(status.get("count")) is not int
                    or status["count"] < 0
                    for status in statuses
                ):
                    raise ValueError("Некорректные статусы единиц товара ЯМ")
                quantity = max(quantity, sum(status["count"] for status in statuses))
                if quantity:
                    normalized_items.append({**product, "count": quantity})
            if normalized_items:
                supported.append({**order, "programType": program, "items": normalized_items})
    lines = order_normalizer.normalize(store_slug, supported)
    unique_lines = {(line["order_key"], line["line_key"]): line for line in lines}
    if len(unique_lines) != len(lines):
        raise ValueError("Повтор строки заказа ЯМ")
    grouped = defaultdict(
        lambda: dict.fromkeys(
            ("orders_count", "orders_amount", "cancel_count", "cancel_amount", "sold_count"), 0
        )
    )
    for line in unique_lines.values():
        if not 0 <= line["cancelled_quantity"] <= line["quantity"]:
            raise ValueError("Некорректное количество отмен ЯМ")
        day = str(line["ordered_at"])[:10]
        if not start.isoformat() <= day <= end.isoformat():
            continue
        item = grouped[(line["article"], day)]
        scheme = "FBY" if line["scheme"] == "fbo" else "FBS"
        scheme_data = item.setdefault("schemes", {}).setdefault(
            scheme, {"orders_count": 0, "orders_amount": 0, "cancel_count": 0}
        )
        scheme_data["orders_count"] += line["quantity"]
        scheme_data["orders_amount"] += line["order_amount"]
        scheme_data["cancel_count"] += line["cancelled_quantity"]
        for field, source in (
            ("orders_count", "quantity"),
            ("orders_amount", "order_amount"),
            ("cancel_count", "cancelled_quantity"),
            ("cancel_amount", "cancelled_amount"),
            ("sold_count", "sold_quantity"),
        ):
            item[field] += line[source]
    return [
        {
            "article": article,
            "day": day,
            "amount_basis": "with_subsidy",
            "orders_scope": YANDEX_ORDERS.scope,
            **values,
        }
        for (article, day), values in grouped.items()
    ]


def load_buyout(api_key: str, business_id: int, start: date, end: date) -> list[dict]:
    """Use creation-date cohorts, including returns in WB's cancellation denominator."""
    rows = load_report(
        api_key,
        "shows-sales",
        {
            "businessId": business_id,
            "dateFrom": start.isoformat(),
            "dateTo": end.isoformat(),
            "grouping": "OFFERS",
        },
        "sales_funnel_report",
        "offerId",
    )
    grouped = defaultdict(lambda: {"buyout_count": 0, "cancel_count": 0, "return_count": 0})
    for row in rows:
        article = str(row["offerId"] or "").strip()
        if not article:
            raise ValueError("В отчёте выкупа ЯМ отсутствует SKU")
        for field, column in (
            ("buyout_count", "orderItemsDeliveredFromOrderedCount"),
            ("cancel_count", "orderItemsCanceledByCreatedAtCount"),
            ("return_count", "orderItemsReturnedByCreatedAtCount"),
        ):
            value = row[column]
            count = _number(0 if value is None else value)
            if not count.is_integer():
                raise ValueError("В отчёте выкупа ЯМ нецелое количество товаров")
            grouped[article][field] += int(count)
    result = []
    for article, values in grouped.items():
        denominator = sum(values.values())
        result.append(
            {
                "article": article,
                **values,
                "buyout_percent": round(values["buyout_count"] / denominator * 100, 2)
                if denominator
                else 0.0,
            }
        )
    return result


def advertising_refresh_days(loaded: dict[str, str], today: date, now: datetime) -> list[str]:
    """Refresh today first; historical attribution stays revisitable without reloading a week every 15 min."""
    days = []
    for age in range(8):
        day = (today - timedelta(days=age)).isoformat()
        ttl = SYNC_INTERVAL_SECONDS["advertising"] if age == 0 else 3600 if age == 1 else 86400
        try:
            updated = datetime.fromisoformat(loaded.get(day, ""))
            if updated.tzinfo is None:
                updated = updated.replace(tzinfo=UTC)
            if 0 <= (now - updated).total_seconds() < ttl:
                continue
        except (TypeError, ValueError):
            pass
        days.append(day)
    return days


def sync_store(
    store_slug: str, source: str, today: date | None = None, *, previous_day: bool = False
) -> dict:
    if store_slug not in STORES or source not in SOURCES:
        raise ValueError("Неизвестный кабинет или источник юнит-экономики ЯМ")
    with _STORE_LOCKS[(store_slug, source)]:
        return _sync_store(store_slug, source, today, previous_day=previous_day)


def _sync_store(
    store_slug: str, source: str, today: date | None = None, *, previous_day: bool = False
) -> dict:
    """Refresh exactly one source without requesting or changing the other snapshots.

    Seed the oldest completed day once, so a first installation can display a full week."""
    if store_slug not in STORES:
        raise ValueError("Неизвестный кабинет")
    if source not in SOURCES:
        raise ValueError("Неизвестный источник юнит-экономики ЯМ")
    if not tokens.has_credentials(store_slug):
        return {"ok": False, "status": "not_configured"}
    today = today or datetime.now(MOSCOW_TIMEZONE).date()
    now = datetime.now(UTC).isoformat()
    try:
        api_key = tokens.get_api_key(store_slug)
        business_id = resolve_business_id(store_slug, api_key)
        if source == "orders":
            start, end = today - timedelta(days=RECENT_ORDER_DAYS - 1), today
            if previous_day:
                start = end = today - timedelta(days=1)
            rows = load_orders(store_slug, api_key, business_id, start, end)
        elif source == "reputation":
            start = end = today
            rows = load_reputation(api_key, business_id)
        elif source == "buyout":
            days = max(1, min(int(repository.get_buyout_settings(store_slug)["buyout_period_days"]), 29))
            end = today - timedelta(days=1)
            start = end - timedelta(days=days - 1)
            rows = load_buyout(api_key, business_id, start, end)
        else:
            start, end = today - timedelta(days=7), today
            loaded = repository.loaded_day_times(
                store_slug, BREAKDOWN_SOURCE, start.isoformat(), end.isoformat()
            )
            refresh_days = advertising_refresh_days(loaded, today, datetime.now(UTC))
            for day in refresh_days:
                current = date.fromisoformat(day)
                daily = [
                    {**row, "day": day} for row in load_advertising(api_key, business_id, current, current)
                ]
                repository.save_advertising_day(store_slug, daily, day, datetime.now(UTC).isoformat())
            rows, _ = repository.get_history(store_slug, source, start.isoformat(), end.isoformat())
        repository.save_snapshot(
            store_slug, source, rows, start.isoformat(), end.isoformat(), datetime.now(UTC).isoformat()
        )
        result = {"ok": True, "source": source, "rows": len(rows)}
        if source == "orders" and not previous_day:
            # Repair one saved historical week per run. Normal polling stays at
            # seven days; failed downloads never replace historical rows.
            window = repository.orders_subsidy_backfill_window(store_slug, today)
            if window:
                first, last = window
                historical = load_orders(store_slug, api_key, business_id, first, last)
                repository.save_daily(
                    store_slug,
                    "orders",
                    historical,
                    first.isoformat(),
                    last.isoformat(),
                    datetime.now(UTC).isoformat(),
                )
                result["subsidy_backfill"] = [first.isoformat(), last.isoformat()]
        if source == "advertising":
            result.update(refreshed_days=refresh_days, cached_days=8 - len(refresh_days))
            refresh_shelves(store_slug, api_key, business_id, start, end)
        return result
    except Exception as error:
        message = str(error)[:700]
        repository.record_error(store_slug, source, message, now)
        logger.warning("Юнит-экономика ЯМ %s/%s: %s", store_slug, source, message)
        return {"ok": False, "source": source, "error": message}


def sync_all(source: str, store_slugs: tuple[str, ...] | None = None) -> dict:
    if source not in SOURCES:
        raise ValueError("Неизвестный источник юнит-экономики ЯМ")
    stores = [
        slug
        for slug in (tuple(STORES) if store_slugs is None else store_slugs)
        if tokens.has_credentials(slug)
    ]
    with ThreadPoolExecutor(max_workers=max(1, min(len(stores), 6))) as executor:
        return dict(zip(stores, executor.map(lambda slug: sync_store(slug, source), stores), strict=True))


def sync_previous_day_all(store_slugs: tuple[str, ...] | None = None) -> dict:
    stores = [
        slug
        for slug in (tuple(STORES) if store_slugs is None else store_slugs)
        if tokens.has_credentials(slug)
    ]
    with ThreadPoolExecutor(max_workers=max(1, min(len(stores), 6))) as executor:
        return dict(
            zip(
                stores,
                executor.map(lambda slug: sync_store(slug, "orders", previous_day=True), stores),
                strict=True,
            )
        )
