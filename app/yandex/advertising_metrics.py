"""Advertising bases for Yandex offers and cabinet totals."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TypedDict

from app.yandex.order_basis import drr_percent, net_amount, net_count

BREAKDOWN_SOURCE = "advertising_breakdown"
SHELF_SOURCE = "advertising_shelves"
SALES = "sales_boost"
IMPRESSIONS = "impressions_boost"
SHELVES = "shelves"


class FormatMetrics(TypedDict):
    spend: float
    impressions: int
    clicks: int
    ordered: int | None
    attributed_amount: float | None
    attributed_delivered: int | None
    delivered: int | None
    delivered_amount: float | None
    title: str
    campaigns: list[str]


@dataclass(slots=True)
class AdvertisingBasis:
    sales_spend: float = 0.0
    sales_revenue: float = 0.0
    boosted_deliveries: int = 0
    deliveries: int = 0
    impression_spend: float = 0.0
    order_amount: float = 0.0
    order_count: int = 0
    sales_missing: bool = False
    delivery_missing: bool = False
    orders_missing: bool = False

    def add_advertising(self, row: dict, *, orders_loaded: bool) -> None:
        sales: FormatMetrics | None = row.get(SALES)
        if sales:
            self.sales_spend += sales["spend"]
            revenue = sales["attributed_amount"]
            delivered = sales["attributed_delivered"]
            self.sales_missing |= sales["spend"] > 0 and revenue is None
            self.delivery_missing |= sales["spend"] > 0 and delivered is None
            self.sales_revenue += revenue or 0
            self.boosted_deliveries += delivered or 0
            self.deliveries += sales["delivered"] or 0
        impressions: FormatMetrics | None = row.get(IMPRESSIONS)
        if impressions:
            self.impression_spend += impressions["spend"]
            self.orders_missing |= impressions["spend"] > 0 and not orders_loaded

    def ratios(self, buyout: float | None) -> tuple[float | None, float | None, float | None]:
        revenue = self.order_amount * buyout / 100 if buyout is not None else None
        sales_drr = drr_percent(self.sales_spend, self.sales_revenue)
        impressions_drr = 0.0 if self.impression_spend == 0 else drr_percent(self.impression_spend, revenue)
        return (
            None if self.sales_missing else sales_drr,
            None if self.orders_missing else impressions_drr,
            combined_drr(
                self.sales_spend,
                None if self.sales_missing else sales_drr,
                self.impression_spend,
                None if self.orders_missing else impressions_drr,
            ),
        )

    def per_delivery(self, buyout: float | None) -> float | None:
        sales = per_unit(self.sales_spend, self.boosted_deliveries)
        impressions = per_unit(
            self.impression_spend, self.order_count * buyout / 100 if buyout is not None else 0
        )
        if sales is None or impressions is None or self.delivery_missing or self.orders_missing:
            return None
        return sales + impressions


def per_unit(spend: float, count: float) -> float | None:
    return spend / count if count > 0 else 0.0 if spend == 0 else None


def combined_drr(
    sales_spend: float,
    sales_drr: float | None,
    impression_spend: float,
    impressions_drr: float | None,
) -> float | None:
    active = [
        ratio for spend, ratio in ((sales_spend, sales_drr), (impression_spend, impressions_drr)) if spend > 0
    ]
    if any(ratio is None for ratio in active):
        return None
    return round(sum(ratio for ratio in active if ratio is not None) / len(active), 2) if active else 0.0


def offer_bases(
    advertising: Iterable[dict], orders: Iterable[dict], breakdown_days: set[str], order_days: set[str]
) -> dict[str, AdvertisingBasis]:
    bases: defaultdict[str, AdvertisingBasis] = defaultdict(AdvertisingBasis)
    for row in advertising:
        day = row.get("day")
        if day in breakdown_days:
            bases[row["article"]].add_advertising(row, orders_loaded=day in order_days)
    both = breakdown_days & order_days
    for row in orders:
        if row["day"] in both:
            basis = bases[row["article"]]
            basis.order_amount += net_amount(row)
            basis.order_count += net_count(row)
    return dict(bases)


def total_offer_basis(rows: Iterable[dict]) -> dict:
    covered = [row for row in rows if row.get("sales_spend") is not None]
    if not covered:
        return {}
    sales_spend = sum(row["sales_spend"] for row in covered)
    sales_revenue = sum(row["sales_revenue"] for row in covered)
    impressions_spend = sum(row["impression_spend"] for row in covered)
    impressions_amount = sum(row["impressions_order_basis"] for row in covered)
    sales_drr = (
        None if any(row["sales_drr"] is None for row in covered) else drr_percent(sales_spend, sales_revenue)
    )
    impressions_drr = (
        None
        if any(row["impressions_drr"] is None for row in covered)
        else drr_percent(impressions_spend, impressions_amount)
    )
    return {
        "sales_spend": sales_spend,
        "sales_revenue": sales_revenue,
        "sales_drr": sales_drr,
        "impression_spend": impressions_spend,
        "impressions_order_basis": impressions_amount,
        "impressions_drr": impressions_drr,
        "drr": combined_drr(sales_spend, sales_drr, impressions_spend, impressions_drr),
    }
