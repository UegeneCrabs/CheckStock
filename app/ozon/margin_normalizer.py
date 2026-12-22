from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Final

from app.core.constants import OZON_MARGIN, OZON_SCENARIO
from app.dto.ozon_margin import OzonMarginDay, OzonMarginInputs, OzonMarginResult, OzonMarginSnapshot

_MONEY_QUANTUM: Final = Decimal(OZON_SCENARIO.money_quantum)
_MISSING_INPUTS: Final = OzonMarginInputs(unallocated_amount=None)


def money(value: Decimal | None) -> Decimal | None:
    return value.quantize(_MONEY_QUANTUM, ROUND_HALF_UP) if value is not None else None


def missing_unit_inputs(inputs: OzonMarginInputs) -> tuple[str, ...]:
    return tuple(key for key in type(inputs).model_fields if getattr(inputs, key) is None)


def unit_margin(inputs: OzonMarginInputs) -> OzonMarginResult:
    missing = missing_unit_inputs(inputs)
    if missing:
        return OzonMarginResult(missing=missing)
    price = money(inputs.seller_price)
    costs = sum((money(getattr(inputs, key)) or Decimal(0) for key in OZON_MARGIN.expense_fields), Decimal(0))
    margin = price - costs if price is not None else None
    purchase = money(inputs.purchase)
    return OzonMarginResult(
        margin=money(margin),
        margin_percent=money(margin / price * OZON_SCENARIO.percent_factor)
        if margin is not None and price is not None and price > 0
        else None,
        roi=money(margin / purchase * OZON_SCENARIO.percent_factor)
        if margin is not None and purchase is not None and purchase > 0
        else None,
    )


def expected_order_units(orders: int | Decimal | None, buyout: Decimal | None) -> Decimal | None:
    return (
        orders * buyout / OZON_SCENARIO.percent_factor if orders is not None and buyout is not None else None
    )


def advertising_per_unit(
    spend: Decimal | None, orders: int | Decimal | None, buyout: Decimal | None
) -> Decimal | None:
    if spend == 0:
        return Decimal(0)
    expected = expected_order_units(orders, buyout)
    return money(spend / expected) if spend is not None and expected is not None and expected > 0 else None


def day_margin(
    day: date,
    snapshot: OzonMarginSnapshot | None,
    orders: int | None,
    spend: Decimal | None,
    *,
    issues: tuple[str, ...] = (),
) -> OzonMarginDay:
    buyout = snapshot.buyout_percent if snapshot else None
    expected = (
        Decimal(0)
        if orders == 0
        else Decimal(orders) * buyout / OZON_SCENARIO.percent_factor
        if orders is not None and buyout is not None
        else None
    )
    advertising = advertising_per_unit(spend, Decimal(orders) if orders is not None else None, buyout)
    if snapshot is not None:
        rounded = {
            key: money(getattr(snapshot.inputs, key))
            for key in OzonMarginInputs.model_fields
            if key != "advertising_amount"
        }
        rounded["advertising_amount"] = advertising
        inputs = snapshot.inputs.model_copy(update=rounded)
    else:
        inputs = (
            _MISSING_INPUTS
            if advertising is None
            else _MISSING_INPUTS.model_copy(update={"advertising_amount": advertising})
        )
    result = unit_margin(inputs) if expected != 0 else None
    missing = list(result.missing) if result is not None else []
    if snapshot is None:
        missing.append(OZON_MARGIN.snapshot_missing)
    if orders is None:
        missing.append(OZON_MARGIN.orders_missing)
    if buyout is None and orders != 0:
        missing.append(OZON_MARGIN.buyout_missing)
    if spend is None:
        missing.append(OZON_MARGIN.advertising_missing)
    profit = None
    if expected == 0:
        profit = money(-spend) if spend is not None else None
        missing = [OZON_MARGIN.advertising_missing] if spend is None else []
    elif expected is not None and spend is not None and result is not None:
        baseline = (
            result
            if inputs.advertising_amount == 0
            else unit_margin(inputs.model_copy(update={"advertising_amount": Decimal(0)}))
        )
        if baseline.margin is not None:
            profit = money(baseline.margin * expected - spend)
    source_issues = snapshot.issues if snapshot else ()
    if expected == 0:
        source_issues = tuple(
            issue
            for issue in source_issues
            if issue not in (OZON_MARGIN.logistics_estimated, OZON_MARGIN.storage_estimated)
        )
    return OzonMarginDay(
        day=day,
        inputs=inputs,
        orders=orders,
        buyout_percent=buyout,
        advertising_spend=spend,
        expected_buyouts=expected,
        profit=profit,
        margin=result.margin if result is not None else None,
        margin_percent=result.margin_percent if result is not None else None,
        roi=result.roi if result is not None else None,
        purchase_value=money(inputs.purchase * expected)
        if inputs.purchase is not None and expected is not None
        else Decimal(0)
        if expected == 0
        else None,
        missing=tuple(dict.fromkeys(missing)),
        issues=tuple(dict.fromkeys(source_issues + issues)),
    )
