from collections.abc import Callable
from decimal import ROUND_HALF_UP, Decimal

from app.core.constants import OZON_PROMOTIONS, OZON_SCENARIO, OzonPriceCalculatorField
from app.dto.ozon_margin import OzonMarginResult
from app.dto.ozon_price_calculator import OzonPriceCalculation, OzonPriceCalculationRequest, OzonPriceEdit
from app.dto.ozon_promotions import (
    OzonActionProduct,
    OzonBoostSettings,
    OzonPromotionCalculation,
    OzonPromotionCalculationRequest,
    OzonPromotionMoney,
    OzonPromotionTableRequest,
    OzonPromotionTableRow,
)
from app.economics.ozon_calculator import recalculate


def boost_percent(request: OzonPromotionCalculationRequest, settings: OzonBoostSettings) -> Decimal | None:
    price = request.price
    minimum = request.product.price_min_elastic
    maximum = request.product.price_max_elastic
    limit = minimum or request.product.max_action_price
    if price is None or limit is None or limit.currency != request.currency:
        return None
    if (
        minimum is not None
        and maximum is not None
        and (minimum.currency != maximum.currency or minimum.amount < maximum.amount)
    ):
        return None
    if price <= 0 or price > limit.amount:
        return Decimal(0)
    if minimum is None and maximum is None:
        return settings.static_percent
    if minimum is None or maximum is None or minimum.currency != maximum.currency:
        return None
    if minimum.amount == maximum.amount:
        return settings.static_percent
    if price == minimum.amount:
        return settings.minimum_percent
    if price <= maximum.amount:
        return settings.maximum_percent
    if settings.minimum_percent is None or settings.maximum_percent is None:
        return None
    return (
        settings.minimum_percent
        + (minimum.amount - price)
        / (minimum.amount - maximum.amount)
        * (settings.maximum_percent - settings.minimum_percent)
    ).quantize(Decimal(OZON_SCENARIO.percent_quantum), ROUND_HALF_UP)


def eligible_price(request: OzonPromotionCalculationRequest) -> bool | None:
    limit = request.product.price_min_elastic or request.product.max_action_price
    if request.price is None or limit is None or limit.currency != request.currency:
        return None
    return 0 < request.price <= limit.amount


def result_at_price(
    request: OzonPromotionCalculationRequest,
    price_calculator: Callable[[OzonPriceCalculationRequest], OzonPriceCalculation],
) -> OzonMarginResult:
    if request.currency != OZON_PROMOTIONS.currency:
        raise ValueError("Unsupported promotion currency")
    prices = price_calculator(
        request.prices.model_copy(
            update={
                "edits": (OzonPriceEdit(field=OzonPriceCalculatorField.SELLER, value=request.price),),
            }
        )
    )
    values = request.values.model_copy(
        update={
            "seller_price": prices.seller_price,
            "buyer_price": prices.black_price,
            "wallet_price": prices.green_price,
            "commission_amount": prices.commission_amount,
        }
    )
    return recalculate(values).result


def calculate(
    request: OzonPromotionCalculationRequest,
    price_calculator: Callable[[OzonPriceCalculationRequest], OzonPriceCalculation],
    boost_settings: OzonBoostSettings,
) -> OzonPromotionCalculation:
    return OzonPromotionCalculation(
        result=result_at_price(request, price_calculator),
        eligible=eligible_price(request),
        boost_percent=boost_percent(request, boost_settings),
    )


def promotion_price_limit(product: OzonActionProduct, currency: str) -> OzonPromotionMoney | None:
    minimum, maximum = product.price_min_elastic, product.price_max_elastic
    limits = tuple(value for value in (minimum, product.max_action_price) if value is not None)
    if not limits or any(value.currency != currency for value in limits):
        return None
    if (minimum is None) != (maximum is None):
        return None
    if minimum and maximum and (minimum.currency != maximum.currency or maximum.amount > minimum.amount):
        return None
    return min(limits, key=lambda value: value.amount)


def calculate_table(
    table: OzonPromotionTableRequest,
    price_calculator: Callable[[OzonPriceCalculationRequest], OzonPriceCalculation],
    settings: OzonBoostSettings,
) -> tuple[OzonPromotionTableRow, ...]:
    rows = []
    results: dict[Decimal, OzonMarginResult] = {}
    for item in table.items:
        scenario = OzonPromotionCalculationRequest(
            product=item.product,
            price=table.prices.values.seller_price,
            currency=table.currency,
            values=table.values,
            prices=table.prices,
        )
        limit = promotion_price_limit(item.product, table.currency)
        result = None
        if limit and limit.currency == table.currency == OZON_PROMOTIONS.currency and limit.amount > 0:
            if limit.amount not in results:
                at_limit = scenario.model_copy(update={"price": limit.amount})
                results[limit.amount] = result_at_price(at_limit, price_calculator)
            result = results[limit.amount]
        price = scenario.price
        eligible = 0 < price <= limit.amount if limit is not None and price is not None else None
        boost = boost_percent(scenario, settings) if eligible else None
        if eligible is False:
            boost = Decimal(0)
        rows.append(
            OzonPromotionTableRow(
                action_id=item.action_id,
                limit=limit,
                eligible=eligible,
                boost_percent=boost,
                result=result,
            )
        )
    return tuple(rows)
