"""Yandex metrics in the shared layout, isolated from the WB economics pipeline."""

from collections import defaultdict
from datetime import date, datetime, timedelta

from app import db
from app.core.domain import MOSCOW_TIMEZONE
from app.core.stores import STORES, StoreSlug
from app.dto.common import DtoModel
from app.dto.yandex_unit_economics import YandexLoadedProduct, YandexPhysicalStock
from app.economics.report_sources import ReportSources
from app.economics.wb import calculations as unit_economics_1c
from app.exports import stock_sheet_inbound
from app.repositories import unit_economics_yandex as repository
from app.repositories import (
    yandex_assortment,
    yandex_economics,
    yandex_product_statuses,
    yandex_source_values,
    yandex_storefront,
)
from app.stock.catalog_identity import display_barcode
from app.yandex.advertising_metrics import BREAKDOWN_SOURCE, AdvertisingBasis, offer_bases
from app.yandex.order_basis import net_count

MARKETPLACE = "YANDEX MARKET"


class StockQuantities(DtoModel):
    fbs_stock: int | None = None
    fbo_stock: int | None = None
    ff_available: int | None = None
    fbs_sellable: int | None = None
    fbo_sellable: int | None = None


def physical_stock(
    article: str, row: StockQuantities, inbound: stock_sheet_inbound.InboundExport
) -> YandexPhysicalStock:
    fbs = max(row.fbs_stock or 0, 0)
    fbo = max(row.fbo_stock or 0, 0)
    fulfillment = max(row.ff_available or 0, 0)
    fbs_sellable, fbo_sellable = row.fbs_sellable, row.fbo_sellable
    sellable = fbs_sellable + fbo_sellable if fbs_sellable is not None and fbo_sellable is not None else None
    inbound_quantity = inbound.quantities.get(article)
    inbound_partial = inbound_quantity is None
    if inbound_partial:
        inbound_quantity = inbound.confirmed_quantities.get(article) or None
    message = "Утверждённые заявки и ещё не принятые товары в отправленных поставках."
    if not inbound.available:
        message = "Нет полного свежего снимка поставок: количество в пути не подтверждено."
    elif inbound_partial:
        message = (
            f"Не менее {inbound_quantity} шт. По части поставок количество ещё не принятых товаров неизвестно."
            if inbound_quantity is not None
            else "Количество ещё не принятых товаров в поставках не подтверждено."
        )
    return YandexPhysicalStock(
        fbs=fbs,
        fbo=fbo,
        fulfillment=fulfillment,
        total=fbs + fbo + fulfillment,
        sellable=sellable,
        inbound=inbound_quantity,
        inbound_partial=inbound_partial,
        inbound_message=message,
    )


def catalog_product(
    store_slug: str,
    product: dict,
    *,
    stock: dict | None = None,
    reputation: dict | None = None,
    economics: dict | None = None,
    advertising: dict | None = None,
    is_new: bool | None = None,
    source_values: dict | None = None,
    prices: dict | None = None,
) -> dict:
    store = STORES[store_slug]
    article = str(product["article"])
    source_values = source_values or {}
    prices = prices or {}
    pricing = yandex_storefront.resolved_prices(prices)
    seller_price, buyer_price = pricing["seller_price"], pricing["buyer_price"]
    return {
        "id": f"yandex:{store_slug}:{article}",
        "marketplace": MARKETPLACE,
        "store_slug": store_slug,
        "store_name": store["name"],
        "article": article,
        "barcode": display_barcode(product, MARKETPLACE) or None,
        "name": product.get("name") or article,
        "image_url": product.get("image_url") or None,
        "mp_sku": product.get("mp_sku") or None,
        "mp_product_id": product.get("mp_product_id") or None,
        "rating": (reputation or {}).get("rating"),
        "reviews_count": (reputation or {}).get("reviews_count"),
        "is_new": is_new,
        "sales_days": None,
        "price": {"current": seller_price, "with_spp": buyer_price, "with_wallet": pricing["pay_price"]},
        "price_check": {
            **pricing,
            "status": prices.get("status", "pending"),
            "checked_at": prices.get("checked_at"),
            "price_checked_at": prices.get("price_checked_at"),
            "last_known_buyer_price": prices.get("buyer_price"),
            "is_stale": prices.get("buyer_price") is not None and buyer_price is None,
            "message": prices.get("message"),
        },
        "current_economics": dict.fromkeys(
            ("margin", "roi", "orders", "buyout_percent", "advertising_spend", "period_to")
        ),
        "economics_7d": economics or dict.fromkeys(("turnover", "margin", "roi")),
        "advertising": advertising
        or dict.fromkeys(("drr", "spend", "ctr", "cpc", "orders_amount", "period_from", "period_to")),
        "tag_data": {
            key: source_values.get(field)
            for key, field in (
                ("goal_week", "goal_week"),
                ("goal_day", "goal_day"),
                ("status", "stock_status"),
                ("ends", "stock_end_week"),
                ("code", "abc_code"),
                ("fact", "fact_sales"),
                ("plan", "plan_sales"),
            )
        },
        "stock": stock
        or dict.fromkeys(
            (
                "total",
                "sellable",
                "fbs",
                "fbo",
                "fulfillment",
                "days",
                "state",
                "period_days",
                "orders_21d",
                "average_daily_orders",
            )
        ),
        "details": {
            **dict.fromkeys(
                (
                    "retail_price",
                    "customer_price",
                    "commission_percent",
                    "logistics",
                    "drr",
                    "buyout_percent",
                    "purchase_cost",
                    "fulfillment_cost",
                    "acquiring",
                    "storage",
                    "tax",
                    "volume_l",
                    "weight_kg",
                    "category",
                )
            ),
            "purchase_cost": source_values.get("purchase_price"),
            "fulfillment_cost": source_values.get("fulfillment_cost"),
            "retail_price": seller_price,
            "customer_price": buyer_price,
        },
        "history": None,
    }


def _covers(snapshot: dict, start: date, end: date) -> bool:
    return (
        snapshot.get("data") is not None
        and str(snapshot.get("period_from") or "9999") <= start.isoformat()
        and str(snapshot.get("period_to") or "") >= end.isoformat()
    )


def load_products(
    store_slugs: tuple[StoreSlug, ...],
    *,
    article: str = "",
    today: date | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    include_economics: bool = True,
    include_inactive: bool = False,
    allow_current_day: bool = False,
    include_period_orders: bool = False,
    sources: ReportSources | None = None,
) -> list[YandexLoadedProduct]:
    read = sources.read if sources is not None else lambda loader, *args: loader(*args)
    today = today or datetime.now(MOSCOW_TIMEZONE).date()
    end = date_to or today - timedelta(days=1)
    start = date_from or end - timedelta(days=6)
    if start > end or end > today or (end == today and not allow_current_day) or (end - start).days >= 366:
        raise ValueError("Некорректный период юнит-экономики")
    period_days = (end - start).days + 1
    stock_start = today - timedelta(days=unit_economics_1c.STOCK_COVERAGE_PERIOD_DAYS - 1)
    history_start = min(start, stock_start)
    products = []
    for store_slug in store_slugs:
        slug = str(store_slug)
        active = read(yandex_assortment.active_articles, slug)
        catalog = [row for row in read(db.get_catalog_items, slug, MARKETPLACE) if row["article"] in active]
        inbound = stock_sheet_inbound.load(slug, MARKETPLACE, catalog)
        archived = yandex_assortment.archived_articles(slug)
        catalog = [row for row in inbound.catalog if row["article"] not in archived]
        group_ids = read(yandex_economics.catalog_group_ids, slug)
        glue_groups = defaultdict(list)
        for item in catalog:
            group_id = group_ids.get(str(item["article"]))
            if group_id:
                glue_groups[group_id].append(
                    {"article": str(item["article"]), "name": str(item.get("name") or item["article"])}
                )
        stocks = {
            row["article"]: row
            for row in db.get_stock_items(
                slug, MARKETPLACE, ("fbs", "fbo"), article=article or None, include_yandex_sellable=True
            )
        }
        snapshots = read(repository.get_snapshots, slug)
        product_statuses = yandex_product_statuses.get_statuses(slug)
        source_values = read(yandex_source_values.get_values, slug)
        prices = read(yandex_storefront.get_prices, slug)
        orders_snapshot = snapshots.get("orders") or {}
        daily_orders, loaded_orders = read(
            repository.get_history, slug, "orders", history_start.isoformat(), today.isoformat()
        )
        loaded_orders = set(loaded_orders)
        legacy_orders = repository.get_daily_orders(
            slug, history_start.isoformat(), (today + timedelta(days=1)).isoformat()
        )
        sync_states = db.get_sales_sync_states(MARKETPLACE, slug)
        loaded_windows = []
        if orders_snapshot.get("data") is not None:
            first = date.fromisoformat(orders_snapshot["period_from"]).toordinal()
            last = date.fromisoformat(orders_snapshot["period_to"]).toordinal()
            loaded_windows.append(range(first, last + 1))
        for state in sync_states:
            days = int(state.get("lookback_days") or 0)
            if state.get("last_success_at") and days > 0:
                last = date.fromisoformat(str(state["last_success_at"])[:10]).toordinal()
                loaded_windows.append(range(last - days + 1, last + 1))
        cached = {
            (row["article"], row["day"]): row
            for row in legacy_orders
            if row["day"] not in loaded_orders
            and not (
                orders_snapshot.get("data") is not None
                and orders_snapshot["period_from"] <= row["day"] <= orders_snapshot["period_to"]
            )
        }
        cached.update(
            {
                (row["article"], row["day"]): row
                for row in orders_snapshot.get("data") or []
                if row["day"] not in loaded_orders
            }
        )
        cached.update({(row["article"], row["day"]): row for row in daily_orders})
        orders = list(cached.values())
        coverage_days = set(repository.days_between(start.isoformat(), end.isoformat()))
        coverage_days.update(repository.days_between(stock_start.isoformat(), today.isoformat()))
        for day in coverage_days - loaded_orders:
            if any(date.fromisoformat(day).toordinal() in window for window in loaded_windows):
                loaded_orders.add(day)
        stock_coverage = _coverage(loaded_orders, stock_start, today)
        turnover_coverage = _coverage(loaded_orders, start, end)
        by_article = defaultdict(list)
        for row in orders:
            if history_start.isoformat() <= row["day"] <= today.isoformat():
                by_article[row["article"]].append(row)
        reputation = {str(row["sku"]): row for row in (snapshots.get("reputation") or {}).get("data") or []}
        ads_snapshot = snapshots.get("advertising") or {}
        daily_ads, loaded_ads = read(
            repository.get_history, slug, "advertising", start.isoformat(), end.isoformat()
        )
        ads_coverage = _coverage(loaded_ads, start, end)
        legacy_ads = (
            not ads_coverage["complete"]
            and _covers(ads_snapshot, start, end)
            and (
                ads_snapshot["period_from"] == start.isoformat()
                and ads_snapshot["period_to"] == end.isoformat()
            )
            and not any("day" in row for row in ads_snapshot.get("data") or [])
        )
        if legacy_ads:
            daily_ads = ads_snapshot["data"]
            ads_coverage = _coverage(
                set(repository.days_between(start.isoformat(), end.isoformat())), start, end
            )
        breakdown_days = (
            set(read(repository.loaded_day_times, slug, BREAKDOWN_SOURCE, start.isoformat(), end.isoformat()))
            & loaded_ads
        )
        drr_coverage = _coverage(breakdown_days, start, end)
        advertising_bases = offer_bases(daily_ads, orders, breakdown_days, loaded_orders)
        ads = defaultdict(lambda: {"spend": 0.0, "impressions": 0, "clicks": 0})
        for row in daily_ads:
            for key in ("spend", "impressions", "clicks"):
                ads[row["article"]][key] += row.get(key) or 0
        buyout_settings = read(repository.get_buyout_settings, slug)
        buyout_snapshot = snapshots.get("buyout") or {}
        buyout_days = int(buyout_settings["buyout_period_days"])
        buyout_available = repository.buyout_window_matches(buyout_snapshot, buyout_days)
        buyouts = (
            {row["article"]: row for row in buyout_snapshot.get("data") or []} if buyout_available else {}
        )
        period = {"period_from": start.isoformat(), "period_to": end.isoformat(), "period_days": period_days}
        for product in catalog:
            sku = str(product["article"])
            if article and sku != article:
                continue
            source_stock = stocks.get(sku) or {}
            quantities = StockQuantities.model_validate(source_stock, extra="ignore")
            physical = physical_stock(sku, quantities, inbound)
            rows = by_article[sku]
            stock_orders = sum(net_count(row) for row in rows if row["day"] >= stock_start.isoformat())
            stock = {
                **physical.model_dump(),
                "days": unit_economics_1c.calculate_stock_coverage_days(
                    physical.total, stock_orders, period_days=stock_coverage["days"]
                )
                if stock_coverage["days"]
                else None,
                "orders_21d": stock_orders if stock_coverage["days"] else None,
                "average_daily_orders": round(stock_orders / stock_coverage["days"], 2)
                if stock_coverage["days"]
                else None,
                "coverage": stock_coverage,
                "period_days": 21,
                "period_from": stock_start.isoformat(),
                "period_to": today.isoformat(),
                "state": None,
            }
            closed_rows = [row for row in rows if start.isoformat() <= row["day"] <= end.isoformat()]
            order_amount = round(sum(float(row.get("orders_amount") or 0) for row in closed_rows), 2)
            cancel_amount = round(sum(float(row.get("cancel_amount") or 0) for row in closed_rows), 2)
            ad_basis = advertising_bases.get(sku, AdvertisingBasis())
            if (
                not include_inactive
                and not article
                and not has_activity(stock, order_amount - cancel_amount)
                and not ad_basis.deliveries
                and not ads.get(sku, {}).get("spend")
            ):
                continue
            raw_buyout = (buyouts.get(sku) or {}).get("buyout_percent", 0.0) if buyout_available else None
            buyout_percent = unit_economics_1c.resolve_buyout_percent(
                raw_buyout, buyout_settings["default_buyout_percent"]
            )
            sales_drr, impressions_drr, combined = ad_basis.ratios(buyout_percent)
            has_breakdown = bool(breakdown_days)
            economics = {
                "turnover": round(order_amount - cancel_amount, 2) if turnover_coverage["days"] else None,
                "turnover_coverage": turnover_coverage if turnover_coverage["days"] else None,
                "margin": None,
                "roi": None,
                **period,
            }
            if include_period_orders:
                economics["orders"] = (
                    sum(net_count(row) for row in closed_rows) if turnover_coverage["days"] else None
                )
            ad = {
                **dict.fromkeys(("drr", "spend", "ctr", "cpc")),
                **period,
                "orders_amount": ad_basis.order_amount if has_breakdown else None,
                "sales_spend": round(ad_basis.sales_spend, 2) if has_breakdown else None,
                "sales_revenue": round(ad_basis.sales_revenue, 2) if has_breakdown else None,
                "sales_drr": sales_drr if has_breakdown else None,
                "impression_spend": round(ad_basis.impression_spend, 2) if has_breakdown else None,
                "impressions_drr": impressions_drr if has_breakdown else None,
                "impressions_order_basis": ad_basis.order_amount * buyout_percent / 100
                if has_breakdown
                else None,
                "delivered": ad_basis.deliveries if has_breakdown else None,
                "boosted_deliveries": ad_basis.boosted_deliveries if has_breakdown else None,
                "per_delivery": ad_basis.per_delivery(buyout_percent) if has_breakdown else None,
                "drr_coverage": drr_coverage,
                "buyout_percent": buyout_percent,
                "raw_buyout_percent": raw_buyout,
                "buyout_default_applied": not raw_buyout and buyout_percent > 0,
                "buyout_period_from": buyout_snapshot.get("period_from") if buyout_available else None,
                "buyout_period_to": buyout_snapshot.get("period_to") if buyout_available else None,
                "coverage": ads_coverage,
            }
            if ads_coverage["days"]:
                values = ads.get(sku) or {}
                spend = float(values.get("spend") or 0)
                impressions = int(values.get("impressions") or 0)
                clicks = int(values.get("clicks") or 0)
                ad.update(
                    {
                        "spend": round(spend, 2),
                        "impressions": impressions,
                        "clicks": clicks,
                        "ctr": round(clicks / impressions * 100, 2) if impressions else 0.0,
                        "cpc": round(spend / clicks, 2) if clicks else 0.0,
                        "drr": combined if has_breakdown else None,
                    }
                )
            products.append(
                catalog_product(
                    slug,
                    product,
                    stock=stock,
                    economics=economics,
                    advertising=ad,
                    reputation=reputation.get(sku) or reputation.get(str(product.get("mp_sku") or "")),
                    is_new=product_statuses[sku]["status"] == "new" if sku in product_statuses else None,
                    source_values=source_values.get(sku),
                    prices=prices.get(sku),
                )
            )
            group_id = group_ids.get(sku)
            products[-1]["glued_products"] = (
                [item for item in glue_groups.get(group_id, []) if item["article"] != sku] if group_id else []
            )
            products[-1]["details"]["buyout_percent"] = buyout_percent
            products[-1]["details"]["drr"] = ad["drr"]
            # Snapshot errors describe the whole refresh, not this article. Report
            # the product's own missing values, price check and period coverage.
            errors = []
            if not source_stock:
                errors.append("Не загружены остатки товара ЯМ")
            if not source_values.get(sku):
                errors.append("Не загружены данные 1С для товара ЯМ")
            if not buyout_available:
                errors.append("Не загружен процент выкупа ЯМ за выбранный период")
            # A successfully loaded zero review count can legitimately have no rating.
            if products[-1].get("rating") is None and products[-1].get("reviews_count") != 0:
                errors.append("Не загружен рейтинг ЯМ")
            if products[-1].get("reviews_count") is None:
                errors.append("Не загружено количество отзывов ЯМ")
            price_check = products[-1].get("price_check") or {}
            if price_check.get("status") in {"error", "failed"}:
                errors.append("Цена ЯМ: " + str(price_check.get("message") or "ошибка обновления API"))
            for label, coverage in (("заказов", turnover_coverage), ("рекламы", ads_coverage)):
                if not coverage["complete"]:
                    errors.append(f"Не все дни {label} загружены: {', '.join(coverage['missing_dates'])}")
            if not drr_coverage["complete"]:
                errors.append("Нет разбивки рекламы за дни: " + ", ".join(drr_coverage["missing_dates"]))
            if physical.inbound_partial:
                errors.append(physical.inbound_message)
            if not stock_coverage["complete"]:
                errors.append(
                    "Не все дни заказов для запаса загружены: " + ", ".join(stock_coverage["missing_dates"])
                )
            products[-1]["data_errors"] = errors
    if include_economics:
        from app.yandex.economics import attach

        products = attach(products, start, end, today)
    return [YandexLoadedProduct.model_validate(product) for product in products]


def has_activity(stock: dict, turnover: float | None) -> bool:
    """Inbound FBO, including approved applications, keeps an otherwise empty SKU visible."""
    return any((stock.get(key) or 0) > 0 for key in ("fbs", "fbo", "fulfillment", "inbound")) or bool(
        turnover
    )


def _coverage(loaded: set[str], start: date, end: date) -> dict:
    expected = repository.days_between(start.isoformat(), end.isoformat())
    dates = [day for day in expected if day in loaded]
    return {
        "dates": dates,
        "days": len(dates),
        "expected_days": len(expected),
        "complete": len(dates) == len(expected),
        "period_from": start.isoformat(),
        "period_to": end.isoformat(),
        "missing_dates": [day for day in expected if day not in loaded],
    }
