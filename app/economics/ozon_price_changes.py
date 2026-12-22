from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from app.core.constants import (
    OZON_PRICE_CHANGES,
    OZON_PRICES,
    OzonPriceCalculatorField,
    OzonPriceChangeIssue,
    OzonPriceSource,
    OzonPromotionStatus,
)
from app.dto.ozon_price_calculator import OzonPriceCalculation, OzonPriceCalculationRequest, OzonPriceEdit
from app.dto.ozon_price_changes import (
    OzonPriceChangeEvidence,
    OzonPriceChangeImpact,
    OzonPriceChangeOperation,
    OzonPriceChangePlan,
    OzonPriceChangeRequest,
)
from app.dto.ozon_prices import PriceIdentity, PriceObservation, PriceValues, SellerPriceItem, WebsiteEvidence
from app.dto.ozon_promotions import OzonPromotionItem
from app.economics.ozon_price_calculator import calculate
from app.economics.ozon_promotion_calculator import promotion_price_limit
from app.ozon.price_normalizer import seller_observation, website_observation


def ruble_price(value: Decimal) -> Decimal:
    return value.quantize(OZON_PRICE_CHANGES.ruble_quantum, rounding=ROUND_HALF_UP)


def confirmed_price(operation: OzonPriceChangeOperation, observed: SellerPriceItem) -> bool:
    prepared, original = operation.plan, operation.evidence
    if (
        prepared is None
        or original is None
        or observed.product_id != original.identity.id
        or observed.offer_id != original.identity.offer_id
        or observed.price.currency_code != prepared.currency
        or (prepared.changes_minimum and observed.price.min_price != prepared.min_price)
    ):
        return False
    if observed.price.price == prepared.price:
        return True
    result = operation.receipt.result if operation.receipt else ()
    return (
        prepared.currency == OZON_PRICE_CHANGES.currency
        and len(result) == 1
        and result[0].updated
        and not result[0].errors
        and result[0].product_id == observed.product_id
        and result[0].offer_id == observed.offer_id
        and observed.price.price != prepared.previous_price
        and observed.price.price == ruble_price(prepared.price)
    )


def observations(evidence: OzonPriceChangeEvidence) -> tuple[PriceObservation, ...]:
    now = evidence.received_at
    seller = seller_observation(evidence.prices, now)
    if evidence.promotions is None or not evidence.promotions.complete:
        return (seller,)
    websites = tuple(
        WebsiteEvidence(
            product_id=evidence.identity.id,
            action_id=item.action.id,
            source=OzonPriceSource.PRODUCTS
            if item.status == OzonPromotionStatus.PARTICIPATING
            else OzonPriceSource.CANDIDATES,
            received_at=now,
            prices=item.product.website_prices.prices_by_schema[scheme.value.upper()],
            scheme=scheme,
        )
        for item in evidence.promotions.items
        if item.product and item.product.website_prices
        for scheme in OZON_PRICES.website_schemes
        if scheme.value.upper() in item.product.website_prices.prices_by_schema
    )
    return (
        seller,
        website_observation(
            PriceIdentity(product_id=evidence.identity.id, offer_id=evidence.identity.offer_id), websites, now
        ),
    )


def price_values(evidence: OzonPriceChangeEvidence) -> PriceValues:
    return PriceValues.model_validate(
        {change.field.value: change.value for item in observations(evidence) for change in item.changes}
    )


def conditions(evidence: OzonPriceChangeEvidence) -> tuple[OzonPromotionItem, ...] | None:
    if evidence.promotions is None:
        return None
    return tuple(
        item.model_copy(
            update={
                "product": item.product.model_copy(
                    update={"website_prices": None, "price": None, "action_price": None}
                )
                if item.product
                else None
            }
        )
        for item in sorted(evidence.promotions.items, key=lambda item: item.action.id)
    )


def changed(before: OzonPriceChangeEvidence, after: OzonPriceChangeEvidence) -> bool:
    return (
        before.identity.id != after.identity.id
        or before.identity.offer_id != after.identity.offer_id
        or before.prices.price != after.prices.price
        or conditions(before) != conditions(after)
    )


def plan(request: OzonPriceChangeRequest, evidence: OzonPriceChangeEvidence) -> OzonPriceChangePlan | None:
    prices = evidence.prices.price
    if (
        prices.price is None
        or prices.old_price is None
        or prices.min_price is None
        or prices.currency_code is None
    ):
        return None
    values = price_values(evidence)
    prediction = calculate(
        OzonPriceCalculationRequest(
            values=OzonPriceCalculation(
                base_price=values.base_price.amount,
                seller_price=values.seller_price.amount,
                black_price=values.black_price.amount,
                green_price=values.green_price.amount,
            ),
            initialize=True,
            edits=(
                OzonPriceEdit(
                    field=OzonPriceCalculatorField(request.target_field.value), value=request.target_price
                ),
            )
            if not request.minimum_only
            else (),
        )
    )
    if prediction.base_price is None:
        return None
    price = (
        ruble_price(prediction.base_price)
        if prices.currency_code == OZON_PRICE_CHANGES.currency and not request.minimum_only
        else prediction.base_price
    )
    if price <= 0:
        return None
    if price != prediction.base_price:
        prediction = calculate(
            OzonPriceCalculationRequest(
                values=prediction,
                edits=(OzonPriceEdit(field=OzonPriceCalculatorField.BASE, value=price),),
            )
        )
    impacts: list[OzonPriceChangeImpact] = []
    for item in evidence.promotion_items:
        limit = promotion_price_limit(item.product) if item.product is not None else None
        impacts.append(
            OzonPriceChangeImpact(
                action_id=item.action.id,
                title=item.action.title,
                current_status=item.status,
                expected_participation=price <= limit.amount
                if limit is not None
                and limit.currency == prices.currency_code
                and item.action.is_voucher_action is False
                else None,
            )
        )
    return OzonPriceChangePlan(
        price=price,
        previous_price=prices.price,
        old_price=prices.old_price,
        min_price=request.new_min_price if request.new_min_price is not None else prices.min_price,
        previous_min_price=prices.min_price,
        currency=prices.currency_code,
        prediction=prediction,
        impacts=tuple(impacts),
        promotions_skipped=not request.requires_promotions,
        previous_prices=values,
    )


def issue(
    evidence: OzonPriceChangeEvidence, prepared: OzonPriceChangePlan | None, now: datetime
) -> OzonPriceChangeIssue | None:
    if evidence.identity.is_archived or evidence.identity.is_autoarchived:
        return OzonPriceChangeIssue.QUARANTINED
    if evidence.identity.is_archived is None or evidence.identity.is_autoarchived is None:
        return OzonPriceChangeIssue.INCOMPLETE
    if evidence.promotions is not None and not evidence.promotions.complete:
        return OzonPriceChangeIssue.INCOMPLETE
    if prepared is None:
        return OzonPriceChangeIssue.PRICE_UNAVAILABLE
    if prepared.currency != OZON_PRICE_CHANGES.currency:
        return OzonPriceChangeIssue.CURRENCY
    if prepared.changes_minimum and prepared.min_price > prepared.previous_price:
        return OzonPriceChangeIssue.MINIMUM_FIRST
    if prepared.price < prepared.min_price or (
        prepared.prediction.seller_price is not None and prepared.prediction.seller_price < prepared.min_price
    ):
        return OzonPriceChangeIssue.MIN_PRICE
    if prepared.old_price and prepared.price >= prepared.old_price:
        return OzonPriceChangeIssue.OLD_PRICE
    for item in evidence.promotion_items:
        if item.product and item.product.is_quarantined:
            return OzonPriceChangeIssue.QUARANTINED
        if (
            item.status == OzonPromotionStatus.PARTICIPATING
            and item.action.freeze_date
            and item.action.freeze_date <= now
            and prepared.price > prepared.previous_price
        ):
            return OzonPriceChangeIssue.FROZEN
    return None
