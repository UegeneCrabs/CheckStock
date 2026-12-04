import argparse
import asyncio
import gzip
from collections import Counter
from collections.abc import Mapping
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from time import monotonic
from typing import NamedTuple

import httpx
from pydantic import Field, JsonValue, StrictBool, StrictInt, TypeAdapter

from app.config import settings
from app.core.constants import OZON_CABINET, OZON_LOGISTICS, OZON_ORDERS, OZON_UNIFIED_BUYOUT, TIME
from app.core.stores import STORES
from app.dto.common import DtoModel
from app.dto.ozon_logistics import ReturnsFilter, ReturnsRequest
from app.dto.ozon_orders import OzonPayload, OzonPosting
from app.infrastructure.async_http import AsyncHttp, store_context
from app.ozon.api import OzonApiError
from app.ozon.async_api import AsyncSellerApi
from app.ozon.async_categories import AsyncCategoryReader
from app.ozon.tokens import get_order_credentials, has_credentials

POSTING_DETAILS = TypeAdapter(dict[str, JsonValue])
WEEK = timedelta(days=7)


class CapturedOrder(NamedTuple):
    posting: str
    sku: str
    article: str
    day: date
    quantity: int
    status: str
    cancelled_after_ship: bool | None
    acceptance_present: bool
    partial_cancellations: tuple[JsonValue, ...]


class CapturedReturn(NamedTuple):
    id: int
    source_id: int | None
    posting: str
    scheme: str | None
    kind: str | None
    sku: int | str | None
    article: str | None
    quantity: int | None
    occurred_at: str | None


class CapturedCategory(NamedTuple):
    article: str
    category_id: int | str
    name: str


class OrdersCapture(DtoModel):
    start: date
    end: date
    rows: int
    lines: tuple[CapturedOrder, ...]
    issues: dict[str, int]
    observed_at: datetime


class ReturnsCapture(DtoModel):
    rows: tuple[CapturedReturn, ...]
    visited: int
    observed_at: datetime


class CategoriesCapture(DtoModel):
    requested: int
    rows: tuple[CapturedCategory, ...]
    observed_at: datetime


class ReturnItem(OzonPayload):
    sku: int | str | None = None
    offer_id: str | None = None
    quantity: int | None = None


class ReturnDates(OzonPayload):
    return_date: str | None = None


class ReturnRow(OzonPayload):
    id: StrictInt
    source_id: int | None = None
    posting_number: str
    scheme: str | None = Field(default=None, validation_alias="schema")
    type: str | None = None
    product: ReturnItem | None = None
    logistic: ReturnDates | None = None


class ReturnPage(OzonPayload):
    returns: tuple[ReturnRow, ...]
    has_next: StrictBool


class PacedHttp(AsyncHttp):
    next_request: float = 0.0

    async def request(
        self,
        method: str,
        url: str,
        *,
        attempts: int,
        backoff: float,
        headers: Mapping[str, str] | None = None,
        params: Mapping[str, str | int] | None = None,
        json: object = None,
    ) -> httpx.Response:
        await asyncio.sleep(max(0, self.next_request - monotonic()))
        interval = max(settings.ozon_logistics_request_interval_seconds, OZON_UNIFIED_BUYOUT.capture_interval)
        self.next_request = monotonic() + interval
        return await super().request(
            method, url, attempts=attempts, backoff=backoff, headers=headers, params=params, json=json
        )


class BuyoutCaptureClient(AsyncSellerApi):
    async def capture_returns(self, selected: set[str]) -> ReturnsCapture:
        rows = []
        seen: set[int] = set()
        cursor = 0
        while True:
            response = await self._response(
                OZON_LOGISTICS.returns_path,
                ReturnsRequest(filter=ReturnsFilter(return_schema=None), last_id=cursor),
            )
            page = ReturnPage.model_validate_json(response.content)
            for item in page.returns:
                if item.id in seen:
                    raise ValueError("Repeated Ozon return")
                seen.add(item.id)
                if item.posting_number in selected:
                    product = item.product or ReturnItem()
                    rows.append(
                        CapturedReturn(
                            item.id,
                            item.source_id,
                            item.posting_number,
                            item.scheme,
                            item.type,
                            product.sku,
                            product.offer_id,
                            product.quantity,
                            item.logistic.return_date if item.logistic else None,
                        )
                    )
            if len(seen) > OZON_LOGISTICS.max_returns:
                raise ValueError("Ozon returns traversal limit exceeded")
            if not page.has_next:
                return ReturnsCapture(rows=tuple(rows), visited=len(seen), observed_at=datetime.now(UTC))
            if not page.returns or page.returns[-1].id <= cursor:
                raise ValueError("Incomplete Ozon returns pagination")
            cursor = page.returns[-1].id


def read_capture[T: DtoModel](path: Path, model: type[T]) -> T:
    with gzip.open(path, "rb") as source:
        return model.model_validate_json(source.read())


def write_capture(path: Path, model: DtoModel) -> None:
    temporary = path.with_suffix(".tmp")
    with gzip.open(temporary, "wt", encoding="utf-8") as output:
        output.write(model.model_dump_json())
    temporary.replace(path)


def _bound(day: date, inclusive_end: bool = False) -> str:
    moment = datetime.combine(day, time.min, tzinfo=TIME.moscow_timezone)
    if inclusive_end:
        moment -= timedelta(microseconds=1)
    return moment.astimezone(UTC).isoformat()


def _project_orders(
    postings: tuple[OzonPosting, ...], start: date, day: date
) -> tuple[tuple[CapturedOrder, ...], dict[str, int]]:
    lines = []
    issues: Counter[str] = Counter()
    for posting in postings:
        if posting.in_process_at is None:
            issues["missing_cohort_date"] += 1
            continue
        ordered = posting.in_process_at.astimezone(TIME.moscow_timezone).date()
        if not start <= ordered < day:
            continue
        raw = POSTING_DETAILS.validate_json(posting.raw_json)
        cancellation = raw.get("cancellation")
        marker = cancellation.get("cancelled_after_ship") if isinstance(cancellation, dict) else None
        marker = marker if type(marker) is bool else None
        center = raw.get("received_at_sorting_center")
        try:
            acceptance = (
                isinstance(center, str)
                and not center.startswith(("0001-", "1970-"))
                and datetime.fromisoformat(center).utcoffset() is not None
            )
        except ValueError:
            acceptance = False
        products = posting.products or posting.items or ()
        payload = raw.get("products") or raw.get("items")
        if not products or not isinstance(payload, list) or len(payload) != len(products):
            issues["missing_products"] += 1
            continue
        for product, raw_product in zip(products, payload, strict=True):
            key = product.sku or product.product_id or product.offer_id
            if not key or not posting.posting_number or not isinstance(raw_product, dict):
                issues["missing_line_key"] += 1
                continue
            partial = tuple(
                raw_product[name]
                for name in ("cancelled_quantity", "quantity_cancelled", "canceled_quantity")
                if name in raw_product
            )
            lines.append(
                CapturedOrder(
                    posting.posting_number,
                    key,
                    product.offer_id,
                    ordered,
                    product.quantity,
                    posting.status,
                    marker,
                    acceptance,
                    partial,
                )
            )
    return tuple(lines), dict(issues)


async def _capture_store(client: httpx.AsyncClient, store: str, day: date, target: Path) -> bool:
    if not has_credentials(store):
        print(f"{store}: credentials missing", flush=True)
        return False
    store_context.set(store)
    credentials = get_order_credentials(store)
    http = PacedHttp(client)
    seller = BuyoutCaptureClient(http, credentials)
    start = day - timedelta(days=OZON_CABINET.max_period_days)
    selected: set[str] = set()
    articles: set[str] = set()
    observed: datetime | None = None
    try:
        for scheme in OZON_ORDERS.schemes:
            opening = start - WEEK
            while opening < day:
                closing = min(opening + WEEK, day)
                path = target / f"{store}-{scheme.value}-{opening}.json.gz"
                if path.exists():
                    chunk = read_capture(path, OrdersCapture)
                    if (chunk.start, chunk.end) != (opening, closing):
                        raise ValueError("Existing order capture uses a different period")
                else:
                    postings = await seller.postings(scheme, _bound(opening), _bound(closing, True))
                    lines, issues = _project_orders(postings, start, day)
                    chunk = OrdersCapture(
                        start=opening,
                        end=closing,
                        rows=len(postings),
                        lines=lines,
                        issues=issues,
                        observed_at=datetime.now(UTC),
                    )
                    write_capture(path, chunk)
                observed = max(observed or chunk.observed_at, chunk.observed_at)
                selected.update(row.posting for row in chunk.lines)
                articles.update(row.article for row in chunk.lines if row.article)
                opening = closing
        assert observed is not None
        returns_path = target / f"{store}-returns.json.gz"
        if not returns_path.exists() or read_capture(returns_path, ReturnsCapture).observed_at < observed:
            write_capture(returns_path, await seller.capture_returns(selected))
        category_path = target / f"{store}-categories.json.gz"
        if (
            not category_path.exists()
            or read_capture(category_path, CategoriesCapture).observed_at < observed
        ):
            catalog = await AsyncCategoryReader(http).products(
                credentials, tuple(sorted(articles)), refresh=True
            )
            write_capture(
                category_path,
                CategoriesCapture(
                    requested=len(articles),
                    rows=tuple(
                        CapturedCategory(row.article, row.category_id, row.category_name) for row in catalog
                    ),
                    observed_at=datetime.now(UTC),
                ),
            )
    except (OzonApiError, ValueError, OSError, httpx.HTTPError) as error:
        print(f"{store}: capture interrupted ({type(error).__name__})", flush=True)
        return False
    print(f"{store}: capture complete", flush=True)
    return True


async def _capture(stores: list[str], day: date, target: Path) -> bool:
    timeout = httpx.Timeout(settings.ozon_request_timeout_seconds)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        async with asyncio.TaskGroup() as work:
            jobs = [work.create_task(_capture_store(client, store, day, target)) for store in stores]
    return all(job.result() for job in jobs)


def main() -> None:
    parser = argparse.ArgumentParser(description="Собрать диагностическую выборку выкупа из Seller API.")
    parser.add_argument("--day", type=date.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--store", choices=STORES, action="append")
    args = parser.parse_args()
    if args.day > datetime.now(TIME.moscow_timezone).date():
        parser.error("The cohort end must be a closed Moscow day or today")
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = args.output / "capture-day"
    if manifest.exists() and manifest.read_text(encoding="utf-8").strip() != args.day.isoformat():
        parser.error("This output directory belongs to a different cohort end")
    manifest.write_text(args.day.isoformat() + "\n", encoding="utf-8")
    if not asyncio.run(_capture(list(dict.fromkeys(args.store or STORES)), args.day, args.output)):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
