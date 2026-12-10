from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Protocol

from app.core.constants import OzonHistoryPeriod, WarehouseGroup
from app.dto.orders import OzonOrderDayState
from app.dto.ozon_warehouses import (
    OzonWarehouseQuery,
    OzonWarehouses,
    WarehouseEvidence,
    WarehouseFigures,
    WarehouseRow,
    WarehouseSection,
)
from app.stock.fulfillment_names import normalize


class WarehouseReader(Protocol):
    async def load(self, query: OzonWarehouseQuery, today: date) -> WarehouseEvidence: ...


class OrderDaysReader(Protocol):
    async def days(
        self, stores: tuple[str, ...], start: date | None = None, end: date | None = None
    ) -> tuple[OzonOrderDayState, ...]: ...


@dataclass(slots=True)
class Balance:
    available: int | None = None
    week: int = 0
    fortnight: int = 0
    month: int = 0
    inbound: int = 0

    def period_orders(self) -> dict[OzonHistoryPeriod, int]:
        return {
            OzonHistoryPeriod.WEEK: self.week,
            OzonHistoryPeriod.FORTNIGHT: self.fortnight,
            OzonHistoryPeriod.MONTH: self.month,
        }

    def add(self, other: "Balance") -> None:
        if other.available is not None:
            self.available = (self.available or 0) + other.available
        self.week += other.week
        self.fortnight += other.fortnight
        self.month += other.month
        self.inbound += other.inbound


def figures(
    balance: Balance,
    group: WarehouseGroup,
    covered: dict[OzonHistoryPeriod, int],
    stock_confirmed: bool,
    inbound_complete: bool,
    attributed: bool,
    unassigned_orders: dict[OzonHistoryPeriod, int],
) -> WarehouseFigures:
    stock = balance.available
    if stock is None and stock_confirmed and group != WarehouseGroup.FULFILLMENT:
        stock = 0
    orders = {
        p: n if group != WarehouseGroup.FULFILLMENT and (n or covered[p] == p) else None
        for p, n in balance.period_orders().items()
    }
    coverage = {
        p: round(stock * p / units, 1)
        if stock is not None and units and attributed and not unassigned_orders.get(p)
        else None
        for p, units in orders.items()
    }
    month = OzonHistoryPeriod.MONTH
    inbound = (
        balance.inbound if group == WarehouseGroup.FBO and (inbound_complete or balance.inbound) else None
    )
    return WarehouseFigures(
        available=stock,
        orders=orders,
        inbound=inbound,
        coverage_days=coverage[month] if covered[month] == month else None,
        coverage_days_by_period=coverage,
    )


class OzonWarehouseService:
    def __init__(self, reader: WarehouseReader, orders: OrderDaysReader):
        self.reader = reader
        self.orders = orders

    async def read(self, query: OzonWarehouseQuery, today: date) -> OzonWarehouses:
        evidence = await self.reader.load(query, today)
        end = today - timedelta(days=1)
        states = await self.orders.days((query.store,), today - timedelta(days=OzonHistoryPeriod.MONTH), end)
        return warehouse_result(evidence, states, today, end)


def warehouse_result(
    evidence: WarehouseEvidence, states: tuple[OzonOrderDayState, ...], today: date, end: date
) -> OzonWarehouses:
    days = {(s.scheme, s.day) for s in states if s.ok and s.listed and s.finalized}
    groups: dict[WarehouseGroup, dict[tuple[str | None, bool], Balance]] = {
        group: defaultdict(Balance) for group in WarehouseGroup
    }

    names: dict[tuple[WarehouseGroup, str], str] = {}

    def name(group: WarehouseGroup, raw: str | None) -> str | None:
        if not raw or not raw.strip():
            return None
        value = raw.strip()
        if group == WarehouseGroup.FBS:
            value = evidence.seller_names.get(normalize(value), value)
        return names.setdefault((group, value.casefold()), value)

    for item in evidence.stock:
        cell = groups[item.group][name(item.group, item.name), False]
        cell.available = (cell.available or 0) + item.quantity
    for row in evidence.orders:
        cell = groups[row.group][name(row.group, row.name), False]
        cell.week += row.week
        cell.fortnight += row.fortnight
        cell.month += row.month
    for incoming in evidence.incoming:
        location = incoming.warehouse if incoming.cluster else name(WarehouseGroup.FBO, incoming.warehouse)
        groups[WarehouseGroup.FBO][location, incoming.cluster].inbound += incoming.quantity

    sections = []
    for group, locations in groups.items():
        covered = {
            p: sum((group.value, today - timedelta(days=n)) in days for n in range(1, p + 1))
            for p in OzonHistoryPeriod
        }
        total = Balance()
        rows = []
        unassigned = locations.get((None, False))
        unassigned_orders = unassigned.period_orders() if unassigned else {}
        for (warehouse, cluster), balance in locations.items():
            total.add(balance)
            if not any((balance.available, balance.month, balance.inbound)):
                continue
            values = figures(
                balance,
                group,
                covered,
                evidence.stock_confirmed and not (unassigned and unassigned.available),
                evidence.inbound_complete,
                bool(warehouse and not cluster),
                unassigned_orders,
            )
            if cluster:
                values = values.model_copy(
                    update={"available": None, "orders": dict.fromkeys(OzonHistoryPeriod)}
                )
            rows.append(WarehouseRow(warehouse=warehouse, cluster=cluster, **values.model_dump()))
        rows.sort(
            key=lambda r: (
                r.warehouse is None,
                r.cluster,
                -(r.available or 0),
                (r.warehouse or "").casefold(),
            )
        )
        sections.append(
            WarehouseSection(
                group=group,
                rows=tuple(rows),
                covered_days=covered,
                total=figures(
                    total, group, covered, evidence.stock_confirmed, evidence.inbound_complete, True, {}
                ),
            )
        )
    return OzonWarehouses(
        period_to=end,
        stock_checked_at=evidence.stock_checked_at,
        inbound_updated_at=evidence.inbound_updated_at,
        inbound_complete=evidence.inbound_complete,
        groups=tuple(sections),
    )
