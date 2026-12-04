from datetime import UTC, datetime

from app.dto.ozon_stock import OzonStockEvidence, OzonStockQuantities


def snapshot_covers(catalog: datetime | None, checked: datetime | None) -> bool:
    if checked is None or catalog is None:
        return False
    checked = checked if checked.tzinfo is not None else checked.replace(tzinfo=UTC)
    catalog = catalog if catalog.tzinfo is not None else catalog.replace(tzinfo=UTC)
    return checked >= catalog


def quantities(evidence: OzonStockEvidence) -> OzonStockQuantities:
    confirmed = evidence.source_ok and snapshot_covers(
        evidence.catalog_observed_at, evidence.source_checked_at
    )
    seller = (evidence.fbs, evidence.rfbs)
    return OzonStockQuantities(
        fbs=sum(max(value or 0, 0) for value in seller)
        if confirmed or any(value is not None for value in seller)
        else None,
        fbo=max(evidence.fbo or 0, 0) if confirmed or evidence.fbo is not None else None,
    )
