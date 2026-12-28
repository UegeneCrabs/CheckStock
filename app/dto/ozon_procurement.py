from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, NamedTuple, Self

from pydantic import ValidationError

from app.core.constants import (
    OZON_PROCUREMENT,
    JobStatus,
    ProcurementAdReason,
    ProcurementColumn,
    ProcurementEconomicsReason,
    ProcurementIssue,
    ProcurementPriceIssue,
)
from app.dto.common import DtoModel
from app.dto.ozon_economics import OzonCatalogProduct
from app.dto.ozon_margin import OzonMarginDay


class ProcurementFailure(DtoModel):
    published: Literal[JobStatus.PARTIAL]
    reason: str

    @classmethod
    def from_history(cls, value: str | None) -> Self | None:
        if not value:
            return None
        try:
            return cls.model_validate_json(value)
        except ValidationError:
            return None


class ProcurementError(Exception):
    def __init__(self, code: ProcurementIssue, field: ProcurementColumn | None = None):
        self.field = field
        self.code = code
        super().__init__(code.value)


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcurementAd:
    store: str
    source: str
    reason: ProcurementAdReason
    absent: bool = False
    empty_store: bool = False


class ProcurementDates(NamedTuple):
    seller: date | None = None
    storefront: date | None = None
    card: date | None = None


class Restoration(NamedTuple):
    operation: str
    field: str


class ProcurementEvidence(DtoModel):
    model_config = {"str_strip_whitespace": False}
    store_slug: str
    article: str
    product_id: str
    day: date
    field: str
    amount: Decimal
    received_at: datetime
    source: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcurementItem:
    restorations: tuple[Restoration, ...] = ()
    origins: tuple[str, ...] = ()
    operations: tuple[str, ...] = ()
    dates: ProcurementDates | None = None
    buyout: Decimal | None = None
    economics_reason: ProcurementEconomicsReason | None = None
    recovered: int = 0
    advertising: tuple[ProcurementAd, ...] = ()
    seller_issue: ProcurementPriceIssue | None = None
    storefront_issue: ProcurementPriceIssue | None = None
    card_issue: ProcurementPriceIssue | None = None
    product: OzonCatalogProduct
    has_margin_snapshot: bool = False
    seller: Decimal | None = None
    storefront: Decimal | None = None
    card: Decimal | None = None
    economics: OzonMarginDay | None = None
    drr: Decimal | None = None
    drr_issue: ProcurementIssue | None = None


class ProcurementRow(NamedTuple):
    account: str
    sku: int | None
    product_id: int | None
    offer_id: str
    seller: float | None
    storefront: float | None
    card: float | None
    buyout: float | None
    margin: float | None
    roi: float | None
    margin_percent: float | None
    coinvest: float | None
    drr: float | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcurementVersion:
    width: int = OZON_PROCUREMENT.width
    checksum: str = ""
    dates: tuple[ProcurementDates, ...] = ()
    day: date
    status: JobStatus
    token: str
    published_at: datetime
    rows: tuple[ProcurementRow, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcurementTable:
    operations: tuple[str, ...] = ()
    guard: Callable[[], Awaitable[None]] | None = None
    dates: tuple[ProcurementDates, ...] = ()
    summary: str | None = None
    status: JobStatus = JobStatus.SUCCESS
    expected: ProcurementVersion | None = None
    day: date
    rows: tuple[ProcurementRow, ...]

    @property
    def header(self) -> tuple[str, ...]:
        return OZON_PROCUREMENT.header


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcurementDestination:
    document_id: str
    sheet_id: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcurementResult:
    status: JobStatus = JobStatus.SUCCESS
    published_at: datetime | None = None
    has_partial: bool = False
    diagnostic: str | None = None
    error: str | None = None


class RecoveryRow(DtoModel):
    store_slug: str
    article: str
    product_id: str | None
    available: tuple[str, ...]
    missing: tuple[str, ...]
    dates: ProcurementDates
    sources: tuple[str, ...]


class RecoveryReport(DtoModel):
    day: date
    stores: tuple[str, ...]
    version: str
    request_hash: str
    calculation_version: int = OZON_PROCUREMENT.recovery_version
    additions: tuple[ProcurementEvidence, ...]
    rejected: tuple[str, ...]
    rows: tuple[RecoveryRow, ...]
