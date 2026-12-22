"""Separate YM goals and target-price solver using the existing YM calculator."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.core.domain import MOSCOW_TIMEZONE
from app.core.stores import StoreSlug
from app.dto.identity import User
from app.dto.unit_economics_1c import DEFAULT_TARGET_ROI_BY_CODE, UnitEconomics1CProductTargetRequest
from app.dto.yandex_economics import EconomicsResult, EconomicsValues, StoredValues
from app.economics.report_cache import reports_cache, user_key
from app.economics.report_sources import ReportSources
from app.repositories import yandex_economics as repository
from app.yandex import economics
from app.yandex.economics_advertising import apply_calculator_drr, product_drr, weekly_history
from app.yandex.economics_calculation import calculate, money
from app.yandex.economics_models import EconomicsState

TARGET_SCOPE = "REPORT_TARGETS"
DEFAULTS = {
    "target_drr_percent": 8.0,
    "target_roi_percent": 50.0,
    "target_roi_by_code": DEFAULT_TARGET_ROI_BY_CODE,
}


def save_goals(store, article, changes, revision, actor):
    return repository.save_settings(store, article, TARGET_SCOPE, changes, revision, actor)


@dataclass(frozen=True, slots=True)
class TargetSolution:
    values: StoredValues
    calculation: EconomicsResult


def solve(values: StoredValues, drr: float, roi: float) -> TargetSolution:
    """Keep costs/discounts; find the minimum kopeck price reaching the target ROI."""
    seller, buyer, pay = values.seller_price, values.buyer_price, values.pay_price
    if not seller or not buyer or buyer > seller:
        raise ValueError("Нет корректной пары цен до СПП и с СПП.")
    purchase = values.purchase_price
    if not purchase or purchase <= 0:
        raise ValueError("Нет положительной закупочной стоимости для расчёта ROI.")
    ratio = Decimal(str(buyer)) / Decimal(str(seller))
    pay_ratio = Decimal(str(pay)) / Decimal(str(seller)) if pay and pay <= buyer else None
    target = Decimal(str(purchase)) * Decimal(str(roi)) / 100

    scenario = values.model_dump(exclude_unset=True)

    def set_price(cents: int) -> None:
        price = Decimal(cents) / 100
        scenario.update(
            seller_price=float(price),
            buyer_price=money(price * ratio),
            pay_price=money(price * pay_ratio) if pay_ratio is not None else None,
        )
        apply_calculator_drr(scenario, {}, {}, {"plan_drr": drr})

    def margin_at(cents: int) -> Decimal:
        set_price(cents)
        result = calculate(scenario, precise=True)
        if result["margin"] is None:
            raise ValueError(" ".join(result["messages"]))
        return result["margin"]

    low, high = 1, 100_000_000_000
    if margin_at(high) < target:
        raise ValueError("Цель недостижима в пределах 1 млрд ₽: уменьшите ДРР или расходы.")
    while low < high:
        middle = (low + high) // 2
        if margin_at(middle) >= target:
            high = middle
        else:
            low = middle + 1
    set_price(low)
    return TargetSolution(
        StoredValues.model_validate(scenario), EconomicsResult.model_validate(calculate(scenario))
    )


class TargetProduct(BaseModel):
    store_slug: str
    store_name: str
    article: str
    name: str
    image_url: str | None
    manager: str | None
    code: str | None
    orders_amount: float | None


class TargetProductHistory(TargetProduct):
    margin_complete: bool
    margin_missing_days: list[str]
    roi: float | None


class TargetAdvertising(BaseModel):
    model_config = ConfigDict(extra="allow")
    complete: bool
    days: int
    missing_orders_dates: list[str]
    drr: float | None
    message: str


@dataclass(frozen=True, slots=True)
class TargetGoal:
    drr: float
    roi: float
    cabinet_drr: float
    cabinet_roi: float
    overridden: bool
    revision: int


class TargetPriceRow(TargetProduct):
    current_price: float | None
    current_drr: float | None
    current_roi: float | None
    target_price: float | None
    target_retail_price: float | None
    target_spp_price: float | None
    target_actual_roi: float | None
    target_drr: float
    target_roi: float
    cabinet_target_drr: float
    cabinet_target_roi: float
    target_overridden: bool
    target_revision: int
    weekly: TargetAdvertising
    current_drr_warnings: list[str]
    current_drr_notes: list[str]
    current_warnings: list[str]
    current_notes: list[str]
    target_warnings: list[str]
    calculator_values: StoredValues
    source_values: StoredValues
    target_advertising_rub: float | None = None
    target_calculation: EconomicsResult | None = None


class TargetPriceReport(BaseModel):
    ok: bool
    marketplace: Literal["YANDEX MARKET"]
    period_from: str
    period_to: str
    rows: list[TargetPriceRow]


def calculate_row(
    row: TargetProductHistory,
    state: EconomicsState,
    goal: TargetGoal,
    weekly: TargetAdvertising,
) -> TargetPriceRow:
    values = state.values
    notes = []
    if not weekly.complete:
        notes.append(f"Разбивка рекламы загружена за {weekly.days} из 7 дней.")
        if weekly.missing_orders_dates:
            notes.append("Не загружены заказы за " + ", ".join(weekly.missing_orders_dates) + ".")
    if not row.margin_complete:
        notes.append("История прибыли неполная: " + ", ".join(row.margin_missing_days))
    if state.tariff.approximate:
        notes.append("Используется последний сохранённый тариф ЯМ.")
    result = TargetPriceRow(
        **row.model_dump(include=set(TargetProduct.model_fields)),
        current_price=values.pay_price,
        current_drr=weekly.drr,
        current_roi=row.roi,
        target_price=None,
        target_retail_price=None,
        target_spp_price=None,
        target_actual_roi=None,
        target_drr=goal.drr,
        target_roi=goal.roi,
        cabinet_target_drr=goal.cabinet_drr,
        cabinet_target_roi=goal.cabinet_roi,
        target_overridden=goal.overridden,
        target_revision=goal.revision,
        weekly=weekly,
        current_drr_warnings=[weekly.message] if weekly.message else [],
        current_drr_notes=notes,
        current_warnings=[],
        current_notes=notes,
        target_warnings=list(notes),
        calculator_values=values,
        source_values=values,
    )
    if not values.pay_price or values.pay_price > (values.buyer_price or 0):
        result.target_warnings.append("Нет корректной цены с Яндекс Пэй: цена с Пэй не рассчитана.")
    try:
        solution = solve(values, goal.drr, goal.roi)
    except ValueError as error:
        result.target_warnings.append(str(error))
        return result
    result.target_price = solution.values.pay_price
    result.target_retail_price = solution.values.seller_price
    result.target_spp_price = solution.values.buyer_price
    result.target_actual_roi = solution.calculation.roi
    result.target_advertising_rub = solution.calculation.costs.advertising
    result.calculator_values = solution.values
    result.target_calculation = solution.calculation
    return result


def load(
    stores: tuple[StoreSlug, ...],
    user: User | None,
    *,
    article: str = "",
    overrides: UnitEconomics1CProductTargetRequest | None = None,
    scenario: EconomicsValues | None = None,
    today: date | None = None,
) -> TargetPriceReport:
    today = today or datetime.now(MOSCOW_TIMEZONE).date()
    return reports_cache.get(
        (
            "ym-target",
            tuple(stores),
            user_key(user),
            today,
            article,
            overrides.model_dump_json(exclude={"article"}) if overrides is not None else None,
            scenario.model_dump_json(exclude_none=True) if scenario is not None else None,
        ),
        lambda: _load(stores, user, article=article, overrides=overrides, scenario=scenario, today=today),
    )


def _load(
    stores: tuple[StoreSlug, ...],
    user: User | None,
    *,
    article: str,
    overrides: UnitEconomics1CProductTargetRequest | None,
    scenario: EconomicsValues | None,
    today: date,
) -> TargetPriceReport:
    from app.economics.yandex.reports import load_rows

    start, end = today - timedelta(days=7), today - timedelta(days=1)
    sources = ReportSources()
    report = load_rows(
        stores,
        user,
        start,
        end,
        today=today,
        article=article,
        for_target_price=True,
        sources=sources,
    )
    caches = {store: economics.context(store, sources=sources, include_day_inputs=False) for store in stores}
    histories = {store: weekly_history(store, today, sources=sources) for store in stores}
    states = {(entry.store_slug, entry.article): entry.state for entry in report.states}
    settings = {
        (store, entry.article): entry
        for store, cache in caches.items()
        for entry in cache.settings
        if entry.scheme == TARGET_SCOPE
    }
    rows = []
    for row in report.rows:
        store, sku = row.store_slug, row.article
        if article and sku != article:
            continue
        state = (
            economics.effective(
                store, sku, "FBY", state_cache=caches[store], estimate_tariff=True, scenario=scenario
            )
            if scenario is not None
            else states[store, sku]
        )
        cabinet = settings.get((store, ""))
        defaults = cabinet.values if cabinet else StoredValues()
        cabinet_drr = (
            defaults.target_drr_percent
            if defaults.target_drr_percent is not None
            else DEFAULTS["target_drr_percent"]
        )
        default_roi = (
            defaults.target_roi_percent
            if defaults.target_roi_percent is not None
            else DEFAULTS["target_roi_percent"]
        )
        rates = (
            {rate.code: rate.percent for rate in defaults.target_roi_by_code}
            if defaults.target_roi_by_code is not None
            else DEFAULT_TARGET_ROI_BY_CODE
        )
        cabinet_roi = rates.get(row.code or "", default_roi)
        saved = settings.get((store, sku))
        saved_goals = saved.values if saved else StoredValues()
        requested = overrides or saved_goals
        goal = TargetGoal(
            drr=requested.target_drr_percent if requested.target_drr_percent is not None else cabinet_drr,
            roi=requested.target_roi_percent if requested.target_roi_percent is not None else cabinet_roi,
            cabinet_drr=cabinet_drr,
            cabinet_roi=cabinet_roi,
            overridden=bool(saved_goals.model_fields_set),
            revision=saved.revision if saved else 0,
        )
        weekly = TargetAdvertising.model_validate(
            product_drr(histories[store], sku, state.values.buyout_percent).model_dump(exclude_unset=True)
        )
        rows.append(
            calculate_row(TargetProductHistory.model_validate(row, from_attributes=True), state, goal, weekly)
        )
    return TargetPriceReport(
        ok=True,
        marketplace="YANDEX MARKET",
        period_from=start.isoformat(),
        period_to=end.isoformat(),
        rows=rows,
    )
