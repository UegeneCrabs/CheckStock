from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from app.core.constants import OZON_MARGIN, OZON_SOURCE, OzonSourceIssue
from app.dto.ozon_source import OzonSourceCatalogItem, OzonSourceReport, OzonSourceSheet
from app.economics import ozon_calendar
from app.economics.sources import ozon
from app.economics.sources import purchase_prices as source
from app.economics.sources.ozon_1c_sheet import find_header, read_sheets
from app.economics.sources.ozon_1c_sheet import identifier as _identifier
from app.infrastructure.ozon_procurement_daily import observed_day
from app.repositories import unit_economics_1c as repository


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceFinding:
    reason: OzonSourceIssue
    item: OzonSourceCatalogItem | None = None
    sheet: str | None = None
    row: int | None = None
    identifier: str | None = None
    fields: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceAudit:
    report: OzonSourceReport | None
    findings: tuple[SourceFinding, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Candidate:
    sheet: OzonSourceSheet
    row: int
    identifier: str
    positive: bool


def _scan(
    sheets: tuple[OzonSourceSheet, ...],
    catalog: tuple[OzonSourceCatalogItem, ...],
    findings: list[SourceFinding],
) -> OzonSourceReport | None:
    index = ozon._catalog_index(catalog)
    groups: dict[int, list[_Candidate]] = defaultdict(list)
    for sheet in sheets:
        header = find_header(sheet.rows)
        offsets = {name: header.columns[key] for name, key in OZON_SOURCE.columns}
        stores = source._sheet_store_slugs(sheet.title)
        for number, row in enumerate(sheet.rows[header.index + 1 :], start=header.index + 2):
            if not any(value is not None and str(value).strip() for value in row):
                continue
            cells = {name: row[pos] if pos < len(row) else None for name, pos in offsets.items()}
            raw = cells["product_id"]
            if source._header_key(raw) == OZON_SOURCE.not_ozon_key:
                continue
            identifier = _identifier(raw)
            if not identifier:
                empty = raw is None or not str(raw).strip()
                findings.append(
                    SourceFinding(
                        reason=OzonSourceIssue.MISSING_ID if empty else OzonSourceIssue.INVALID_ID,
                        sheet=sheet.title,
                        row=number,
                        identifier=None if empty else str(raw),
                        fields=("product_id",),
                    )
                )
                continue
            match = ozon._match_item(identifier, index, stores)
            if not match.candidates:
                findings.append(
                    SourceFinding(
                        reason=OzonSourceIssue.NO_CARD, sheet=sheet.title, row=number, identifier=identifier
                    )
                )
                continue
            if len(match.candidates) > 1:
                reason = OzonSourceIssue.AMBIGUOUS_SKU if match.by_sku else OzonSourceIssue.AMBIGUOUS_PRODUCT
                findings.extend(
                    SourceFinding(
                        reason=reason, sheet=sheet.title, row=number, item=item, identifier=identifier
                    )
                    for item in match.candidates
                )
                continue
            item = match.candidates[0]
            groups[item.id].append(
                _Candidate(
                    sheet=sheet.model_copy(update={"rows": (sheet.rows[header.index], row)}),
                    row=number,
                    identifier=identifier,
                    positive=(ozon._number(cells["fulfillment_cost"]) or 0) > 0,
                )
            )
            for field in OZON_SOURCE.cost_fields:
                value = cells["team_commission" if field == "team_commission_percent" else field]
                if ozon._number(value) is not None:
                    continue
                text = source._text(value)
                if text.startswith("#"):
                    reason = OzonSourceIssue.FORMULA_ERROR
                elif not text:
                    reason = OzonSourceIssue.EMPTY_CELL
                else:
                    reason = OzonSourceIssue.INVALID_NUMBER
                findings.append(
                    SourceFinding(
                        reason=reason,
                        item=item,
                        sheet=sheet.title,
                        row=number,
                        identifier=identifier,
                        fields=(field,),
                    )
                )
    try:
        return ozon.parse_source_values(sheets, catalog)
    except source.SourceDataError:
        conflicts = False
        for item in catalog:
            candidates = groups.get(item.id, [])
            if len(candidates) < 2:
                continue
            try:
                ozon.parse_source_values(tuple(c.sheet for c in candidates), (item,))
            except source.SourceDataError:
                conflicts = True
                preferred = [c for c in candidates if c.positive] or candidates
                findings.extend(
                    SourceFinding(
                        reason=OzonSourceIssue.DUPLICATE_CONFLICT,
                        item=item,
                        sheet=c.sheet.title,
                        row=c.row,
                        identifier=c.identifier,
                    )
                    for c in preferred
                )
        if not conflicts:
            raise
        return None


def _missing_history(
    item: OzonSourceCatalogItem, day: date, evidence: repository.OzonSourceEvidence | None
) -> tuple[str, ...]:
    inputs = ("purchase", "fulfillment", "team_amount")
    fields = OZON_SOURCE.cost_fields
    if evidence is None:
        return fields
    known: set[str] = set()
    entry = evidence.procurement
    if (
        entry
        and entry.synced_at
        and observed_day(entry.synced_at) == day
        and observed_day(entry.observed_at) == day
        and entry.synced_at <= entry.observed_at
    ):
        saved = entry.source
        if (saved.store_slug, saved.article, saved.mp_product_id) == (
            item.store_slug,
            item.article,
            item.mp_product_id,
        ):
            known.update(field for field in fields if getattr(saved, field) is not None)
    journal = evidence.journal
    snapshots = [evidence.daily]
    if journal and (journal.source.store_slug, journal.source.article, journal.source.day) == (
        item.store_slug,
        item.article,
        day,
    ):
        snapshots.extend((journal.source, journal.original))
    else:
        journal = None
    for snapshot in snapshots:
        if snapshot is None or (
            snapshot.day != day
            or snapshot.store_slug != item.store_slug
            or snapshot.article != item.article
            or snapshot.version != OZON_MARGIN.version
            or observed_day(snapshot.observed_at) != day
        ):
            continue
        if journal:
            snapshot = ozon_calendar.effective(journal.model_copy(update={"source": snapshot}))
        known.update(
            field
            for key, field in zip(inputs, fields, strict=True)
            if getattr(snapshot.inputs, key) is not None
        )
    return tuple(field for field in fields if field not in known)


def audit_all(*, day: date | None = None) -> SourceAudit:
    sheets = read_sheets()
    catalog = repository.list_ozon_source_items()
    findings: list[SourceFinding] = []
    report = _scan(sheets, catalog, findings)
    selected = {row.stock_item_id: row for row in report.rows} if report else {}
    stored = repository.get_ozon_source_values(tuple({item.store_slug for item in catalog}))
    unresolved = {f.item.id for f in findings if f.item is not None}
    history = {record.item_id: record for record in repository.ozon_source_evidence(day)} if day else {}
    fields = OZON_SOURCE.cost_fields
    for item in catalog:
        proposed = selected.get(item.id)
        if proposed is not None:
            current = stored.get((item.store_slug, item.article))
            if not current or not current["synced_at"]:
                reason = OzonSourceIssue.MISSING_LINK
            elif any(current[key] != getattr(proposed, key) for key in fields):
                reason = OzonSourceIssue.CHANGED_VALUES
            else:
                reason = OzonSourceIssue.MATCHED
            findings.append(
                SourceFinding(
                    reason=reason,
                    item=item,
                    sheet=proposed.source_sheet_title,
                    row=proposed.source_row,
                    fields=tuple(k for k in fields if getattr(proposed, k) is not None),
                )
            )
        elif report and item.id not in unresolved:
            reason = (
                OzonSourceIssue.MISSING_ON_SHEETS
                if _identifier(item.mp_product_id) or _identifier(item.mp_sku)
                else OzonSourceIssue.MISSING_CATALOG_ID
            )
            findings.append(SourceFinding(reason=reason, item=item, fields=fields))
        if day and (missing := _missing_history(item, day, history.get(item.id))):
            findings.append(SourceFinding(reason=OzonSourceIssue.NO_SNAPSHOT, item=item, fields=missing))
    return SourceAudit(report=report, findings=tuple(findings))
