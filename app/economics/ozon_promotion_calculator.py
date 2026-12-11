from collections.abc import Callable
from decimal import ROUND_HALF_UP, Decimal, DecimalException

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
    limit = promotion_price_limit(request.product)
    if price is None or limit is None or limit.currency != request.currency:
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
    limit = promotion_price_limit(request.product)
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


def promotion_price_limit(product: OzonActionProduct) -> OzonPromotionMoney | None:
    minimum, maximum = product.price_min_elastic, product.price_max_elastic
    if (minimum is None) != (maximum is None):
        return None
    if (
        minimum is not None
        and maximum is not None
        and (minimum.currency != maximum.currency or maximum.amount > minimum.amount)
    ):
        return None
    return minimum if minimum is not None else product.max_action_price


def calculate_table(
    table: OzonPromotionTableRequest,
    price_calculator: Callable[[OzonPriceCalculationRequest], OzonPriceCalculation],
    settings: OzonBoostSettings,
) -> tuple[OzonPromotionTableRow, ...]:
    rows = []
    results: dict[Decimal, OzonMarginResult | None] = {}

    def cached_result(
        scenario: OzonPromotionCalculationRequest, price: Decimal | None
    ) -> OzonMarginResult | None:
        if (
            not table.include_results
            or price is None
            or price <= 0
            or table.currency != OZON_PROMOTIONS.currency
        ):
            return None
        if price not in results:
            try:
                results[price] = result_at_price(
                    scenario.model_copy(update={"price": price}), price_calculator
                )
            except (ValueError, DecimalException):
                results[price] = None
        return results[price]

    for item in table.items:
        scenario = OzonPromotionCalculationRequest(
            product=item.product,
            price=item.price if item.price is not None else table.prices.values.seller_price,
            currency=table.currency,
            values=table.values,
            prices=table.prices,
        )
        limit = promotion_price_limit(item.product)
        if limit is not None and limit.currency != table.currency:
            limit = None
        limit_price = limit.amount if limit is not None else None
        limit_result = cached_result(scenario, limit_price)
        eligible = eligible_price(scenario)
        boost = boost_percent(scenario, settings) if eligible else None
        if eligible is False:
            boost = Decimal(0)
        rows.append(
            OzonPromotionTableRow(
                action_id=item.action_id,
                limit=limit,
                eligible=eligible,
                boost_percent=boost,
                result=limit_result,
                roi_at_limit=limit_result.roi if limit_result is not None else None,
            )
        )
    return tuple(rows)
