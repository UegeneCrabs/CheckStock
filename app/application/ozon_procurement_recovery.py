from collections import Counter
from datetime import date
from hashlib import sha256
from typing import NamedTuple

from app.application.ports import RecoverySource, RecoveryStore
from app.core.constants import TIME, OzonCalendarField, ProcurementEvidenceSource, ProcurementPriceIssue
from app.core.stores import STORES, StoreSlug
from app.dto.ozon_margin import OzonMarginInputs
from app.dto.ozon_procurement import (
    ProcurementDates,
    ProcurementEvidence,
    ProcurementItem,
    RecoveryReport,
    RecoveryRow,
)


class _Key(NamedTuple):
    store: str
    article: str
    product_id: str | None


def _digest(data: object) -> str:
    return sha256(repr(data).encode()).hexdigest()


def _key(item: ProcurementItem) -> _Key:
    product = item.product
    return _Key(product.store_slug, product.article, product.mp_product_id)


def _request(day: date, stores: tuple[str, ...], rows: tuple[ProcurementEvidence, ...]) -> str:
    if not stores or len(set(stores)) != len(stores) or not set(stores) <= set(STORES):
        raise ValueError("Invalid Ozon recovery scope")
    return _digest((day, stores, rows))


def _known(item: ProcurementItem, field: str) -> bool:
    if field in ProcurementDates._fields:
        return getattr(item, field) is not None
    if field == OzonCalendarField.BUYOUT:
        return item.buyout is not None or (
            item.economics is not None and item.economics.buyout_percent is not None
        )
    if not item.economics:
        return False
    if field in OzonMarginInputs.model_fields:
        return getattr(item.economics.inputs, field) is not None
    return getattr(item.economics, field, None) is not None


def _reject(row: ProcurementEvidence, item: ProcurementItem | None, day: date) -> str | None:
    if not item or not row.article.strip() or not row.product_id:
        return "identity"
    if row.day != day or row.received_at.tzinfo is None:
        return "date"
    if not row.amount.is_finite() or row.amount < 0:
        return "amount"
    costs = (OzonCalendarField.PURCHASE, OzonCalendarField.FULFILLMENT)
    if row.source == ProcurementEvidenceSource.CORRECTION:
        if row.field not in costs:
            return "invalid_correction"
    elif (
        row.source != ProcurementEvidenceSource.ARCHIVE
        or row.received_at.astimezone(TIME.moscow_timezone).date() != day
    ):
        return "unapproved_source"
    if row.field in ProcurementDates._fields:
        if getattr(item, row.field + "_issue") in (
            ProcurementPriceIssue.AMBIGUOUS,
            ProcurementPriceIssue.CONFLICT,
        ):
            return "conflict"
        if item.dates and getattr(item.dates, row.field) != day:
            return None
    elif row.field == OzonCalendarField.BUYOUT:
        if not _known(item, row.field):
            return "buyout_window_required"
    elif row.field not in OzonMarginInputs.model_fields or row.field == "advertising_amount":
        return "unsupported_field"
    if _known(item, row.field):
        return "protected"
    return None


def _describe(item: ProcurementItem) -> RecoveryRow:
    key = _key(item)
    fields = (
        *ProcurementDates._fields,
        OzonCalendarField.BUYOUT,
        *OzonMarginInputs.model_fields,
        "margin",
        "roi",
        "margin_percent",
    )
    known = tuple(f for f in fields if _known(item, f))
    missing = tuple(f for f in fields if f not in known)
    sources = list(item.origins)
    sources.extend(f"{ref.field} recovery {ref.operation}" for ref in item.restorations)
    if item.economics_reason:
        sources.append(item.economics_reason)
    if item.economics and item.economics.margin is not None:
        sources.append("calculated")
    return RecoveryRow(
        store_slug=key.store,
        article=key.article,
        product_id=key.product_id,
        available=known,
        missing=missing,
        dates=item.dates or ProcurementDates(),
        sources=tuple(sources),
    )


class RecoveryService:
    def __init__(self, source: RecoverySource, store: RecoveryStore):
        self.source = source
        self.store = store

    async def preview(
        self, day: date, stores: tuple[StoreSlug, ...], rows: tuple[ProcurementEvidence, ...]
    ) -> RecoveryReport:
        request_hash = _request(day, stores, rows)
        stamp = await self.store.stamp()
        items = await self.source.load(stores, day, historical=True)
        if stamp != await self.store.stamp():
            raise ValueError("Recovery sources changed")
        cards = {_key(i): i for i in items}
        counts = Counter((r.store_slug, r.article, r.field) for r in rows)
        additions = []
        rejected = []
        for row in rows:
            key = _Key(row.store_slug, row.article, row.product_id)
            reason = _reject(row, cards.get(key), day)
            if (
                not reason
                and row.field in OzonMarginInputs.model_fields
                and row.field
                not in (
                    OzonCalendarField.PURCHASE,
                    OzonCalendarField.FULFILLMENT,
                    OzonCalendarField.SELLER_PRICE,
                    OzonCalendarField.STORAGE,
                )
            ):
                if not any(
                    other.store_slug == row.store_slug
                    and other.article == row.article
                    and other.product_id == row.product_id
                    and other.field == OzonCalendarField.SELLER_PRICE
                    and other.source == row.source
                    and other.received_at == row.received_at
                    and _reject(other, cards.get(key), day) is None
                    for other in rows
                ):
                    reason = "incompatible_basis"
            if counts[row.store_slug, row.article, row.field] != 1:
                reason = "duplicate"
            if reason:
                rejected.append(f"{row.store_slug}/{row.article}/{row.field} {reason}")
            else:
                additions.append(row)
        return RecoveryReport(
            day=day,
            stores=stores,
            request_hash=request_hash,
            version=_digest((request_hash, stamp, items)),
            rows=tuple(_describe(i) for i in items),
            additions=tuple(additions),
            rejected=tuple(rejected),
        )

    async def apply(
        self,
        day: date,
        stores: tuple[StoreSlug, ...],
        rows: tuple[ProcurementEvidence, ...],
        *,
        version: str,
        backup: bool,
    ) -> RecoveryReport:
        if not backup or not version:
            raise ValueError("Backup and approved source version required")
        request_hash = _request(day, stores, rows)
        existing = await self.store.get(version)
        if existing and existing.request_hash == request_hash:
            return existing
        stamp = await self.store.stamp()
        report = await self.preview(day, stores, rows)
        if (
            report.version != version
            or not report.additions
            or any(not reason.endswith(" protected") for reason in report.rejected)
        ):
            raise ValueError("Review recovery sources and scope again")
        return await self.store.save(report, stamp)

    async def cancel(self, day: date, stores: tuple[str, ...], version: str) -> None:
        await self.store.cancel(day, stores, version)
