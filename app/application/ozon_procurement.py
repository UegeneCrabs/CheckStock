from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from math import isfinite

from app.application.ports import ProcurementPublisher, ProcurementSource
from app.core.constants import OZON_MARGIN, OZON_PROCUREMENT, JobStatus, ProcurementIssue
from app.core.constants import ProcurementColumn as Column
from app.core.stores import STORES
from app.dto.ozon_procurement import (
    ProcurementError,
    ProcurementItem,
    ProcurementResult,
    ProcurementRow,
    ProcurementTable,
    ProcurementVersion,
)
from app.economics.ozon_price_calculator import discount_percent

_ACCOUNTS = dict(OZON_PROCUREMENT.accounts)
_STORES = {name: slug for slug, name in OZON_PROCUREMENT.accounts}


@dataclass(frozen=True, slots=True, kw_only=True)
class _Issue:
    store: str
    reason: ProcurementIssue
    fields: tuple[Column, ...]
    detail: str = ""

    @property
    def waiting(self) -> bool:
        return self.reason not in (
            ProcurementIssue.EMPTY_STORE,
            ProcurementIssue.CAMPAIGN_ABSENT,
            ProcurementIssue.AD_NOT_REQUIRED,
        )

    def format(self, day: date, count: int) -> str:
        fields = ",".join(self.fields)
        return f"{self.reason} {day} {self.store} {fields} count={count} {self.detail}".rstrip()


class _Summary:
    def __init__(self) -> None:
        self.issues: Counter[_Issue] = Counter()
        self.pending = 0

    def add_product(self, issues: Iterable[_Issue]) -> None:
        unique = set(issues)
        self.pending += any(issue.waiting for issue in unique)
        self.issues.update(unique)

    def format(self, day: date, *, recovered: bool = False) -> str | None:
        if not self.issues:
            return None
        reasons = sorted(issue.format(day, count) for issue, count in self.issues.items())
        count = f"gaps={self.pending}" if recovered else f"products={self.pending}"
        return "; ".join((f"{day} {count}", *reasons))


def _identifier(value: str | None) -> int | None:
    if not value:
        return None
    if (
        not value.isascii()
        or not value.isdecimal()
        or len(value) > OZON_PROCUREMENT.max_id_digits
        or str(int(value)) != value
    ):
        raise ProcurementError(ProcurementIssue.IDENTITY)
    return int(value)


def _number(value: Decimal | None, quantum: Decimal | None = None) -> float | None:
    if value is None:
        return None
    result = float(value.quantize(quantum, ROUND_HALF_UP) if quantum else value)
    if not isfinite(result):
        raise ProcurementError(ProcurementIssue.CONTENT)
    return result


def _orders_incomplete(item: ProcurementItem) -> bool:
    daily = item.economics
    return daily is not None and (daily.orders is None or OZON_MARGIN.orders_partial in daily.issues)


def _candidate(day: date, item: ProcurementItem) -> ProcurementRow:
    product = item.product
    if product.store_slug not in _ACCOUNTS or not product.article.strip():
        raise ProcurementError(ProcurementIssue.IDENTITY)
    daily = item.economics
    if daily is not None and daily.day != day:
        raise ProcurementError(ProcurementIssue.CONTENT)
    snapshot = daily if item.has_margin_snapshot else None
    confirmed = (
        snapshot
        and snapshot.expected_buyouts is not None
        and snapshot.expected_buyouts > 0
        and snapshot.buyout_percent is not None
        and not _orders_incomplete(item)
        and not any(not ad.empty_store for ad in item.advertising)
        and OZON_MARGIN.advertising_partial not in snapshot.issues
    )
    return ProcurementRow(
        account=_ACCOUNTS[product.store_slug],
        sku=_identifier(product.mp_sku),
        product_id=_identifier(product.mp_product_id),
        offer_id=product.article,
        seller=_number(item.seller),
        storefront=_number(item.storefront),
        card=_number(item.card),
        buyout=_number(snapshot.buyout_percent, OZON_PROCUREMENT.buyout_quantum) if snapshot else None,
        margin=_number(snapshot.margin) if snapshot and confirmed else None,
        roi=_number(snapshot.roi) if snapshot and confirmed else None,
        margin_percent=_number(snapshot.margin_percent) if snapshot and confirmed else None,
        coinvest=_number(discount_percent(item.seller, item.storefront), OZON_PROCUREMENT.spp_quantum),
    )


def _missing_metrics(row: ProcurementRow) -> tuple[Column, ...]:
    return tuple(
        field
        for field, value in (
            (Column.MARGIN, row.margin),
            (Column.ROI, row.roi),
            (Column.PERCENT, row.margin_percent),
        )
        if value is None
    )


def _missing_prices(row: ProcurementRow) -> tuple[Column, ...]:
    return tuple(
        field
        for field, value in (
            (Column.SELLER, row.seller),
            (Column.STOREFRONT, row.storefront),
            (Column.CARD, row.card),
            (Column.DISCOUNT, row.coinvest),
        )
        if value is None and (field != Column.DISCOUNT or row.seller is None or row.seller > 0)
    )


def _price_issues(item: ProcurementItem, row: ProcurementRow) -> Iterable[_Issue]:
    store = item.product.store_slug
    missing = _missing_prices(row)
    if not missing:
        return
    if Column.DISCOUNT in missing and row.seller is not None and row.storefront is not None:
        yield _Issue(store=store, reason=ProcurementIssue.PRICE_CONFLICT, fields=(Column.DISCOUNT,))
    for field, detail in (
        (Column.SELLER, item.seller_issue),
        (Column.STOREFRONT, item.storefront_issue),
        (Column.CARD, item.card_issue),
    ):
        if field in missing:
            fields = (
                (field, Column.DISCOUNT) if field != Column.CARD and Column.DISCOUNT in missing else (field,)
            )
            yield _Issue(
                store=store, reason=ProcurementIssue.MISSING_PRICES, fields=fields, detail=detail or ""
            )


def _economics_issues(item: ProcurementItem, row: ProcurementRow, conflict: bool) -> Iterable[_Issue]:
    daily = item.economics
    store = item.product.store_slug
    missing = _missing_metrics(row)
    if row.buyout is None:
        reason = ProcurementIssue.BUYOUT if item.has_margin_snapshot else ProcurementIssue.MISSING_ECONOMICS
        yield _Issue(store=store, reason=reason, fields=(Column.BUYOUT, *missing))
    if daily and item.has_margin_snapshot:
        if daily.inputs.purchase is not None and daily.inputs.purchase <= 0:
            missing = tuple(field for field in missing if field != Column.ROI)
        if daily.inputs.seller_price is not None and daily.inputs.seller_price <= 0:
            missing = tuple(field for field in missing if field != Column.PERCENT)
    if not missing:
        return
    incomplete = _orders_incomplete(item)
    if incomplete:
        yield _Issue(store=store, reason=ProcurementIssue.ORDERS, fields=missing)
    no_buyouts = (
        daily is not None
        and daily.expected_buyouts == 0
        and not incomplete
        and (daily.orders == 0 or not conflict)
    )
    ads = tuple(ad for ad in item.advertising if not ad.empty_store)
    for ad in ads:
        reason = ProcurementIssue.PENDING
        if ad.absent:
            reason = ProcurementIssue.CAMPAIGN_ABSENT
        elif no_buyouts:
            reason = ProcurementIssue.AD_NOT_REQUIRED
        yield _Issue(store=store, reason=reason, fields=missing, detail=f"{ad.source} {ad.reason}")
    if no_buyouts:
        return
    if conflict:
        yield _Issue(store=store, reason=ProcurementIssue.ECONOMICS_CONFLICT, fields=missing)
        return
    if row.buyout is None or incomplete:
        return
    if not item.has_margin_snapshot or not daily:
        yield _Issue(store=store, reason=ProcurementIssue.MISSING_ECONOMICS, fields=missing)
        return
    if ads:
        if any(
            reason not in (OZON_MARGIN.advertising_missing, OZON_PROCUREMENT.advertising_input)
            for reason in daily.missing
        ):
            yield _Issue(store=store, reason=ProcurementIssue.CALCULATION, fields=missing)
        return
    reason = ProcurementIssue.CALCULATION if daily.missing or daily.issues else ProcurementIssue.UNEXPLAINED
    yield _Issue(store=store, reason=reason, fields=missing)


def _compatible(old: float | None, new: float | None) -> bool:
    return old is None or old == new


def _fill(old: ProcurementRow, new: ProcurementRow) -> ProcurementRow:
    return ProcurementRow._make(
        before if before is not None else after for before, after in zip(old, new, strict=True)
    )


def _supplement(
    old: ProcurementRow, item: ProcurementItem, new: ProcurementRow, summary: _Summary
) -> ProcurementRow:
    identity_changed = any(
        before is not None and after is not None and before != after
        for before, after in ((old.sku, new.sku), (old.product_id, new.product_id))
    )
    if identity_changed:
        _unavailable(old, summary, ProcurementIssue.IDENTITY_CONFLICT)
        return old
    if not _compatible(old.seller, new.seller) or not _compatible(old.storefront, new.storefront):
        new = new._replace(coinvest=None)
    conflict = not all(
        _compatible(before, after)
        for before, after in (
            (old.buyout, new.buyout),
            (old.margin, new.margin),
            (old.roi, new.roi),
            (old.margin_percent, new.margin_percent),
        )
    )
    if conflict:
        new = new._replace(margin=None, roi=None, margin_percent=None)
    row = _fill(old, new)
    summary.add_product((*_price_issues(item, row), *_economics_issues(item, row, conflict)))
    return row


def _unavailable(row: ProcurementRow, summary: _Summary, reason: ProcurementIssue) -> None:
    fields = (
        *_missing_prices(row),
        *((Column.BUYOUT,) if row.buyout is None else ()),
        *_missing_metrics(row),
    )
    if fields:
        summary.add_product((_Issue(store=_STORES[row.account], reason=reason, fields=fields),))


def build_table(
    day: date, items: tuple[ProcurementItem, ...], expected: ProcurementVersion | None = None
) -> ProcurementTable:
    if not items:
        raise ProcurementError(ProcurementIssue.EMPTY)
    summary = _Summary()
    catalog: dict[tuple[str, str], ProcurementItem] = {}
    candidates: dict[tuple[str, str], ProcurementRow] = {}
    for item in items:
        key = (item.product.store_slug, item.product.article)
        if key in catalog:
            raise ProcurementError(ProcurementIssue.DUPLICATE)
        catalog[key] = item
        candidates[key] = _candidate(day, item)
        for ad in item.advertising:
            if ad.empty_store:
                summary.issues[
                    _Issue(
                        store=ad.store,
                        reason=ProcurementIssue.EMPTY_STORE,
                        fields=(),
                        detail=f"{ad.source} {ad.reason}",
                    )
                ] = 0
    rows = []
    if expected and expected.day == day:
        for old in expected.rows:
            key = (_STORES[old.account], old.offer_id)
            if key not in catalog:
                _unavailable(old, summary, ProcurementIssue.PRODUCT_MISSING)
                rows.append(old)
            else:
                rows.append(_supplement(old, catalog[key], candidates[key], summary))
    else:
        for key in sorted(catalog):
            row = candidates[key]
            item = catalog[key]
            summary.add_product((*_price_issues(item, row), *_economics_issues(item, row, False)))
            rows.append(row)
    return ProcurementTable(
        day=day,
        rows=tuple(rows),
        expected=expected,
        status=JobStatus.PARTIAL if summary.pending else JobStatus.SUCCESS,
        summary=summary.format(day),
    )


def _published(version: ProcurementVersion, summary: str | None = None) -> ProcurementResult:
    partial = version.status == JobStatus.PARTIAL
    return ProcurementResult(
        status=version.status,
        has_partial=partial,
        published_at=version.published_at,
        error=summary if partial else None,
        diagnostic=None if partial else summary,
    )


def _failure(day: date, stage: ProcurementIssue, exc: Exception, partial: bool = False) -> ProcurementResult:
    reason = (
        f"{exc.code} {day}" if isinstance(exc, ProcurementError) else f"{stage} {day} {type(exc).__name__}"
    )
    return ProcurementResult(status=JobStatus.ERROR, error=reason, has_partial=partial)


class ProcurementService:
    def __init__(self, source: ProcurementSource, sheet: ProcurementPublisher):
        self.source = source
        self.sheet = sheet

    async def run(self, day: date) -> ProcurementResult:
        stage = ProcurementIssue.DESTINATION
        partial = False
        try:
            version = await self.sheet.read(day)
            if version and version.day == day:
                if version.status == JobStatus.SUCCESS:
                    return _published(version)
                partial = True
            stage = ProcurementIssue.SOURCE
            items = await self.source.load(tuple(STORES), day)
            table = build_table(day, items, version)
            stage = ProcurementIssue.PUBLISH
            if version and partial and version.rows == table.rows and version.status == table.status:
                current = await self.sheet.read(day)
                if current != version:
                    if current and current.day == day and current.status == JobStatus.SUCCESS:
                        return _published(current)
                    raise ProcurementError(ProcurementIssue.CONTENT)
                return _published(version, table.summary)
            return _published(await self.sheet.publish(table), table.summary)
        except Exception as exc:
            return _failure(day, stage, exc, partial)

    async def recover(self, day: date, started_at: datetime) -> ProcurementResult | None:
        try:
            version = await self.sheet.read(day)
            if not version or version.day != day:
                return None
            if version.status == JobStatus.SUCCESS:
                return _published(version)
            if version.published_at < started_at:
                return _failure(
                    day, ProcurementIssue.UNKNOWN, ProcurementError(ProcurementIssue.UNKNOWN), True
                )
            summary = _Summary()
            for row in version.rows:
                _unavailable(row, summary, ProcurementIssue.RECOVERED)
            return _published(version, summary.format(day, recovered=True))
        except Exception as exc:
            return _failure(day, ProcurementIssue.UNKNOWN, exc)
