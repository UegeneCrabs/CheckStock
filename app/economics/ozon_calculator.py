from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.core.constants import OZON_SCENARIO, OzonAdvertisingBasis, OzonScenarioBasis, OzonScenarioField
from app.dto.ozon_calculator import OzonCalculatorRequest, OzonCalculatorValues
from app.dto.ozon_margin import OzonMarginInputs
from app.economics.ozon_new_product_costs import estimate_logistics
from app.ozon.drr import advertising_drr, expected_turnover
from app.ozon.margin_normalizer import advertising_per_unit, expected_order_units, unit_margin


@dataclass(frozen=True, slots=True, kw_only=True)
class CalculationPair:
    percent: Decimal | None
    amount: Decimal | None


@dataclass(frozen=True, slots=True, kw_only=True)
class AdvertisingCosts(CalculationPair):
    per_unit: Decimal | None


def rounded(value: Decimal | None, *, percent: bool = False) -> Decimal | None:
    if value is None:
        return None
    return value.quantize(
        Decimal(OZON_SCENARIO.percent_quantum if percent else OZON_SCENARIO.money_quantum), ROUND_HALF_UP
    )


def pair(
    base: Decimal | None, percent: Decimal | None, amount: Decimal | None, basis: OzonScenarioBasis
) -> CalculationPair:
    if basis == OzonScenarioBasis.PERCENT:
        return CalculationPair(
            percent=percent,
            amount=rounded(base * percent / OZON_SCENARIO.percent_factor)
            if base is not None and percent is not None
            else None,
        )
    return CalculationPair(
        percent=rounded(amount / base * OZON_SCENARIO.percent_factor, percent=True)
        if amount is not None and base is not None and base > 0
        else None,
        amount=amount,
    )


def advertising(
    turnover: Decimal | None,
    buyout: Decimal | None,
    drr: Decimal | None,
    spend: Decimal | None,
    basis: OzonScenarioBasis,
) -> CalculationPair:
    if basis == OzonScenarioBasis.AMOUNT:
        return CalculationPair(
            amount=spend,
            percent=rounded(advertising_drr(spend, turnover, buyout), percent=True),
        )
    if buyout == 0 and drr is not None and drr != 0:
        raise ValueError("Nonzero DRR is incompatible with zero buyout")
    expected = expected_turnover(turnover, buyout)
    return CalculationPair(
        percent=drr,
        amount=rounded(drr * expected / OZON_SCENARIO.percent_factor)
        if drr is not None and expected is not None
        else None,
    )


def advertising_costs(
    values: OzonCalculatorValues,
    *,
    drr: Decimal | None,
    spend: Decimal | None,
    per_unit: Decimal | None,
    basis: OzonAdvertisingBasis,
) -> AdvertisingCosts:
    week = values.advertising_week
    units = week.net_order_units if week is not None else values.orders_count
    if basis == OzonAdvertisingBasis.PER_UNIT:
        expected = expected_order_units(units, values.buyout_percent)
        amount = rounded(per_unit * expected) if per_unit is not None and expected is not None else None
        return AdvertisingCosts(
            per_unit=per_unit,
            amount=amount,
            percent=rounded(advertising_drr(amount, values.turnover, values.buyout_percent), percent=True),
        )
    pair = advertising(values.turnover, values.buyout_percent, drr, spend, OzonScenarioBasis(basis.value))
    return AdvertisingCosts(
        percent=pair.percent,
        amount=pair.amount,
        per_unit=advertising_per_unit(pair.amount, units, values.buyout_percent),
    )


def recalculate(values: OzonCalculatorValues) -> OzonCalculatorValues:
    new_costs = values.new_product_costs
    logistics = (
        estimate_logistics(
            new_costs.logistics, values.seller_price, values.buyout_percent, values.new_logistics_overrides
        )
        if new_costs is not None and new_costs.logistics is not None
        else None
    )
    storage = new_costs.storage if new_costs is not None else None
    storage_amount = values.storage_amount
    if not values.storage_manual:
        if values.storage_fbs_only_zero:
            storage_amount = Decimal(0)
        elif storage is not None:
            storage_amount = rounded(storage.per_unit)
    other_breakdown = (
        tuple(
            item.model_copy(
                update={
                    "drr": advertising(
                        values.turnover, values.buyout_percent, None, item.amount, OzonScenarioBasis.AMOUNT
                    ).percent
                }
            )
            for item in values.other_breakdown
        )
        if values.other_breakdown is not None
        else None
    )
    other_spend = (
        sum((item.amount for item in other_breakdown if item.amount is not None), Decimal(0))
        if other_breakdown is not None
        else values.other_spend
    )
    other_drr = advertising(
        values.turnover, values.buyout_percent, None, other_spend, OzonScenarioBasis.AMOUNT
    ).percent
    acquiring = pair(
        values.wallet_price, values.acquiring_percent, values.acquiring_amount, values.acquiring_basis
    )
    team = pair(values.seller_price, values.team_percent, values.team_amount, values.team_basis)
    unallocated = pair(
        values.seller_price, values.unallocated_percent, values.unallocated_amount, values.unallocated_basis
    )
    clicks = advertising_costs(
        values,
        drr=values.click_drr,
        spend=values.click_spend,
        per_unit=values.click_per_unit,
        basis=values.click_basis,
    )
    orders = advertising_costs(
        values,
        drr=values.order_drr,
        spend=values.order_spend,
        per_unit=values.order_per_unit,
        basis=values.order_basis,
    )
    if values.vat_basis == OzonScenarioBasis.PERCENT:
        vat_amount = (
            Decimal(0)
            if values.vat_percent == 0
            else values.buyer_price * values.vat_percent / (OZON_SCENARIO.percent_factor + values.vat_percent)
            if values.buyer_price is not None and values.vat_percent is not None
            else None
        )
        vat = CalculationPair(percent=values.vat_percent, amount=rounded(vat_amount))
    else:
        if (
            values.vat_amount is not None
            and values.buyer_price is not None
            and values.vat_amount > 0
            and values.vat_amount >= values.buyer_price
        ):
            raise ValueError("VAT must be lower than buyer price")
        vat_base = (
            values.buyer_price - values.vat_amount
            if values.buyer_price is not None and values.vat_amount is not None
            else None
        )
        vat = pair(vat_base, values.vat_percent, values.vat_amount, values.vat_basis)
        vat_amount = vat.amount
    usn_base = (
        values.buyer_price - vat_amount if values.buyer_price is not None and vat_amount is not None else None
    )
    usn = (
        CalculationPair(percent=values.usn_percent, amount=Decimal(0))
        if values.usn_basis == OzonScenarioBasis.PERCENT and (values.usn_percent == 0 or usn_base == 0)
        else pair(usn_base, values.usn_percent, values.usn_amount, values.usn_basis)
    )
    calculated = OzonCalculatorValues.model_validate(
        values.model_dump()
        | {
            "acquiring_percent": acquiring.percent,
            "acquiring_amount": acquiring.amount,
            "team_percent": team.percent,
            "team_amount": team.amount,
            "unallocated_percent": unallocated.percent,
            "unallocated_amount": unallocated.amount,
            "vat_percent": vat.percent,
            "vat_amount": vat.amount,
            "usn_percent": usn.percent,
            "usn_amount": usn.amount,
            "click_drr": clicks.percent,
            "click_per_unit": clicks.per_unit,
            "click_spend": clicks.amount,
            "order_drr": orders.percent,
            "order_per_unit": orders.per_unit,
            "order_spend": orders.amount,
            "other_spend": other_spend,
            "other_drr": other_drr,
            "other_breakdown": other_breakdown,
            "new_logistics_estimate": logistics,
            "logistics_amount": rounded(logistics.total)
            if logistics is not None
            else values.logistics_amount,
            "storage_amount": storage_amount,
        }
    )
    spend = (
        clicks.amount + orders.amount + other_spend
        if clicks.amount is not None and orders.amount is not None and other_spend is not None
        else None
    )
    total_drr = (
        values.total_drr
        if values.total_drr_manual
        else advertising(
            values.turnover, values.buyout_percent, None, spend, OzonScenarioBasis.AMOUNT
        ).percent
    )
    if values.total_drr_manual:
        advertising_amount = (
            rounded(values.seller_price * total_drr / OZON_SCENARIO.percent_factor)
            if values.seller_price is not None and total_drr is not None
            else None
        )
    elif values.advertising_manual:
        advertising_amount = values.advertising_amount
    else:
        week = values.advertising_week
        weekly_spend = week.spend if week is not None else None
        if week is not None and week.other_spend is not None:
            weekly_spend = spend
        advertising_amount = (
            advertising_per_unit(
                weekly_spend,
                Decimal(week.orders_count) if week.orders_count is not None else None,
                values.buyout_percent,
            )
            if week is not None and week.usable_for_advertising
            else None
        )
    inputs = OzonMarginInputs.model_validate(
        {
            key: advertising_amount if key == "advertising_amount" else getattr(calculated, key)
            for key in OzonMarginInputs.model_fields
        }
    )
    return calculated.model_copy(
        update={
            "total_drr": total_drr,
            "advertising_amount": advertising_amount,
            "result": unit_margin(inputs),
        }
    )


def calculate(request: OzonCalculatorRequest) -> OzonCalculatorValues:
    values = request.values
    for edit in request.edits:
        changes: dict[str, object] = {edit.field.value: edit.value}
        if edit.field == OzonScenarioField.OTHER_SPEND:
            changes["other_breakdown"] = None
        if edit.field == OzonScenarioField.STORAGE:
            changes["storage_manual"] = edit.value is not None
        if edit.field == OzonScenarioField.LOGISTICS_AMOUNT:
            changes["logistics_cohorts"] = None
        if edit.field == OzonScenarioField.ADVERTISING_AMOUNT:
            changes["advertising_manual"] = True
            changes["total_drr_manual"] = False
        elif edit.field == OzonScenarioField.TOTAL_DRR:
            changes["total_drr_manual"] = True
            changes["advertising_manual"] = False
        elif edit.field == OzonScenarioField.BUYOUT:
            changes["advertising_manual"] = False
            if values.logistics_cohorts is not None:
                changes["logistics_amount"] = values.logistics_cohorts.per_unit(edit.value)
        if edit.field in (
            OzonScenarioField.BUYOUT,
            OzonScenarioField.CLICK_DRR,
            OzonScenarioField.CLICK_PER_UNIT,
            OzonScenarioField.CLICK_SPEND,
            OzonScenarioField.ORDER_DRR,
            OzonScenarioField.ORDER_PER_UNIT,
            OzonScenarioField.ORDER_SPEND,
            OzonScenarioField.OTHER_SPEND,
        ):
            changes["total_drr_manual"] = False
            changes["advertising_manual"] = False
        match edit.field:
            case OzonScenarioField.CLICK_DRR:
                changes["click_basis"] = OzonAdvertisingBasis.PERCENT
            case OzonScenarioField.CLICK_PER_UNIT:
                changes["click_basis"] = OzonAdvertisingBasis.PER_UNIT
            case OzonScenarioField.CLICK_SPEND:
                changes["click_basis"] = OzonAdvertisingBasis.AMOUNT
            case OzonScenarioField.ORDER_DRR:
                changes["order_basis"] = OzonAdvertisingBasis.PERCENT
            case OzonScenarioField.ORDER_PER_UNIT:
                changes["order_basis"] = OzonAdvertisingBasis.PER_UNIT
            case OzonScenarioField.ORDER_SPEND:
                changes["order_basis"] = OzonAdvertisingBasis.AMOUNT
            case OzonScenarioField.ACQUIRING_PERCENT | OzonScenarioField.ACQUIRING_AMOUNT:
                changes["acquiring_basis"] = (
                    OzonScenarioBasis.PERCENT
                    if edit.field == OzonScenarioField.ACQUIRING_PERCENT
                    else OzonScenarioBasis.AMOUNT
                )
            case OzonScenarioField.TEAM_PERCENT | OzonScenarioField.TEAM_AMOUNT:
                changes["team_basis"] = (
                    OzonScenarioBasis.PERCENT
                    if edit.field == OzonScenarioField.TEAM_PERCENT
                    else OzonScenarioBasis.AMOUNT
                )
            case OzonScenarioField.UNALLOCATED_PERCENT | OzonScenarioField.UNALLOCATED_AMOUNT:
                changes["unallocated_basis"] = (
                    OzonScenarioBasis.PERCENT
                    if edit.field == OzonScenarioField.UNALLOCATED_PERCENT
                    else OzonScenarioBasis.AMOUNT
                )
            case OzonScenarioField.VAT_PERCENT | OzonScenarioField.VAT_AMOUNT:
                changes["vat_basis"] = (
                    OzonScenarioBasis.PERCENT
                    if edit.field == OzonScenarioField.VAT_PERCENT
                    else OzonScenarioBasis.AMOUNT
                )
            case OzonScenarioField.USN_PERCENT | OzonScenarioField.USN_AMOUNT:
                changes["usn_basis"] = (
                    OzonScenarioBasis.PERCENT
                    if edit.field == OzonScenarioField.USN_PERCENT
                    else OzonScenarioBasis.AMOUNT
                )
        values = OzonCalculatorValues.model_validate(values.model_dump() | changes)
    return recalculate(values)
