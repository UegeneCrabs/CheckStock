from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from types import MappingProxyType

from app.core.constants import OZON_CABINET, OZON_LOGISTICS, TIME, OzonBuyoutState
from app.dto.ozon_buyout import OzonBuyoutEvidence
from app.dto.ozon_cabinet import (
    OzonBuyoutProduct,
    OzonBuyoutSnapshot,
    OzonCabinetValues,
    OzonEffectiveBuyout,
    OzonEffectiveParameters,
    OzonFboCostBasis,
    OzonProductGoals,
)


def returned_quantities(evidence: OzonBuyoutEvidence, now: datetime) -> dict[str, int]:
    lines = {(line.order_key, line.line_key): line for line in evidence.lines}
    if len(lines) != len(evidence.lines):
        raise ValueError("Duplicate buyout order lines")
    replaced = {item.source_id for item in evidence.returns if item.source_id}
    quantities: dict[tuple[str, str], int] = {}
    returned: dict[str, int] = {}
    for item in evidence.returns:
        if item.id in replaced or item.type != OZON_LOGISTICS.client_return_type:
            continue
        if item.logistic.return_date is None or item.logistic.return_date > now:
            continue
        key = item.posting_number, item.product.sku
        line = lines.get(key)
        if line is None or line.article != item.product.offer_id:
            raise ValueError("Unmatched buyout return")
        quantity = quantities.get(key, 0) + item.product.quantity
        quantities[key] = quantity
        if quantity > line.sold_quantity:
            if line.sold_quantity == 0 and quantity <= line.cancelled_quantity:
                continue
            raise ValueError("Buyout returns exceed delivered quantity")
        returned[line.article] = returned.get(line.article, 0) + item.product.quantity
    return returned


def _confirmed_buyout(received: int, cancelled: int, returned: int) -> float | None:
    outcomes = received + cancelled
    if not outcomes:
        return None
    return round(
        (received - returned) / outcomes * OZON_CABINET.percent_factor, OZON_CABINET.percent_precision
    )


def buyout_snapshot(
    store: str, articles: tuple[str, ...], evidence: OzonBuyoutEvidence, now: datetime
) -> OzonBuyoutSnapshot:
    data = evidence.turnover
    returns = returned_quantities(evidence, now)
    today = now.astimezone(TIME.moscow_timezone).date()
    start = today - timedelta(days=OZON_CABINET.default_period_days)
    end = today - timedelta(days=1)
    dates = frozenset(start + timedelta(days=offset) for offset in range(OZON_CABINET.default_period_days))
    missing = dates - data.eligible_days.get(store, frozenset())
    products = []
    for article in sorted(set(articles) | {article for slug, article in data.products if slug == store}):
        days = tuple(day for day in data.products.get((store, article), ()) if day.day in dates)
        received = sum(day.received for day in days)
        cancelled = sum(day.cancelled_after for day in days)
        unknown = sum(day.unknown_cancelled for day in days)
        returned = returns.get(article, 0)
        if returned > received:
            raise ValueError("Buyout returns exceed cohort deliveries")
        products.append(
            OzonBuyoutProduct(
                article=article,
                fbo_ordered=sum(day.fbo_ordered for day in days),
                fbo_cancelled=sum(day.fbo_cancelled for day in days),
                received=received,
                cancelled=cancelled,
                unknown_cancelled=unknown,
                returned=returned,
                percent=_confirmed_buyout(received, cancelled, returned)
                if not missing and not unknown
                else None,
            )
        )
    return OzonBuyoutSnapshot(
        formula_version=OZON_CABINET.buyout_formula_version,
        store_slug=store,
        day=today,
        period_from=start,
        period_to=end,
        observed_at=now,
        products=tuple(products),
        state=OzonBuyoutState.PARTIAL if missing else OzonBuyoutState.AVAILABLE,
        missing_dates=tuple(sorted(missing)),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class BuyoutParameters:
    start: date
    end: date
    matches: bool
    state: OzonBuyoutState
    stale: bool
    observed_at: datetime | None
    error: str | None
    default_percent: float | None

    @classmethod
    def from_snapshot(
        cls,
        snapshot: OzonBuyoutSnapshot | None,
        now: datetime,
        default_percent: float | None,
        *,
        formula_version: int = OZON_CABINET.buyout_formula_version,
    ) -> "BuyoutParameters":
        today = now.astimezone(TIME.moscow_timezone).date()
        start = today - timedelta(days=OZON_CABINET.default_period_days)
        end = today - timedelta(days=1)
        matches = bool(
            snapshot
            and snapshot.formula_version == formula_version
            and snapshot.period_from == start
            and snapshot.period_to == end
        )
        return cls(
            start=start,
            end=end,
            matches=matches,
            state=snapshot.state if snapshot and matches else OzonBuyoutState.MISSING,
            stale=bool(
                snapshot
                and (
                    snapshot.error
                    or not matches
                    or (now - snapshot.observed_at).total_seconds() > OZON_CABINET.interval_seconds
                )
            ),
            observed_at=snapshot.observed_at if snapshot else None,
            error=snapshot.error if snapshot else None,
            default_percent=default_percent,
        )

    def resolve(self, item: OzonBuyoutProduct | None) -> OzonEffectiveBuyout:
        actual = item.percent if item else None
        unknown = item.unknown_cancelled if item else 0
        use_default = not unknown and (actual is None or actual == 0) and self.default_percent is not None
        percent = self.default_percent if use_default else actual
        if item and unknown and self.matches and self.state == OzonBuyoutState.AVAILABLE:
            percent = _confirmed_buyout(item.received, item.cancelled, item.returned)
        return OzonEffectiveBuyout(
            percent=percent,
            actual_percent=actual,
            unknown_cancelled=unknown,
            default_applied=use_default,
            state=OzonBuyoutState.PARTIAL if unknown else self.state,
            stale=self.stale,
            error=self.error,
            period_from=self.start,
            period_to=self.end,
            observed_at=self.observed_at,
            received=item.received if item else None,
            cancelled=item.cancelled if item else None,
            returned=item.returned if item else None,
            retained=item.received - item.returned if item else None,
        )


def effective_buyout(
    article: str,
    snapshot: OzonBuyoutSnapshot | None,
    now: datetime,
    default_percent: float | None = None,
    *,
    formula_version: int = OZON_CABINET.buyout_formula_version,
) -> OzonEffectiveBuyout:
    parameters = BuyoutParameters.from_snapshot(
        snapshot, now, default_percent, formula_version=formula_version
    )
    item = (
        next((item for item in snapshot.products if item.article == article), None)
        if snapshot and parameters.matches
        else None
    )
    return parameters.resolve(item)


class OzonCabinetParameters:
    def __init__(
        self, settings: OzonCabinetValues, snapshot: OzonBuyoutSnapshot | None, now: datetime
    ) -> None:
        self.drr = settings.goals.target_drr_percent
        self.roi = settings.goals.target_roi_percent
        self.roi_by_code: Mapping[str, float | None] = MappingProxyType(
            {code.value: value for code, value in settings.goals.target_roi_by_code.items()}
        )
        self.expenses = settings.expenses
        self.buyout = BuyoutParameters.from_snapshot(snapshot, now, settings.buyout.default_percent)
        self.default_buyout = self.buyout.resolve(None)
        self.products = MappingProxyType(
            {item.article: item for item in reversed(snapshot.products)}
            if snapshot and self.buyout.matches
            else {}
        )

    def logistics_buyout_percent(self, article: str) -> float | None:
        if self.buyout.state != OzonBuyoutState.AVAILABLE:
            return None
        return self.buyout.resolve(self.products.get(article)).percent

    def cost_basis(self, article: str) -> OzonFboCostBasis | None:
        item = self.products.get(article)
        if self.buyout.state != OzonBuyoutState.AVAILABLE:
            return None
        if item is None:
            return OzonFboCostBasis(ordered=0, cancelled=0, buyout_percent=self.default_buyout.percent)
        if item.fbo_ordered is None or item.fbo_cancelled is None:
            return None
        return OzonFboCostBasis(
            ordered=item.fbo_ordered,
            cancelled=item.fbo_cancelled,
            buyout_percent=self.buyout.resolve(item).percent,
        )

    def for_product(self, article: str, code: str | None, goals: OzonProductGoals) -> OzonEffectiveParameters:
        roi = self.roi_by_code.get(code) if code is not None else None
        item = self.products.get(article)
        return OzonEffectiveParameters(
            target_drr_percent=goals.target_drr_percent if goals.target_drr_percent is not None else self.drr,
            target_roi_percent=goals.target_roi_percent
            if goals.target_roi_percent is not None
            else roi
            if roi is not None
            else self.roi,
            expenses=self.expenses,
            buyout=self.buyout.resolve(item) if item is not None else self.default_buyout,
        )
