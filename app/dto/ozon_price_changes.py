from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, StrictBool, model_validator

from app.core.constants import (
    OZON_PRICE_CHANGES,
    OZON_PRICES,
    OZON_SCENARIO,
    OzonPriceChangeIssue,
    OzonPriceChangeState,
    OzonPriceField,
    OzonPromotionStatus,
    PriceConflict,
)
from app.dto.common import DtoModel
from app.dto.ozon_orders import OzonPayload
from app.dto.ozon_price_calculator import OzonPriceCalculation
from app.dto.ozon_prices import PriceAmount, PriceValues, SellerPriceItem
from app.dto.ozon_promotions import OzonPromotionItem, OzonPromotions

PriceChangeAmount = Annotated[
    Decimal, Field(gt=0, le=OZON_SCENARIO.max_money, decimal_places=2, allow_inf_nan=False)
]


@dataclass(frozen=True, slots=True, kw_only=True)
class PriceCandidate:
    store: str
    article: str
    operation_id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class PriceReservation:
    owner: UUID | None = None
    legacy: bool = False
    conflict: PriceConflict | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class PriceRecoveryResult:
    state: OzonPriceChangeState | None = None
    busy: bool = False
    conflict: PriceConflict | None = None
    overdue_seconds: float | None = None
    needs_read: bool = False
    failed: bool = False


class OzonPriceChangeBusyError(Exception):
    pass


class OzonPriceChangeRequest(DtoModel):
    store: str = Field(min_length=1)
    article: str = Field(min_length=1)
    target_field: OzonPriceField
    target_price: PriceChangeAmount
    new_min_price: PriceChangeAmount | None = None
    minimum_only: bool = False

    @property
    def requires_promotions(self) -> bool:
        return self.minimum_only or self.target_field != OzonPriceField.BASE

    @model_validator(mode="after")
    def require_minimum(self) -> Self:
        if self.minimum_only and self.new_min_price is None:
            raise ValueError("A minimum-only change requires a minimum")
        return self


class OzonPriceLimits(DtoModel):
    price: PriceAmount | None
    min_price: PriceAmount | None
    currency: str | None


class OzonPriceChangeConfirm(DtoModel):
    confirmed: Literal[True]


class OzonPriceChangeStocks(OzonPayload):
    has_stock: StrictBool | None = None


class OzonPriceChangeIdentity(OzonPayload):
    id: int = Field(gt=0)
    offer_id: str = Field(min_length=1)
    name: str = ""
    stocks: OzonPriceChangeStocks | None = None
    is_archived: StrictBool | None = None
    is_autoarchived: StrictBool | None = None


class OzonPriceChangeIdentities(OzonPayload):
    items: tuple[OzonPriceChangeIdentity, ...]


class OzonPriceChangeReadFilter(DtoModel):
    offer_id: tuple[str, ...]
    visibility: str = OZON_PRICES.visibility


class OzonPriceChangeReadRequest(DtoModel):
    filter: OzonPriceChangeReadFilter
    limit: int = OZON_PRICE_CHANGES.read_page_size
    cursor: str = ""


class OzonPriceChangeEvidence(DtoModel):
    identity: OzonPriceChangeIdentity
    prices: SellerPriceItem
    promotions: OzonPromotions | None
    received_at: AwareDatetime

    @property
    def promotion_items(self) -> tuple[OzonPromotionItem, ...]:
        return self.promotions.items if self.promotions is not None else ()


class OzonPriceChangeImpact(DtoModel):
    action_id: int
    title: str
    current_status: OzonPromotionStatus
    expected_participation: bool | None


class OzonPriceChangePlan(DtoModel):
    price: PriceChangeAmount
    previous_price: PriceAmount
    old_price: PriceAmount
    min_price: PriceAmount
    previous_min_price: PriceAmount | None = None
    currency: str
    prediction: OzonPriceCalculation
    impacts: tuple[OzonPriceChangeImpact, ...]
    promotions_skipped: bool = False
    previous_prices: PriceValues | None = None

    @property
    def changes_minimum(self) -> bool:
        return self.previous_min_price is not None and self.min_price != self.previous_min_price


class OzonPriceChangeItem(DtoModel):
    product_id: int = Field(gt=0)
    price: PriceChangeAmount
    old_price: PriceAmount
    min_price: PriceAmount
    currency_code: str


class OzonPriceChangePayload(DtoModel):
    prices: tuple[OzonPriceChangeItem]


class OzonPriceChangeError(OzonPayload):
    code: str
    message: str = Field(default="", max_length=OZON_PRICE_CHANGES.reason_max_length)


class OzonPriceChangeResult(OzonPayload):
    product_id: int = Field(gt=0)
    offer_id: str
    updated: StrictBool
    errors: tuple[OzonPriceChangeError, ...]


class OzonPriceChangeReceipt(OzonPayload):
    result: tuple[OzonPriceChangeResult, ...]


class OzonPriceChangeOperation(DtoModel):
    id: UUID
    user_id: int
    user_name: str
    request: OzonPriceChangeRequest
    state: OzonPriceChangeState
    created_at: AwareDatetime
    updated_at: AwareDatetime
    expires_at: AwareDatetime
    sent_at: AwareDatetime | None = None
    minimum_verified_at: AwareDatetime | None = None
    price_sent_at: AwareDatetime | None = None
    minimum_receipt: OzonPriceChangeReceipt | None = None
    evidence: OzonPriceChangeEvidence | None = None
    observed: OzonPriceChangeEvidence | None = None
    plan: OzonPriceChangePlan | None = None
    issue: OzonPriceChangeIssue | None = None
    receipt: OzonPriceChangeReceipt | None = None
    refreshed: PriceValues | None = None


class OzonPriceChangeView(DtoModel):
    id: UUID
    store: str
    article: str
    state: OzonPriceChangeState
    target_field: OzonPriceField
    target_price: PriceChangeAmount
    user_name: str | None = None
    plan: OzonPriceChangePlan | None = None
    observed: OzonPriceChangeEvidence | None = None
    issue: OzonPriceChangeIssue | None = None
    errors: tuple[OzonPriceChangeError, ...] = ()
    refreshed: PriceValues | None = None
    verification_deadline_at: AwareDatetime | None = None
    sent_at: datetime | None = None
    minimum_verified_at: datetime | None = None
    price_sent_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    expires_at: datetime


class OzonPriceChangeHistory(DtoModel):
    price_change_in_progress: bool
    items: tuple[OzonPriceChangeView, ...]


class OzonPriceChangeStart(DtoModel):
    view: OzonPriceChangeView
    start: bool
