"""Ozon catalog, buyer reputation, stock, turnover and 1C source parameters."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta
from typing import Any

from app.core.constants import OZON_STOCK_SOURCE, InboundAvailability
from app.core.domain import MOSCOW_TIMEZONE
from app.core.stores import STORES
from app.dto.inbound_supplies import InboundSnapshot
from app.dto.ozon_stock import OzonStockEvidence
from app.economics import ozon_turnover
from app.economics.wb import calculations as wb_calculations
from app.exports import stock_sheet_inbound
from app.infrastructure.ozon_product_scope import OzonProductKeys
from app.ozon import reputation as ozon_reputation
from app.ozon.stock_normalizer import quantities as stock_quantities
from app.repositories import unit_economics_1c as unit_economics_repository
from app.repositories import unit_economics_data_errors
from app.repositories.catalog import get_ozon_economics_items, get_ozon_inbound_aliases

MARKETPLACE = "OZON"


def load_products(
    store_slugs: tuple[str, ...],
    article: str = "",
    period_from: date | None = None,
    period_to: date | None = None,
    *,
    today: date | None = None,
    inbound_snapshots: Mapping[str, InboundSnapshot] | None = None,
    include_legacy_metrics: bool = True,
    fulfillment_totals: Mapping[tuple[str, str], int] | None = None,
    selected: OzonProductKeys | None = None,
    excluded: OzonProductKeys = frozenset(),
) -> list[dict[str, Any]]:
    today = today or datetime.now(MOSCOW_TIMEZONE).date()
    period_to = period_to or today - timedelta(days=1)
    period_from = period_from or period_to - timedelta(days=6)
    products: list[dict[str, Any]] = []
    health = unit_economics_data_errors.source_states(store_slugs, MARKETPLACE)
    if article:
        requested = frozenset((store, article) for store in store_slugs)
        selected = requested if selected is None else selected & requested
    by_store: dict[str, set[str]] = defaultdict(set)
    if selected is not None:
        for store, item_article in selected:
            by_store[store].add(item_article)
    source_values = (
        unit_economics_repository.get_ozon_source_values(store_slugs)
        if selected is None
        else unit_economics_repository.get_ozon_source_values(store_slugs, articles=selected)
    )
    turnover, turnover_errors = (
        ozon_turnover.load(store_slugs, period_from, period_to) if include_legacy_metrics else ({}, {})
    )
    stock_period_to = today
    stock_period_days = 21
    stock_period_from = stock_period_to - timedelta(days=stock_period_days - 1)
    order_counts, order_count_errors = (
        ozon_turnover.load_order_counts(store_slugs, stock_period_from, stock_period_to)
        if include_legacy_metrics
        else ({}, {})
    )
    period_days = (period_to - period_from).days + 1
    turnover_coverage = {
        "dates": [(period_from + timedelta(days=offset)).isoformat() for offset in range(period_days)],
        "days": period_days,
        "expected_days": period_days,
        "complete": True,
        "missing_dates": [],
    }
    stock_coverage = {
        "dates": [
            (stock_period_from + timedelta(days=offset)).isoformat() for offset in range(stock_period_days)
        ],
        "days": stock_period_days,
        "expected_days": stock_period_days,
        "complete": True,
        "missing_dates": [],
    }
    for slug in store_slugs:
        aliases: Sequence[Mapping[str, object]]
        if selected is None:
            catalog = (
                get_ozon_economics_items(slug)
                if fulfillment_totals is None
                else get_ozon_economics_items(slug, include_fulfillment=False)
            )
            reputation = ozon_reputation.get_store(slug)
            aliases = catalog
        else:
            articles = frozenset(by_store.get(slug, ()))
            if not articles:
                continue
            catalog = get_ozon_economics_items(
                slug, include_fulfillment=fulfillment_totals is None, articles=articles
            )
            if not catalog:
                continue
            reputation = ozon_reputation.get_store(
                slug, skus=frozenset(str(item.get("mp_sku") or "") for item in catalog)
            )
            aliases = (
                get_ozon_inbound_aliases(slug)
                if inbound_snapshots is None or inbound_snapshots[slug].supplies
                else catalog
            )
        inbound = (
            stock_sheet_inbound.summarize(inbound_snapshots[slug], aliases)
            if inbound_snapshots is not None
            else stock_sheet_inbound.load(slug, MARKETPLACE, aliases)
        )
        stock_source = health.get(slug, {}).get(OZON_STOCK_SOURCE) or {}
        source_error = (health.get(slug, {}).get("unit_economics_1c_source") or {}).get("error")
        for item in catalog:
            sku = str(item["article"])
            if (slug, sku) in excluded:
                continue
            quantities = stock_quantities(
                OzonStockEvidence.model_validate(
                    {
                        "fbs": item["fbs_stock"],
                        "rfbs": item["rfbs_stock"],
                        "fbo": item["fbo_stock"],
                        "catalog_observed_at": item.get("mp_updated_at"),
                        "source_checked_at": stock_source.get("checked_at"),
                        "source_ok": bool(stock_source.get("ok")),
                    }
                )
            )
            fbs = quantities.fbs
            fbo = quantities.fbo
            ff_quantity = (
                item["ff_available"] if fulfillment_totals is None else fulfillment_totals.get((slug, sku))
            )
            ff = max(int(ff_quantity), 0) if ff_quantity is not None else None
            total_stock = (
                sum(value or 0 for value in (fbs, fbo, ff))
                if any(value is not None for value in (fbs, fbo, ff))
                else None
            )
            stock_orders = order_counts.get((slug, sku), 0) if slug not in order_count_errors else None
            product_turnover = turnover.get((slug, sku), 0.0) if slug not in turnover_errors else None
            inbound_qty = inbound.quantities.get(sku)
            inbound_partial = inbound_qty is None
            if inbound_partial:
                inbound_qty = inbound.confirmed_quantities.get(sku) or None
            review = reputation.get(str(item.get("mp_sku") or "")) or {}
            source = source_values.get((slug, sku)) or {}
            errors = []
            if fbs is None and fbo is None and ff is None:
                errors.append("Не загружены остатки товара Ozon")
            elif fbs is None or fbo is None:
                errors.append("Остатки Ozon FBS/FBO загружены не полностью")
            if source_error:
                errors.append("Данные 1С Ozon: " + str(source_error))
            if not source.get("source_sheet_id"):
                errors.append("Товар не найден в листах OZON таблицы 1С")
            else:
                for key, label in (
                    ("purchase_price", "себестоимость"),
                    ("fulfillment_cost", "затраты на ФФ"),
                    ("team_commission_percent", "комиссия компании (ДРР %)"),
                    ("tag_raw", "тег"),
                ):
                    if source.get(key) is None:
                        errors.append("В данных 1С Ozon не заполнены " + label)
            if not inbound.available:
                errors.append("Нет полного свежего снимка поставок Ozon")
            if turnover_errors.get(slug):
                errors.append(turnover_errors[slug])
            if order_count_errors.get(slug) and order_count_errors[slug] not in errors:
                errors.append(order_count_errors[slug])
            products.append(
                {
                    "id": f"ozon:{slug}:{sku}",
                    "marketplace": MARKETPLACE,
                    "store_slug": slug,
                    "store_name": STORES[slug]["name"],
                    "article": sku,
                    "barcode": item.get("barcode") or None,
                    "name": item.get("name") or sku,
                    "image_url": item.get("image_url") or None,
                    "mp_sku": item.get("mp_sku") or None,
                    "mp_product_id": item.get("mp_product_id") or None,
                    "rating": review.get("rating"),
                    "reviews_count": review.get("reviews_count"),
                    "manager": source.get("manager"),
                    "tag": source.get("tag_raw"),
                    "tag_data": {
                        "goal_week": source.get("goal_week"),
                        "goal_day": source.get("goal_day"),
                        "status": source.get("stock_status"),
                        "ends": source.get("stock_end_week"),
                        "code": source.get("abc_code"),
                        "fact": source.get("fact_sales"),
                        "plan": source.get("plan_sales"),
                    },
                    "is_new": None,
                    "sales_days": None,
                    "price": {"current": None, "with_spp": None, "with_wallet": None},
                    "current_economics": dict.fromkeys(
                        ("margin", "roi", "orders", "buyout_percent", "advertising_spend", "period_to")
                    ),
                    "economics_7d": {
                        "turnover": product_turnover,
                        "turnover_coverage": turnover_coverage if slug not in turnover_errors else None,
                        "margin": None,
                        "roi": None,
                        "period_from": period_from.isoformat(),
                        "period_to": period_to.isoformat(),
                    },
                    "advertising": {
                        "drr": None,
                        "spend": None,
                        "ctr": None,
                        "cpc": None,
                        "impressions": None,
                        "clicks": None,
                        "orders_amount": product_turnover,
                        "period_from": period_from.isoformat(),
                        "period_to": period_to.isoformat(),
                        "coverage": None,
                        "drr_coverage": None,
                    },
                    "stock": {
                        "total": total_stock,
                        "fbs": fbs,
                        "fbo": fbo,
                        "fulfillment": ff,
                        "inbound": inbound_qty,
                        "inbound_partial": inbound_partial,
                        "inbound_state": InboundAvailability.AWAITING_ACCEPTANCE
                        if inbound.available
                        else InboundAvailability.UNAVAILABLE,
                        "inbound_message": "Поставка Ozon ещё не принята на склад FBO."
                        if inbound.available
                        else "Нет полного свежего снимка поставок Ozon.",
                        "days": wb_calculations.calculate_stock_coverage_days(
                            total_stock, stock_orders, period_days=stock_period_days
                        )
                        if total_stock is not None and stock_orders is not None
                        else None,
                        "state": None,
                        "period_days": stock_period_days,
                        "orders_21d": stock_orders,
                        "average_daily_orders": round(stock_orders / stock_period_days, 2)
                        if stock_orders is not None
                        else None,
                        "coverage": stock_coverage if stock_orders is not None else None,
                    },
                    "details": {
                        "purchase_cost": source.get("purchase_price"),
                        "fulfillment_cost": source.get("fulfillment_cost"),
                        "team_commission_percent": source.get("team_commission_percent"),
                        "source_sheet_title": source.get("source_sheet_title"),
                        "source_row": source.get("source_row"),
                        "source_synced_at": source.get("synced_at"),
                    },
                    "history": None,
                    "data_errors": errors,
                }
            )
    return products
