from dataclasses import dataclass
from datetime import date

from pydantic import Field

from app.core.constants import OzonHistoryPeriod, WarehouseGroup
from app.dto.common import DtoModel


class OzonWarehouseQuery(DtoModel):
    store: str = Field(min_length=1)
    article: str = Field(min_length=1)


class WarehouseFigures(DtoModel):
    available: int | None
    orders: dict[OzonHistoryPeriod, int | None]
    inbound: int | None
    coverage_days: float | None
    coverage_days_by_period: dict[OzonHistoryPeriod, float | None]


class WarehouseRow(WarehouseFigures):
    warehouse: str | None
    cluster: bool = False


class WarehouseSection(DtoModel):
    group: WarehouseGroup
    rows: tuple[WarehouseRow, ...]
    total: WarehouseFigures
    covered_days: dict[OzonHistoryPeriod, int]


class OzonWarehouses(DtoModel):
    period_to: date
    stock_checked_at: str | None
    inbound_updated_at: str | None
    inbound_complete: bool
    groups: tuple[WarehouseSection, ...]


@dataclass(frozen=True, slots=True)
class StockAtWarehouse:
    group: WarehouseGroup
    name: str
    quantity: int


@dataclass(frozen=True, slots=True)
class WarehouseOrders:
    group: WarehouseGroup
    name: str | None
    week: int
    fortnight: int
    month: int


@dataclass(frozen=True, slots=True)
class IncomingStock:
    warehouse: str | None
    cluster: bool
    quantity: int


@dataclass(frozen=True, slots=True)
class WarehouseEvidence:
    stock: tuple[StockAtWarehouse, ...]
    stock_confirmed: bool
    stock_checked_at: str | None
    orders: tuple[WarehouseOrders, ...]
    incoming: tuple[IncomingStock, ...]
    inbound_complete: bool
    inbound_updated_at: str | None
    seller_names: dict[str, str]
