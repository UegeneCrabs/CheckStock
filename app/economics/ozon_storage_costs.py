from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Self

from app.core.constants import OZON_MARGIN, OZON_ORDERS, OZON_STORAGE, TIME, OzonStorageState
from app.dto.orders import OzonOrderStateEvidence
from app.dto.ozon_economics import OzonTurnoverData
from app.dto.ozon_margin import OzonMarginSnapshot
from app.dto.ozon_new_product_costs import OzonNewStorageEstimate
from app.dto.ozon_newness import OzonNewness
from app.dto.ozon_storage import StorageData, StoragePeriod, StorageSnapshot
from app.ozon.margin_normalizer import money
from app.ozon.newness import classify


def storage_order_start(day: date) -> date:
    return day - timedelta(days=OZON_ORDERS.window_days - 1)


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageCost:
    data: StorageData
    estimate: OzonNewStorageEstimate | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageReportCosts:
    products: Mapping[str, StorageSnapshot]
    free: frozenset[str]
    estimate: OzonNewStorageEstimate | None

    @classmethod
    def build(cls, period: StoragePeriod, rows: tuple[StorageSnapshot, ...]) -> Self:
        days = tuple(period.start + timedelta(days=n) for n in range(OZON_STORAGE.window_days))
        expenses = Decimal(0)
        expected = Decimal(0)
        complete = True
        known = True
        free = set()
        for item in rows:
            detailed = item.report_days == days and tuple(d.day for d in item.days) == days
            if item.state == OzonStorageState.PARTIAL or not detailed and (item.days or item.report_days):
                complete = False
            if detailed and not item.expenses and not any(d.expenses for d in item.days):
                free.add(item.article)
            units = item.cost_basis.expected_units if item.cost_basis else None
            if units is None:
                known = False
            else:
                expected += units
            expenses += item.expenses
        return cls(
            products={row.article: row for row in rows},
            free=frozenset(free) if complete else frozenset(),
            estimate=OzonNewStorageEstimate(period=period, expenses=expenses, expected_units=expected)
            if complete and known and expected > 0
            else None,
        )


def confirmed_windows(
    orders: OzonTurnoverData, states: OzonOrderStateEvidence, today: date, now: datetime
) -> frozenset[tuple[str, date]]:
    result = set()
    for store, eligible in orders.eligible_days.items():
        days = set(eligible.intersection(orders.confirmed_days.get(store, ())))
        days.discard(today)
        if today in eligible and all(
            (state := states.by_key.get((store, today, scheme))) is not None
            and state.attempted_at.tzinfo is not None
            and state.attempted_at.astimezone(TIME.moscow_timezone).date() == today
            and state.attempted_at <= now
            for scheme in OZON_ORDERS.schemes
        ):
            days.add(today)
        consecutive = 0
        previous = None
        for day in sorted(days):
            consecutive = consecutive + 1 if previous and (day - previous).days == 1 else 1
            if consecutive >= OZON_ORDERS.window_days:
                result.add((store, day))
            previous = day
    return frozenset(result)


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageReports:
    calendar: Mapping[tuple[str, date], StorageData]
    reports: Mapping[tuple[str, date], StorageReportCosts]

    def data(self, store: str, article: str, day: date) -> StorageData:
        data = self.calendar.get((store, day))
        if data is None or data.report_period is None:
            return data or StorageData()
        item = self.reports[store, data.report_period.day].products.get(article)
        return data.model_copy(update={"snapshot": item}) if item is not None else data


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageCosts:
    history: StorageReports
    orders: OzonTurnoverData
    confirmed: frozenset[tuple[str, date]]
    newness: Mapping[tuple[str, str], OzonNewness]

    def _only_fbs(self, store: str, article: str, day: date) -> bool:
        if (store, day) not in self.confirmed:
            return False
        start = storage_order_start(day)
        fbs = False
        for row in self.orders.products.get((store, article), ()):
            if start <= row.day <= day:
                if row.fbo_ordered:
                    return False
                if row.fbs_ordered > 0:
                    fbs = True
        return fbs

    def resolve(self, store: str, article: str, day: date) -> StorageCost:
        data = self.history.data(store, article, day)
        if data.report_period is None or data.snapshot is not None and data.snapshot.per_unit is not None:
            return StorageCost(data=data)
        report = self.history.reports[store, data.report_period.day]
        if article in report.free and self._only_fbs(store, article, day):
            return StorageCost(data=data.model_copy(update={"fbs_only_zero": True}))
        age = self.newness.get((store, article))
        if report.estimate and age and classify(day, age.first_order_day, age.first_stock_day).is_new:
            return StorageCost(data=data, estimate=report.estimate)
        return StorageCost(data=data)

    def apply(self, snapshot: OzonMarginSnapshot) -> OzonMarginSnapshot:
        if snapshot.inputs.storage_amount is not None:
            return snapshot
        store, article, day = snapshot.store_slug, snapshot.article, snapshot.day
        cost = self.resolve(store, article, day)
        issues = snapshot.issues
        if cost.data.fbs_only_zero:
            amount = Decimal(0)
        elif cost.estimate is not None:
            if not snapshot.buyout_percent or not any(
                row.day == day and row.ordered + row.cancelled > 0
                for row in self.orders.products.get((store, article), ())
            ):
                return snapshot
            amount = cost.estimate.per_unit
            issues = (*issues, OZON_MARGIN.storage_estimated)
        elif cost.data.snapshot and cost.data.snapshot.per_unit is not None:
            amount = cost.data.snapshot.per_unit
        else:
            return snapshot
        return snapshot.model_copy(
            update={
                "inputs": snapshot.inputs.model_copy(update={"storage_amount": money(amount)}),
                "issues": issues,
            }
        )
