from collections import Counter
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from math import isfinite

from app.application.ports import ProcurementPublisher, ProcurementSource
from app.core.constants import (
    OZON_MARGIN,
    OZON_PROCUREMENT,
    JobStatus,
    ProcurementEconomicsReason,
    ProcurementIssue,
)
from app.core.constants import ProcurementColumn as Column
from app.core.stores import STORES, StoreSlug
from app.dto.ozon_procurement import (
    ProcurementDates,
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
            ProcurementIssue.BUYOUT_DETAIL,
        )

    def format(self, day: date, count: int) -> str:
        fields = ",".join(self.fields)
        return f"{self.reason} {day} {self.store} {fields} count={count} {self.detail}".rstrip()


class _Summary:
    def __init__(self) -> None:
        self.issues: Counter[_Issue] = Counter()
        self.pending = 0
        self.carried = 0
        self.restored = 0
        self.operations: set[str] = set()

    def add_product(self, issues: Iterable[_Issue]) -> None:
        unique = set(issues)
        self.pending += any(issue.waiting for issue in unique)
        self.issues.update(unique)

    def format(self, day: date, *, recovered: bool = False) -> str | None:
        if not self.issues and not self.restored:
            return None
        reasons = sorted(issue.format(day, count) for issue, count in self.issues.items())
        count = f"gaps={self.pending}" if recovered else f"products={self.pending}"
        if self.carried or self.restored:
            count += f" carried={self.carried} restored={self.restored}"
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
        and snapshot.orders is not None
        and snapshot.orders > 0
        and snapshot.expected_buyouts is not None
        and snapshot.expected_buyouts > 0
        and snapshot.buyout_percent is not None
        and not _orders_incomplete(item)
        and not any(not ad.empty_store for ad in item.advertising)
        and OZON_MARGIN.advertising_partial not in snapshot.issues
    )
    buyout = snapshot.buyout_percent if snapshot else None
    if buyout is None:
        buyout = item.buyout
    return ProcurementRow(
        account=_ACCOUNTS[product.store_slug],
        sku=_identifier(product.mp_sku),
        product_id=_identifier(product.mp_product_id),
        offer_id=product.article,
        seller=_number(item.seller),
        storefront=_number(item.storefront),
        card=_number(item.card),
        buyout=_number(buyout, OZON_PROCUREMENT.buyout_quantum),
        margin=_number(snapshot.margin) if snapshot and confirmed else None,
        roi=_number(snapshot.roi) if snapshot and confirmed else None,
        margin_percent=_number(snapshot.margin_percent) if snapshot and confirmed else None,
        coinvest=_number(discount_percent(item.seller, item.storefront), OZON_PROCUREMENT.spp_quantum),
        drr=_number(item.drr, OZON_PROCUREMENT.drr_quantum),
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
    incomplete = _orders_incomplete(item)
    no_buyouts = (
        daily is not None
        and not incomplete
        and (daily.orders == 0 or (not conflict and (daily.expected_buyouts == 0 or row.buyout == 0)))
    )
    if row.buyout is None:
        reason = ProcurementIssue.BUYOUT if item.has_margin_snapshot else ProcurementIssue.MISSING_ECONOMICS
        yield _Issue(
            store=store,
            reason=reason,
            fields=(Column.BUYOUT,) if no_buyouts else (Column.BUYOUT, *missing),
            detail=item.economics_reason or "",
        )
    elif item.economics_reason == ProcurementEconomicsReason.UNKNOWN_CANCELLATION:
        yield _Issue(
            store=store,
            reason=ProcurementIssue.BUYOUT_DETAIL,
            fields=(Column.BUYOUT,),
            detail=item.economics_reason,
        )
    if daily and item.has_margin_snapshot:
        if daily.inputs.purchase is not None and daily.inputs.purchase <= 0:
            missing = tuple(field for field in missing if field != Column.ROI)
        if daily.inputs.seller_price is not None and daily.inputs.seller_price <= 0:
            missing = tuple(field for field in missing if field != Column.PERCENT)
    if not missing:
        return
    if incomplete:
        yield _Issue(store=store, reason=ProcurementIssue.ORDERS, fields=missing)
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
    if item.economics_reason and row.buyout is not None:
        yield _Issue(
            store=store, reason=ProcurementIssue.CALCULATION, fields=missing, detail=item.economics_reason
        )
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


def price_dates(row: ProcurementRow, day: date) -> ProcurementDates:
    return ProcurementDates(*(day if value is not None else None for value in row[4:7]))


def _discount(row: ProcurementRow) -> float | None:
    if row.seller is None or row.storefront is None:
        return None
    return _number(
        discount_percent(Decimal(str(row.seller)), Decimal(str(row.storefront))), OZON_PROCUREMENT.spp_quantum
    )


def validate_dates(rows: tuple[ProcurementRow, ...], dates: tuple[ProcurementDates, ...], day: date) -> None:
    allowed = (day, day - timedelta(days=1))
    if len(dates) != len(rows) or any(
        (stamp is not None if value is None else stamp not in allowed)
        for row, origin in zip(rows, dates, strict=True)
        for value, stamp in zip(row[4:7], origin, strict=True)
    ):
        raise ProcurementError(ProcurementIssue.PROVENANCE)


def validate_transition(table: ProcurementTable) -> None:
    previous = table.expected
    if (
        previous
        and previous.day == table.day
        and previous.dates
        and not table.dates
        and any(d and d != table.day for origin in previous.dates for d in origin)
    ):
        raise ProcurementError(ProcurementIssue.PROVENANCE)
    dates = table.dates or tuple(price_dates(r, table.day) for r in table.rows)
    validate_dates(table.rows, dates, table.day)
    if table.status == JobStatus.SUCCESS and any(d and d != table.day for origin in dates for d in origin):
        raise ProcurementError(ProcurementIssue.PROVENANCE)
    if previous is None or previous.day != table.day:
        return
    if len(previous.rows) != len(table.rows):
        raise ProcurementError(ProcurementIssue.CONTENT)
    if previous.dates:
        validate_dates(previous.rows, previous.dates, table.day)
    for index, (old, new, after) in enumerate(zip(previous.rows, table.rows, dates, strict=True)):
        before = previous.dates[index] if previous.dates else price_dates(old, table.day)
        upgrades = _upgrades(before, after, table.day)
        if any(upgrades) and (not old.product_id or old.product_id != new.product_id):
            raise ProcurementError(ProcurementIssue.IDENTITY_CONFLICT)
        for offset, (prior, current) in enumerate(zip(before, after, strict=True)):
            if prior and prior != current and not upgrades[offset]:
                raise ProcurementError(ProcurementIssue.PROVENANCE)
        if _supplement(old, before, new, after, table.day).row != new:
            raise ProcurementError(ProcurementIssue.CONTENT)
        if old.coinvest != new.coinvest and new.coinvest != _discount(new):
            raise ProcurementError(ProcurementIssue.CONTENT)


def _upgrades(old: ProcurementDates, new: ProcurementDates, day: date) -> tuple[bool, ...]:
    return tuple(
        first == day - timedelta(days=1) and last == day for first, last in zip(old, new, strict=True)
    )


@dataclass(frozen=True, slots=True)
class _DatedRow:
    row: ProcurementRow
    dates: ProcurementDates


def _supplement(
    old: ProcurementRow, before: ProcurementDates, new: ProcurementRow, after: ProcurementDates, day: date
) -> _DatedRow:
    upgrades = _upgrades(before, after, day)
    dates = ProcurementDates(
        *(
            last if improved or first is None else first
            for improved, first, last in zip(upgrades, before, after, strict=True)
        )
    )
    if not _compatible(old.seller, new.seller) or not _compatible(old.storefront, new.storefront):
        new = new._replace(coinvest=None)
    row = _fill(old, new)
    values = tuple(
        value if upgraded else known
        for value, known, upgraded in zip(new[4:7], row[4:7], upgrades, strict=True)
    )
    row = row._replace(seller=values[0], storefront=values[1], card=values[2])
    if any(upgrades[:2]):
        row = row._replace(coinvest=_discount(row))
    return _DatedRow(row, dates)


def _merge(
    day: date,
    item: ProcurementItem,
    new: ProcurementRow,
    old: ProcurementRow | None,
    before: ProcurementDates,
    summary: _Summary,
) -> _DatedRow:
    after = item.dates or price_dates(new, day)
    validate_dates((new,), (after,), day)
    conflict = False
    if old:
        if any(
            a is not None and b is not None and a != b
            for a, b in ((old.sku, new.sku), (old.product_id, new.product_id))
        ):
            _unavailable(old, summary, ProcurementIssue.IDENTITY_CONFLICT, before, day)
            return _DatedRow(old, before)
        conflict = not all(_compatible(a, b) for a, b in zip(old[7:11], new[7:11], strict=True))
        if conflict:
            new = new._replace(margin=None, roi=None, margin_percent=None)
        result = _supplement(old, before, new, after, day)
    else:
        result = _DatedRow(new, after)
    row = result.row
    issues = [*_price_issues(item, row), *_economics_issues(item, row, conflict)]
    if row.drr is None and item.drr_issue is not None:
        issues.append(_Issue(store=item.product.store_slug, reason=item.drr_issue, fields=(Column.DRR,)))
    for column, stamp, detail in zip(
        (Column.SELLER, Column.STOREFRONT, Column.CARD),
        result.dates,
        (item.seller_issue, item.storefront_issue, item.card_issue),
        strict=True,
    ):
        if stamp is not None and stamp != day:
            summary.carried += 1
            issues.append(
                _Issue(
                    store=item.product.store_slug,
                    fields=(column,),
                    reason=ProcurementIssue.CARRIED,
                    detail=detail or "",
                )
            )
    if item.restorations:
        metrics_changed = any(
            value is not None and (not old or old[offset] is None)
            for offset, value in enumerate(row[8:11], 8)
        )
        for ref in item.restorations:
            if ref.field in ProcurementDates._fields:
                if (
                    old
                    and getattr(old, ref.field) is not None
                    and getattr(before, ref.field) == getattr(result.dates, ref.field)
                ):
                    continue
            elif not metrics_changed:
                continue
            summary.operations.add(ref.operation)
            summary.restored += 1
    else:
        summary.operations.update(item.operations)
        summary.restored += item.recovered
    summary.add_product(issues)
    return result


def _unavailable(
    row: ProcurementRow,
    summary: _Summary,
    reason: ProcurementIssue,
    dates: ProcurementDates,
    day: date,
    *,
    has_drr_column: bool = True,
) -> None:
    carried = tuple(
        col
        for col, stamp in zip((Column.SELLER, Column.STOREFRONT, Column.CARD), dates, strict=True)
        if stamp and stamp != day
    )
    summary.carried += len(carried)
    fields = (
        *carried,
        *_missing_prices(row),
        *((Column.BUYOUT,) if row.buyout is None else ()),
        *_missing_metrics(row),
        *((Column.DRR,) if has_drr_column and row.drr is None else ()),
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
    merged: list[_DatedRow] = []
    if expected and expected.day == day:
        if expected.dates:
            validate_dates(expected.rows, expected.dates, day)
        for index, old in enumerate(expected.rows):
            before = expected.dates[index] if expected.dates else price_dates(old, day)
            key = (_STORES[old.account], old.offer_id)
            if key not in catalog:
                _unavailable(old, summary, ProcurementIssue.PRODUCT_MISSING, before, day)
                merged.append(_DatedRow(old, before))
            else:
                merged.append(_merge(day, catalog[key], candidates[key], old, before, summary))
    else:
        for key in sorted(catalog):
            merged.append(_merge(day, catalog[key], candidates[key], None, ProcurementDates(), summary))
    table = ProcurementTable(
        day=day,
        operations=tuple(sorted(summary.operations)),
        rows=tuple(x.row for x in merged),
        dates=tuple(x.dates for x in merged),
        expected=expected,
        status=JobStatus.PARTIAL if summary.pending else JobStatus.SUCCESS,
        summary=summary.format(day),
    )
    validate_transition(table)
    return table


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
    if isinstance(exc, ProcurementError) and exc.field is not None:
        reason += f" {exc.field}"
    return ProcurementResult(status=JobStatus.ERROR, error=reason, has_partial=partial)


class ProcurementService:
    def __init__(self, source: ProcurementSource, sheet: ProcurementPublisher):
        self.source = source
        self.sheet = sheet

    async def run(
        self,
        day: date,
        *,
        required_token: str | None = None,
        required_checksum: str | None = None,
        guard: Callable[[], Awaitable[None]] | None = None,
    ) -> ProcurementResult:
        stage = ProcurementIssue.DESTINATION
        partial = False
        reread = False
        try:
            version = await self.sheet.read(day)
            if required_token is not None and (
                not version
                or version.day != day
                or version.status != JobStatus.PARTIAL
                or version.token != required_token
                or not required_checksum
                or version.checksum != required_checksum
            ):
                raise ProcurementError(ProcurementIssue.STALE)
            if version and version.day == day:
                if version.status == JobStatus.SUCCESS:
                    return _published(version)
                partial = True
            stage = ProcurementIssue.SOURCE
            stores = tuple(StoreSlug(slug) for slug in STORES)
            try:
                items = await self.source.load(stores, day)
            except ProcurementError as exc:
                if exc.code != ProcurementIssue.REVISION:
                    raise
                reread = True
                items = await self.source.load(stores, day)
            table = build_table(day, items, version)
            if reread:
                table = replace(table, summary=f"{table.summary or day} rereads=1")
            if guard:
                await guard()
                table = replace(table, guard=guard)
            stage = ProcurementIssue.PUBLISH
            if (
                version
                and partial
                and version.width == OZON_PROCUREMENT.width
                and version.rows == table.rows
                and version.status == table.status
                and (not version.dates or version.dates == table.dates)
            ):
                current = await self.sheet.read(day)
                if current != version:
                    if current and current.day == day and current.status == JobStatus.SUCCESS:
                        return _published(current)
                    raise ProcurementError(ProcurementIssue.CONTENT)
                return _published(version, table.summary)
            return _published(await self.sheet.publish(table), table.summary)
        except Exception as exc:
            failure = _failure(day, stage, exc, partial)
            return replace(failure, error=f"{failure.error} rereads=1") if reread else failure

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
            for index, row in enumerate(version.rows):
                _unavailable(
                    row,
                    summary,
                    ProcurementIssue.RECOVERED,
                    version.dates[index] if version.dates else ProcurementDates(),
                    day,
                    has_drr_column=version.width == OZON_PROCUREMENT.width,
                )
            return _published(version, summary.format(day, recovered=True))
        except Exception as exc:
            return _failure(day, ProcurementIssue.UNKNOWN, exc)
