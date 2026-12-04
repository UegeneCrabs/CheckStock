import http.client
import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime

from app.config import settings
from app.core.barcodes import ordered_barcodes, preferred_barcode
from app.core.logging_config import tagged_logger
from app.dto.yandex_stock import YandexWarehouseQuantities

logger = tagged_logger(__name__, "yandex", "api")

BASE_URL = "https://api.partner.market.yandex.ru"
REQUEST_TIMEOUT = settings.yandex_request_timeout_seconds

MAX_ATTEMPTS = settings.yandex_request_attempts
RETRY_BACKOFF_SECONDS = settings.yandex_retry_backoff_seconds


PAGE_SIZE = 200


SCHEME_FBY = "fby"
SCHEME_FBS = "fbs"
SCHEME_DBS = "dbs"
SCHEME_EXPRESS = "express"


CAMPAIGN_SCHEMES = {
    "FBY": SCHEME_FBY,
    "FBS": SCHEME_FBS,
    "DBS": SCHEME_DBS,
    "EXPRESS": SCHEME_EXPRESS,
}


AVAILABLE_STOCK_TYPE = "AVAILABLE"
FIT_STOCK_TYPE = "FIT"
FREEZE_STOCK_TYPE = "FREEZE"

_FRIENDLY_BY_STATUS = {
    400: "неверный запрос к Яндекс Маркету (400)",
    401: "Маркет не принял ключ (401) — проверьте Api-Key",
    403: "нет доступа (403) — у ключа не хватает прав или он отозван",
    404: "метод Маркета не найден (404) — возможно, изменилась версия API",
    420: "превышено ограничение на обращения (420) — сработал лимит запросов",
    500: "внутренняя ошибка на стороне Маркета (500)",
    502: "Маркет недоступен (502)",
    503: "Маркет недоступен (503)",
    504: "Маркет не ответил вовремя (504)",
}


class YandexApiError(Exception):
    def __init__(
        self,
        status: int | None,
        detail: str = "",
        *,
        retry_at: datetime | None = None,
        retryable: bool = False,
    ):
        self.status = status
        self.detail = detail
        self.retry_at = retry_at
        self.retryable = retryable or status in (420, 429) or (status is not None and 500 <= status < 600)
        super().__init__(self.friendly)

    @property
    def friendly(self) -> str:
        if self.status == 403 and "API_DISABLED:" in self.detail:
            return f"API кампании отключён в Яндекс Маркете ({self.detail})"
        base = _FRIENDLY_BY_STATUS.get(self.status)
        if base:
            return f"{base} ({self.detail})" if self.detail else base
        if self.status:
            return f"Маркет вернул ошибку {self.status}: {self.detail or 'без описания'}"
        return self.detail or "неизвестная ошибка при обращении к Яндекс Маркету"


def _retry_at(headers) -> datetime | None:
    """Honor the server's resource window and Retry-After, without exposing credentials."""
    now = datetime.now(UTC)
    deadlines = []
    for name in ("X-RateLimit-Resource-Until", "Retry-After"):
        value = (headers or {}).get(name)
        if not value:
            continue
        try:
            if name == "Retry-After" and str(value).strip().isdigit():
                deadline = now + timedelta(seconds=int(value))
            else:
                deadline = parsedate_to_datetime(value)
                deadline = (
                    deadline.replace(tzinfo=UTC) if deadline.tzinfo is None else deadline.astimezone(UTC)
                )
            if deadline > now:
                deadlines.append(deadline)
        except (TypeError, ValueError, OverflowError):
            continue
    return max(deadlines) if deadlines else None


def _parse_error_body(raw: str) -> str:

    try:
        data = json.loads(raw)
    except ValueError:
        return raw[:200]

    if not isinstance(data, dict):
        return raw[:200]

    errors = data.get("errors")
    if isinstance(errors, list) and errors:
        parts = []
        for item in errors[:3]:
            if isinstance(item, dict):
                code = str(item.get("code") or "").strip()
                message = str(item.get("message") or "").strip()
                parts.append(f"{code}: {message}" if code and message else (message or code))
        if parts:
            return "; ".join(p for p in parts if p)

    return str(data.get("message") or raw[:200])


def _request(
    path: str, api_key: str, payload: dict | None = None, params: dict | None = None, method: str = "POST"
) -> dict:

    url = BASE_URL + path
    if params:
        url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, "")})

    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    last_error: YandexApiError | None = None
    # A timed-out generation may already have consumed the quota. Only the
    # report loader can retry it, under the shared business lock and deadline.
    report_generation = path.startswith("/v2/reports/") and path.endswith("/generate")
    max_attempts = 1 if report_generation else MAX_ATTEMPTS

    for attempt in range(1, max_attempts + 1):
        request = urllib.request.Request(
            url,
            data=body,
            method=method,
            headers={
                "Api-Key": api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
                raw = response.read().decode("utf-8")
            try:
                data = json.loads(raw)
            except ValueError as e:
                raise YandexApiError(None, f"Маркет вернул не-JSON ответ: {e}") from e

            if isinstance(data, dict) and data.get("status") == "ERROR":
                raise YandexApiError(None, _parse_error_body(raw))

            result = data.get("result") if isinstance(data, dict) else None
            return result if isinstance(result, dict) else (data if isinstance(data, dict) else {})

        except urllib.error.HTTPError as e:
            detail = _parse_error_body(e.read().decode("utf-8", errors="replace"))
            last_error = YandexApiError(e.code, detail, retry_at=_retry_at(e.headers))

            if e.code in (420, 429) or 500 <= e.code < 600:
                if attempt < max_attempts:
                    pause = RETRY_BACKOFF_SECONDS * attempt
                    logger.warning("Яндекс %s: %s, повтор через %s с", path, last_error.friendly, pause)
                    time.sleep(pause)
                    continue
            raise last_error from e

        except (TimeoutError, ConnectionError, urllib.error.URLError, http.client.IncompleteRead) as e:
            reason = e.reason if isinstance(e, urllib.error.URLError) else e
            if isinstance(reason, (socket.timeout, TimeoutError)):
                detail = "Маркет не ответил за отведённое время"
            elif isinstance(reason, (ConnectionError, http.client.IncompleteRead)):
                detail = "Соединение с Яндекс Маркетом прервано при получении ответа"
            else:
                detail = f"Сетевая ошибка при обращении к Яндекс Маркету: {reason}"
            last_error = YandexApiError(None, detail, retryable=True)
            if attempt < max_attempts:
                pause = RETRY_BACKOFF_SECONDS * attempt
                logger.warning(
                    "Яндекс %s: %s, повтор %s/%s через %s с",
                    path,
                    detail,
                    attempt + 1,
                    max_attempts,
                    pause,
                )
                time.sleep(pause)
                continue
            raise last_error from e

    raise last_error or YandexApiError(None, "не удалось выполнить запрос к Маркету")


def request(
    path: str, api_key: str, payload: dict | None = None, params: dict | None = None, method: str = "POST"
) -> dict:
    return _request(path, api_key, payload, params, method)


def _next_page_token(data: dict, seen: set[str]) -> str:
    token = str((data.get("paging") or {}).get("nextPageToken") or "").strip()
    if token:
        if token in seen:
            raise YandexApiError(None, "Яндекс повторил страницу выгрузки; данные не обновлены")
        seen.add(token)
    return token


def get_campaigns(api_key: str) -> list[dict]:

    campaigns: list[dict] = []
    page_token = ""
    seen_page_tokens: set[str] = set()

    while True:
        params: dict[str, int | str] = {"limit": 100}
        if page_token:
            params["pageToken"] = page_token

        data = _request("/v2/campaigns", api_key, params=params, method="GET")
        chunk = data.get("campaigns") or []
        campaigns.extend(chunk)

        page_token = _next_page_token(data, seen_page_tokens)
        if not page_token:
            return campaigns


def normalize_campaign(row: dict) -> dict:

    business = row.get("business") or {}
    placement = str(row.get("placementType") or "").upper()
    return {
        "campaign_id": row.get("id"),
        "business_id": business.get("id") or row.get("businessId"),
        "business_name": business.get("name") or "",
        "domain": row.get("domain") or "",
        "placement": placement,
        "scheme": CAMPAIGN_SCHEMES.get(placement, placement.lower()),
    }


def get_business_orders(api_key: str, business_id: int, date_from: str, date_to: str) -> list[dict]:

    orders: list[dict] = []
    page_token = ""
    seen_page_tokens: set[str] = set()
    seen_orders: set[str] = set()

    while True:
        data = _request(
            f"/v1/businesses/{business_id}/orders",
            api_key,
            payload={
                "dates": {
                    "creationDateFrom": date_from,
                    "creationDateTo": date_to,
                },
                "fake": False,
                "sourcePlatforms": ["MARKET"],
            },
            params={"limit": 50, "pageToken": page_token},
        )
        page = data.get("orders")
        if not isinstance(page, list) or any(not isinstance(row, dict) for row in page):
            raise YandexApiError(None, "Яндекс не вернул список заказов")
        for row in page:
            order_id = str(row.get("orderId") or row.get("id") or "")
            if not order_id or order_id in seen_orders:
                raise YandexApiError(None, "Яндекс вернул заказ без идентификатора или повторил заказ")
            seen_orders.add(order_id)
        orders.extend(page)

        paging = data.get("paging") or {}
        if not isinstance(paging, dict):
            raise YandexApiError(None, "Яндекс вернул некорректную пагинацию заказов")
        page_token = _next_page_token({"paging": paging}, seen_page_tokens)
        if not page_token:
            return orders
        if not page:
            raise YandexApiError(None, "Яндекс вернул пустую промежуточную страницу заказов")

        if len(orders) > 500_000:
            raise YandexApiError(None, "Превышен предел обхода заказов Яндекса; выгрузка неполна")


def _transit_pages(path: str, api_key: str, key: str, *, payload=None, params=None) -> list[dict]:
    """Read the complete current selection; never return a truncated snapshot."""
    result = []
    page_token = ""
    seen_tokens: set[str] = set()
    seen_ids: set[tuple] = set()
    while True:
        data = _request(
            path,
            api_key,
            method="GET" if payload is None else "POST",
            payload=payload,
            params={**(params or {}), "limit": 50, "pageToken": page_token},
        )
        page = data.get(key)
        if not isinstance(page, list) or any(not isinstance(row, dict) for row in page):
            raise YandexApiError(None, f"Яндекс не вернул список {key} для FBO")
        for row in page:
            identity = (
                (row.get("orderId"), row.get("id"))
                if key == "returns"
                else (row.get("orderId") or row.get("id"),)
            )
            if not all(identity) or identity in seen_ids:
                raise YandexApiError(None, "Яндекс повторил запись или не вернул её идентификатор")
            seen_ids.add(identity)
        result.extend(page)
        if not isinstance(data.get("paging", {}), dict):
            raise YandexApiError(None, "Некорректная пагинация FBO Яндекса")
        page_token = _next_page_token(data, seen_tokens)
        if not page_token:
            return result
        if not page or len(result) > 500_000:
            raise YandexApiError(None, "Неполная выборка FBO Яндекса")


def get_fby_delivery_orders(api_key: str, business_id: int, campaign_ids: list[int]) -> list[dict]:
    """Recent live orders plus still-active older orders, refreshed by ID."""
    path = f"/v1/businesses/{business_id}/orders"
    orders = {}
    for start in range(0, len(campaign_ids), 50):
        page = _transit_pages(
            path,
            api_key,
            "orders",
            payload={
                "campaignIds": campaign_ids[start : start + 50],
                "programTypes": ["FBY"],
                "statuses": ["DELIVERY", "PICKUP"],
                "fake": False,
                "sourcePlatforms": ["MARKET"],
            },
        )
        orders.update({int(row["orderId"]): row for row in page})
    # The live list defaults to the last 30 days. The stats selection has no date
    # restriction; only use its IDs, since its statuses can lag behind the live API.
    older_ids = set()
    for campaign_id in campaign_ids:
        rows = _transit_pages(
            f"/v2/campaigns/{campaign_id}/stats/orders",
            api_key,
            "orders",
            payload={"statuses": ["DELIVERY", "PICKUP"]},
        )
        older_ids.update(int(row["id"]) for row in rows if not row.get("fake"))
    older_ids = sorted(older_ids - orders.keys())
    for start in range(0, len(older_ids), 50):
        chunk = older_ids[start : start + 50]
        rows = _transit_pages(path, api_key, "orders", payload={"orderIds": chunk})
        if {int(row["orderId"]) for row in rows} != set(chunk):
            raise YandexApiError(None, "Яндекс не подтвердил текущий статус всех FBY-заказов")
        orders.update({int(row["orderId"]): row for row in rows})
    return list(orders.values())


def get_fby_customer_returns(api_key: str, campaign_id: int) -> list[dict]:
    return _transit_pages(
        f"/v2/campaigns/{campaign_id}/returns",
        api_key,
        "returns",
        params={"shipmentStatuses": "RECEIVED,IN_TRANSIT"},
    )


def get_fulfillment_warehouses(api_key: str) -> list[dict]:

    data = _request("/v2/warehouses", api_key, method="GET")
    return data.get("warehouses") or []


def get_catalog(api_key: str, business_id: int, *, archived: bool = False) -> list[dict]:

    items: list[dict] = []
    page_token = ""
    seen_page_tokens: set[str] = set()

    while True:
        data = _request(
            f"/v2/businesses/{business_id}/offer-mappings",
            api_key,
            payload={"archived": archived},
            params={"limit": PAGE_SIZE, "pageToken": page_token},
        )
        chunk = data.get("offerMappings") or []
        items.extend(chunk)

        page_token = _next_page_token(data, seen_page_tokens)
        if not page_token:
            return items

        if len(items) > 200_000:
            raise YandexApiError(None, "Каталог Яндекса превышает лимит выгрузки; данные не обновлены")


def normalize_catalog_item(row: dict) -> dict:

    offer = row.get("offer") or {}
    mapping = row.get("mapping") or {}

    barcodes = ordered_barcodes(offer.get("barcodes") or [])
    image_url = ""
    for picture in offer.get("pictures") or []:
        candidate = (
            picture
            if isinstance(picture, str)
            else (picture.get("url", "") if isinstance(picture, dict) else "")
        )
        candidate = str(candidate or "").strip()
        if candidate.startswith(("https://", "http://")):
            image_url = candidate
            break

    return {
        "article": str(offer.get("offerId") or "").strip(),
        "name": str(offer.get("name") or "").strip(),
        "barcode": preferred_barcode(barcodes),
        "image_url": image_url,
        "barcodes": barcodes,
        "market_sku": mapping.get("marketSku"),
        "market_model_id": mapping.get("marketModelId"),
        "archived": bool(offer.get("archived")),
        "updated_at": str(offer.get("updatedAt") or "").strip(),
    }


def get_stocks(api_key: str, campaign_id: int, archived: bool = False) -> list[dict]:

    rows: list[dict] = []
    page_token = ""
    seen_page_tokens: set[str] = set()

    while True:
        data = _request(
            f"/v2/campaigns/{campaign_id}/offers/stocks",
            api_key,
            payload={"archived": archived},
            params={"limit": PAGE_SIZE, "pageToken": page_token},
        )

        warehouses = data.get("warehouses") or []
        for warehouse in warehouses:
            warehouse_id = warehouse.get("warehouseId")
            for offer in warehouse.get("offers") or []:
                rows.append(
                    {
                        "article": str(offer.get("offerId") or "").strip(),
                        "warehouse_id": warehouse_id,
                        "stocks": offer.get("stocks") or [],
                        "updated_at": offer.get("updatedAt") or "",
                    }
                )

        page_token = _next_page_token(data, seen_page_tokens)
        if not page_token:
            return rows

        if len(rows) > 500_000:
            raise YandexApiError(None, "Остатки Яндекса превышают лимит выгрузки; данные не обновлены")


def available_quantity(stocks: list[dict]) -> int:
    return warehouse_stock_quantities(stocks).available_for_order or 0


def stock_by_type(stocks: list[dict]) -> dict[str, int]:

    result: dict[str, int] = {}
    for stock in stocks:
        key = str(stock.get("type") or "?").upper()
        try:
            result[key] = result.get(key, 0) + max(int(stock["count"]), 0)
        except (KeyError, TypeError, ValueError):
            continue
    return result


def good_stock_quantity(stocks: list[dict]) -> int:
    return warehouse_stock_quantities(stocks).on_hand


def warehouse_stock_quantities(stocks: list[dict]) -> YandexWarehouseQuantities:
    quantities = stock_by_type(stocks)
    fit = quantities.get(FIT_STOCK_TYPE)
    available = quantities.get(AVAILABLE_STOCK_TYPE)
    reserved = quantities.get(FREEZE_STOCK_TYPE)
    if available is None and fit is not None and reserved is not None:
        available = max(fit - reserved, 0)
    if available is None and fit == 0:
        available = 0
    if reserved is None and fit is not None and fit == available:
        reserved = 0
    return YandexWarehouseQuantities(
        on_hand=fit if fit is not None else (available or 0) + (reserved or 0),
        available_for_order=available,
        reserved=reserved,
    )
