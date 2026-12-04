"""Advertising report assembled from the same daily caches as YM economics."""

from dataclasses import dataclass, field
from datetime import date

from app.core.stores import STORES
from app.dto.identity import User
from app.economics.wb.calculations import resolve_buyout_percent
from app.economics.yandex import reports
from app.repositories import unit_economics_yandex as metrics
from app.yandex.advertising_metrics import (
    BREAKDOWN_SOURCE,
    IMPRESSIONS,
    SALES,
    SHELF_SOURCE,
    SHELVES,
    combined_drr,
    offer_bases,
)

FORMATS = {SALES: "Буст продаж", IMPRESSIONS: "Буст показов", SHELVES: "Полки"}


@dataclass(slots=True)
class Metrics:
    spend: float | None = 0.0
    impressions: int | None = 0
    clicks: int | None = 0
    ordered: int | None = 0
    delivered: int | None = 0
    attributed_amount: float | None = 0.0
    delivered_amount: float | None = 0.0
    title: str = ""
    campaigns: set[str] = field(default_factory=set)

    def add(self, row: dict) -> None:
        for key in (
            "spend",
            "impressions",
            "clicks",
            "ordered",
            "delivered",
            "attributed_amount",
            "delivered_amount",
        ):
            current, value = getattr(self, key), row.get(key)
            setattr(self, key, current + value if current is not None and value is not None else None)
        self.campaigns.update(row.get("campaigns") or ())
        if not self.title:
            self.title = row.get("title") or ""

    def values(self, *, kind: str) -> dict:
        return {
            "spend": round(self.spend, 2) if self.spend is not None else None,
            "impressions": self.impressions,
            "clicks": self.clicks,
            "ordered": self.ordered,
            "delivered": self.delivered,
            "attributed_amount": round(self.attributed_amount, 2)
            if self.attributed_amount is not None
            else None,
            "delivered_amount": self.delivered_amount,
            "ctr": _ratio(self.clicks, self.impressions, 100),
            "cpo": _ratio(self.spend, self.ordered),
            "cpm": _ratio(self.spend, self.impressions, 1000),
            "revenue_share": _ratio(self.attributed_amount, self.delivered_amount, 100)
            if kind == SALES
            else None,
            "campaigns": sorted(self.campaigns, key=str.casefold),
        }


def _ratio(top: float | None, bottom: float | None, scale: int = 1) -> float | None:
    return round(top / bottom * scale, 2) if top is not None and bottom else None


def _drr(spend: float | None, amount: float | None) -> float | None:
    return 0.0 if spend == 0 else _ratio(spend, amount, 100)


def _sum_known(rows: list[dict], key: str) -> float | None:
    return sum(row[key] for row in rows) if all(row.get(key) is not None for row in rows) else None


def _rollup(rows: list[dict], kind: str) -> dict:
    totals = Metrics()
    for row in rows:
        totals.add(row)
    if not rows:
        return {"format": kind, "row_count": 0}
    basis = _sum_known(rows, "drr_basis")
    drr = _drr(totals.spend, basis) if all(row["drr"] is not None for row in rows) else None
    return {
        "format": kind,
        "row_count": len(rows),
        **totals.values(kind=kind),
        "drr_basis": basis,
        "drr": drr,
    }


def load_report(
    stores: tuple[str, ...],
    user: User | None,
    start: date,
    end: date,
    *,
    kind: str,
    category: str,
    article_query: str,
) -> dict:
    first, last = start.isoformat(), end.isoformat()
    days = set(metrics.days_between(first, last))
    identities = {(row["store_slug"], row["article"]): row for row in reports.catalog(stores, user)}
    categories = {row["subject"] for row in identities.values()}
    coverage = {}
    rows = []
    cabinet_impression_bases: list[float] = []
    for store in stores:
        ads, ad_days = metrics.get_history(store, "advertising", first, last)
        order_rows, order_days = metrics.get_history(store, "orders", first, last)
        breakdown_days = set(metrics.loaded_day_times(store, BREAKDOWN_SOURCE, first, last)) & ad_days
        shelves, shelf_days = metrics.get_history(store, SHELF_SOURCE, first, last)
        coverage[store] = {
            "name": STORES[store]["name"],
            "missing_boost_days": sorted(days - breakdown_days),
            "missing_order_days": sorted(days - order_days),
            "missing_shelf_days": sorted(days - shelf_days),
        }
        bases = offer_bases(ads, order_rows, breakdown_days, order_days)
        settings = metrics.get_buyout_settings(store)
        snapshot = metrics.get_snapshot(store, "buyout")
        buyouts = (
            {row["article"]: row["buyout_percent"] for row in snapshot["data"]}
            if metrics.buyout_window_matches(snapshot, int(settings["buyout_period_days"]))
            else {}
        )
        grouped: dict[tuple[str, str], Metrics] = {}
        for row in ads:
            if row["day"] not in breakdown_days:
                continue
            for format_name in (SALES, IMPRESSIONS):
                if format_name in row:
                    item = row[format_name]
                    grouped.setdefault((format_name, row["article"]), Metrics()).add(
                        {**item, "delivered": item["attributed_delivered"]}
                    )
        for row in shelves:
            grouped.setdefault((SHELVES, row["article"]), Metrics()).add({**row, "campaigns": [row["title"]]})
        for (format_name, key), values in grouped.items():
            identity = identities.get((store, key), {}) if format_name != SHELVES else {}
            subject = identity.get("subject") or "Без предмета"
            if format_name != SHELVES:
                categories.add(subject)
            sku = key if format_name != SHELVES else None
            if (category and (sku is None or subject != category)) or (
                article_query and (sku is None or article_query not in sku.casefold())
            ):
                continue
            values_dict = values.values(kind=format_name)
            drr_basis = values.attributed_amount
            drr = _drr(values.spend, drr_basis)
            if format_name == IMPRESSIONS:
                basis = bases[key]
                buyout = resolve_buyout_percent(buyouts.get(key), settings["default_buyout_percent"])
                drr_basis = basis.order_amount * buyout / 100
                drr = basis.ratios(buyout)[1]
            rows.append(
                {
                    "store": store,
                    "store_name": STORES[store]["name"],
                    "format": format_name,
                    "article": sku,
                    "name": identity.get("name") or values.title or key,
                    "category": subject if sku else None,
                    **values_dict,
                    "drr_basis": drr_basis,
                    "drr": drr,
                }
            )
        if not (category or article_query):
            # Shelves have only a cabinet-level price. Use the same covered
            # days as both spend sources and the cabinet's net-order base.
            shelf_order_days = shelf_days & breakdown_days & order_days
            cabinet_impression_bases.extend(
                basis.order_amount
                * resolve_buyout_percent(buyouts.get(sku), settings["default_buyout_percent"])
                / 100
                for sku, basis in offer_bases((), order_rows, shelf_order_days, order_days).items()
            )
    totals = [_rollup([row for row in rows if row["format"] == name], name) for name in FORMATS]
    sales, impressions, shelf = totals
    group_drr = impressions.get("drr")
    shows_spend = impressions.get("spend", 0.0)
    shelf_spend = shelf.get("spend", 0.0)
    if shelf["row_count"]:
        shows_spend = None if shows_spend is None or shelf_spend is None else shows_spend + shelf_spend
        group_drr = (
            _drr(shows_spend, sum(cabinet_impression_bases))
            if all(not item[key] for item in coverage.values() for key in item if key.startswith("missing_"))
            else None
        )
    sales_spend = sales.get("spend", 0.0)
    combined = (
        combined_drr(sales_spend, sales.get("drr"), shows_spend, group_drr)
        if sales_spend is not None and shows_spend is not None and rows
        else None
    )
    return {
        "period_from": first,
        "period_to": last,
        "categories": sorted(categories, key=str.casefold),
        "formats": FORMATS,
        "coverage": coverage,
        "rows": sorted(
            (row for row in rows if not kind or row["format"] == kind),
            key=lambda row: (-(row["spend"] or 0), row["store"], row["name"].casefold()),
        ),
        "totals": [row for row in totals if not kind or row["format"] == kind],
        "combined_drr": combined if not kind else None,
        "impression_group_drr": group_drr if not kind else None,
    }
