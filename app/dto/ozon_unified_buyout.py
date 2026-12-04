from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Self

from pydantic import Field, model_validator

from app.core.constants import (
    OZON_CABINET,
    OZON_UNIFIED_BUYOUT,
    OrderScheme,
    OzonBuyoutStage,
    OzonCancellationEvidence,
    OzonCancellationStage,
    OzonUnifiedBuyoutIssue,
)
from app.dto.common import DtoModel

BuyoutDays = Annotated[int, Field(strict=True, gt=0, le=OZON_CABINET.max_period_days)]
Units = Annotated[int, Field(strict=True, ge=0)]


class OzonUnifiedBuyoutSettings(DtoModel):
    primary_days: BuyoutDays = OZON_CABINET.default_period_days
    backup_days: BuyoutDays = OZON_UNIFIED_BUYOUT.backup_period_days
    fallback_percent: Annotated[Decimal, Field(gt=0, le=100, allow_inf_nan=False)] | None = None
    revision: Units | None = None

    @model_validator(mode="after")
    def period_order(self) -> Self:
        if self.backup_days < self.primary_days:
            raise ValueError("The backup period must be at least as long as the primary period")
        return self


class OzonUnifiedOrderLine(DtoModel):
    scheme: OrderScheme
    posting: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    article: str = Field(min_length=1)
    day: date
    quantity: Units
    delivered: Units
    cancelled: Units
    cancellation_stage: OzonCancellationStage = OzonCancellationStage.UNKNOWN
    cancellation_evidence: OzonCancellationEvidence = OzonCancellationEvidence.ABSENT
    conflict: bool = False


class OzonUnifiedReturn(DtoModel):
    id: int
    source_id: int | None = None
    scheme: OrderScheme | None = None
    posting: str
    sku: str
    article: str
    quantity: Units
    occurred_at: datetime | None = None


class OzonUnifiedCategory(DtoModel):
    article: str
    category_id: str = Field(min_length=1)
    name: str = ""


class OzonUnifiedBuyoutEvidence(DtoModel):
    store: str
    day: date
    observed_at: datetime
    complete_dates: dict[OrderScheme, frozenset[date]]
    orders: tuple[OzonUnifiedOrderLine, ...]
    returns: tuple[OzonUnifiedReturn, ...]
    returns_complete: bool
    articles: frozenset[str] = frozenset()
    categories: tuple[OzonUnifiedCategory, ...] = ()
    unassigned_order_dates: frozenset[date] = frozenset()
    unassigned_order_issue: bool = False


class OzonUnifiedBuyoutCounts(DtoModel):
    delivered: Units = 0
    returned: Units = 0
    early_cancellations: Units = 0
    late_cancellations: Units = 0
    unknown_cancellations: Units = 0
    cancellation_sources: dict[OzonCancellationEvidence, Units] = Field(default_factory=dict)


class OzonUnifiedBuyoutAttempt(DtoModel):
    stage: OzonBuyoutStage
    period_from: date
    period_to: date
    counts: OzonUnifiedBuyoutCounts
    missing_days: dict[OrderScheme, tuple[date, ...]] = Field(default_factory=dict)
    issues: tuple[OzonUnifiedBuyoutIssue, ...] = ()
    category_id: str | None = None
    category_name: str | None = None
    category_members: tuple[str, ...] = ()
    percent: Decimal | None = None


class OzonUnifiedBuyoutProduct(DtoModel):
    article: str
    selected_stage: OzonBuyoutStage
    percent: Decimal | None
    attempts: tuple[OzonUnifiedBuyoutAttempt, ...]


class OzonUnifiedBuyoutSnapshot(DtoModel):
    store: str
    day: date
    observed_at: datetime
    formula_version: int = OZON_UNIFIED_BUYOUT.formula_version
    snapshot_id: str
    settings: OzonUnifiedBuyoutSettings
    products: tuple[OzonUnifiedBuyoutProduct, ...]
