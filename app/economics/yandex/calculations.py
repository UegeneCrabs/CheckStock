"""Yandex metrics in the shared layout, isolated from the WB economics pipeline."""

from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta

from app import db
from app.core.domain import MOSCOW_TIMEZONE
from app.core.stores import STORES, StoreSlug
from app.dto.common import DtoModel
from app.dto.yandex_economics import AdvertisingDay, SalesOrderDay
from app.dto.yandex_unit_economics import (
    YandexAddressedCalculation,
    YandexAdvertising,
    YandexCalculationProduct,
    YandexCoverage,
    YandexLoadedProduct,
    YandexPhysicalStock,
    YandexStockDemand,
)
from app.economics.period import EconomicsPeriod
from app.economics.report_sources import ReportSources
from app.economics.wb import calculations as unit_economics_1c
from app.economics.yandex.calculation_rows import (
    CalculationRowInputs,
    build_calculation_rows,
)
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
from app.yandex.advertising_metrics import BREAKDOWN_SOURCE, AdvertisingBasis
from app.yandex.economics_advertising import calculation_offer_bases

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
    return _load_products(
        store_slugs,
        article=article,
        today=today,
        date_from=date_from,
        date_to=date_to,
        include_economics=include_economics,
        include_inactive=include_inactive,
        allow_current_day=allow_current_day,
        include_period_orders=include_period_orders,
        sources=sources,
    ).legacy


def load_calculations(
    store_slugs: tuple[StoreSlug, ...],
    article: str | None,
    period: EconomicsPeriod,
    today: date,
) -> list[YandexAddressedCalculation | YandexCalculationProduct]:
    return _load_products(
        store_slugs,
        article=article or "",
        today=today,
        date_from=period.start,
        date_to=period.end,
        include_period_orders=True,
        calculation_api=True,
    ).calculations


@dataclass(slots=True)
class ProductRows:
    legacy: list[YandexLoadedProduct] = field(default_factory=list)
    calculations: list[YandexAddressedCalculation | YandexCalculationProduct] = field(default_factory=list)


def _load_products(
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
    calculation_api: bool = False,
) -> ProductRows:
    read = sources.read if sources is not None else lambda loader, *args: loader(*args)
    today = today or datetime.now(MOSCOW_TIMEZONE).date()
    end = date_to or today - timedelta(days=1)
    start = date_from or end - timedelta(days=6)
    if start > end or end > today or (end == today and not allow_current_day) or (end - start).days >= 366:
        raise ValueError("Некорректный период юнит-экономики")
    period_days = (end - start).days + 1
    stock_start = today - timedelta(days=unit_economics_1c.STOCK_COVERAGE_PERIOD_DAYS - 1)
    history_start = min(start, stock_start)
    products: list[YandexLoadedProduct] = []
    result = ProductRows()
    today_key, start_key, end_key = today.isoformat(), start.isoformat(), end.isoformat()
    stock_start_key = stock_start.isoformat()
    for store_slug in store_slugs:
        slug = str(store_slug)
        if calculation_api:
            snapshots = repository.get_snapshots(slug)
            archived = {row["article"] for row in (snapshots.get("archive") or {}).get("data") or []}
            catalog = [
                row for row in db.get_catalog_items(slug, MARKETPLACE) if row["article"] not in archived
            ]
        else:
            active = read(yandex_assortment.active_articles, slug)
            catalog = [
                row for row in read(db.get_catalog_items, slug, MARKETPLACE) if row["article"] in active
            ]
        inbound = stock_sheet_inbound.load(slug, MARKETPLACE, catalog)
        if not calculation_api:
            archived = yandex_assortment.archived_articles(slug)
        catalog = [row for row in inbound.catalog if row["article"] not in archived]
        if calculation_api and (
            not catalog or (article and not any(row["article"] == article for row in catalog))
        ):
            continue
        group_ids = {} if calculation_api else read(yandex_economics.catalog_group_ids, slug)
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
        if calculation_api:
            if article:
                source = yandex_source_values.get_article_values(slug, article)
                price = yandex_storefront.get_article_price(slug, article)
                calculation_values = {article: source} if source is not None else {}
                calculation_prices = {article: price} if price is not None else {}
            else:
                calculation_values = {
                    row.article: row.source_1c for row in yandex_source_values.get_calculation_values(slug)
                }
                calculation_prices = {
                    row.article: row.price for row in yandex_storefront.get_calculation_prices(slug)
                }
            history = repository.get_calculation_history(
                slug,
                history_start.isoformat(),
                start_key,
                end_key,
                today_key,
                article=article or None,
                include_calculator=bool(article),
            )
            daily_orders, loaded_orders = history.orders.rows, history.orders.loaded_days.copy()
        else:
            snapshots = read(repository.get_snapshots, slug)
            product_statuses = yandex_product_statuses.get_statuses(slug)
            source_values = read(yandex_source_values.get_values, slug)
            legacy_prices = {
                row.article: row.price for row in read(yandex_storefront.get_calculation_prices, slug)
            }
            raw_orders, loaded_orders = read(
                repository.get_history, slug, "orders", history_start.isoformat(), today_key
            )
            daily_orders = [SalesOrderDay.model_validate(row) for row in raw_orders]
            loaded_orders = set(loaded_orders)
        orders_snapshot = snapshots.get("orders") or {}
        legacy_orders = repository.get_daily_orders(
            slug,
            history_start.isoformat(),
            (today + timedelta(days=1)).isoformat(),
            article=article if calculation_api and article else None,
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
            (row.article, row.day): row
            for row in legacy_orders
            if row.day not in loaded_orders
            and not (
                orders_snapshot.get("data") is not None
                and orders_snapshot["period_from"] <= row.day <= orders_snapshot["period_to"]
            )
        }
        cached.update(
            {
                (row["article"], row["day"]): SalesOrderDay.model_validate(row)
                for row in orders_snapshot.get("data") or []
                if row["day"] not in loaded_orders
                and (not calculation_api or not article or row["article"] == article)
            }
        )
        cached.update({(row.article, row.day): row for row in daily_orders})
        orders = list(cached.values())
        period_dates = set(repository.days_between(start_key, end_key))
        coverage_days = period_dates | set(repository.days_between(stock_start_key, today_key))
        for day in coverage_days - loaded_orders:
            if any(date.fromisoformat(day).toordinal() in window for window in loaded_windows):
                loaded_orders.add(day)
        stock_coverage = _coverage(loaded_orders, stock_start, today)
        turnover_coverage = _coverage(loaded_orders, start, end)
        calculation_turnover_coverage = (
            YandexCoverage.model_validate(turnover_coverage)
            if calculation_api and turnover_coverage["days"]
            else None
        )
        by_article = defaultdict(list)
        for row in orders:
            if history_start.isoformat() <= row.day <= today_key:
                by_article[row.article].append(row)
        reputation = {str(row["sku"]): row for row in (snapshots.get("reputation") or {}).get("data") or []}
        ads_snapshot = snapshots.get("advertising") or {}
        if calculation_api:
            daily_ads = [row for row in history.advertising.rows if row.day in period_dates]
            loaded_ads = history.advertising.loaded_days & period_dates
            breakdown_days = history.breakdown_days & loaded_ads
        else:
            raw_ads, loaded_ads = read(repository.get_history, slug, "advertising", start_key, end_key)
            daily_ads = [AdvertisingDay.model_validate(row) for row in raw_ads]
            breakdown_days = (
                set(read(repository.loaded_day_times, slug, BREAKDOWN_SOURCE, start_key, end_key))
                & loaded_ads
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
            daily_ads = [AdvertisingDay.model_validate(row) for row in ads_snapshot["data"]]
            ads_coverage = _coverage(
                set(repository.days_between(start.isoformat(), end.isoformat())), start, end
            )
        drr_coverage = _coverage(breakdown_days, start, end)
        advertising_bases = {
            row.article: row.basis
            for row in calculation_offer_bases(
                repository.CalculationHistory(
                    orders=repository.OrderHistory(orders, loaded_orders),
                    advertising=repository.AdvertisingHistory(daily_ads, loaded_ads),
                    breakdown_days=breakdown_days,
                ),
                start_key,
                end_key,
            )
        }
        ads = defaultdict(lambda: {"spend": 0.0, "impressions": 0, "clicks": 0})
        for row in daily_ads:
            totals = ads[row.article]
            totals["spend"] += row.spend or 0
            totals["impressions"] += row.impressions or 0
            totals["clicks"] += row.clicks or 0
        buyout_settings = read(repository.get_buyout_settings, slug)
        buyout_snapshot = snapshots.get("buyout") or {}
        buyout_days = int(buyout_settings["buyout_period_days"])
        buyout_available = repository.buyout_window_matches(buyout_snapshot, buyout_days)
        buyouts = (
            {row["article"]: row for row in buyout_snapshot.get("data") or []} if buyout_available else {}
        )
        period = (
            {}
            if calculation_api
            else {"period_from": start_key, "period_to": end_key, "period_days": period_days}
        )
        calculation_rows = []
        for product in catalog:
            sku = str(product["article"])
            if article and sku != article:
                continue
            source_stock = stocks.get(sku) or {}
            quantities = StockQuantities.model_validate(source_stock, extra="ignore")
            physical = physical_stock(sku, quantities, inbound)
            rows = by_article[sku]
            stock_orders = sum(row.net_count for row in rows if row.day >= stock_start_key)
            stock = {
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
                "period_from": stock_start_key,
                "period_to": today_key,
            }
            closed_rows = [row for row in rows if row.day in period_dates]
            order_amount = round(sum(row.orders_amount or 0.0 for row in closed_rows), 2)
            cancel_amount = round(sum(row.cancel_amount or 0.0 for row in closed_rows), 2)
            ad_basis = advertising_bases.get(sku, AdvertisingBasis())
            if (
                not include_inactive
                and not article
                and not (physical.total > 0 or (physical.inbound or 0) > 0 or order_amount != cancel_amount)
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
                    sum(row.net_count for row in closed_rows) if turnover_coverage["days"] else None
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
            reviews = reputation.get(sku) or reputation.get(str(product.get("mp_sku") or "")) or {}
            if calculation_api:
                article_source = calculation_values.get(sku)
                article_price = calculation_prices.get(sku)
                source_loaded = article_source is not None
                price_status = article_price.status if article_price is not None else None
                price_message = article_price.message if article_price is not None else None
            else:
                price_observation = legacy_prices.get(sku)
                source_loaded = bool(source_values.get(sku))
                price_status = price_observation.status if price_observation is not None else None
                price_message = price_observation.message if price_observation is not None else None
            # Snapshot errors describe the whole refresh, not this article. Report
            # the product's own missing values, price check and period coverage.
            errors = []
            if not source_stock:
                errors.append("Не загружены остатки товара ЯМ")
            if not source_loaded:
                errors.append("Не загружены данные 1С для товара ЯМ")
            if not buyout_available:
                errors.append("Не загружен процент выкупа ЯМ за выбранный период")
            # A successfully loaded zero review count can legitimately have no rating.
            if reviews.get("rating") is None and reviews.get("reviews_count") != 0:
                errors.append("Не загружен рейтинг ЯМ")
            if reviews.get("reviews_count") is None:
                errors.append("Не загружено количество отзывов ЯМ")
            if price_status in {"error", "failed"}:
                errors.append("Цена ЯМ: " + str(price_message or "ошибка обновления API"))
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
            if calculation_api:
                calculation_rows.append(
                    CalculationRowInputs(
                        article=sku,
                        source_1c=article_source,
                        price=article_price,
                        buyout_percent=buyout_percent,
                        turnover=economics["turnover"],
                        orders=economics["orders"],
                        turnover_coverage=calculation_turnover_coverage,
                        advertising=YandexAdvertising.model_validate(ad, extra="ignore"),
                        demand=YandexStockDemand.model_validate(stock, extra="ignore"),
                        errors=errors,
                    )
                )
                continue
            pricing = yandex_storefront.resolved_prices(price_observation)
            last_known_buyer_price = price_observation.buyer_price if price_observation is not None else None
            source_value = source_values.get(sku) or {}
            group_id = group_ids.get(sku)
            products.append(
                YandexLoadedProduct.model_validate(
                    {
                        "id": f"yandex:{slug}:{sku}",
                        "marketplace": MARKETPLACE,
                        "store_slug": slug,
                        "store_name": STORES[slug]["name"],
                        "article": sku,
                        "barcode": display_barcode(product, MARKETPLACE) or None,
                        "name": product.get("name") or sku,
                        "image_url": product.get("image_url") or None,
                        "mp_sku": product.get("mp_sku") or None,
                        "mp_product_id": product.get("mp_product_id") or None,
                        "rating": reviews.get("rating"),
                        "reviews_count": reviews.get("reviews_count"),
                        "is_new": product_statuses[sku]["status"] == "new"
                        if sku in product_statuses
                        else None,
                        "sales_days": None,
                        "price": {
                            "current": pricing.seller_price,
                            "with_spp": pricing.buyer_price,
                            "with_wallet": pricing.pay_price,
                        },
                        "price_check": {
                            **asdict(pricing),
                            "status": pricing.status if price_observation is not None else "pending",
                            "last_known_buyer_price": last_known_buyer_price,
                            "is_stale": last_known_buyer_price is not None and pricing.buyer_price is None,
                        },
                        "current_economics": dict.fromkeys(
                            ("margin", "roi", "orders", "buyout_percent", "advertising_spend", "period_to")
                        ),
                        "economics_7d": economics,
                        "advertising": ad,
                        "tag_data": {
                            "goal_week": source_value.get("goal_week"),
                            "goal_day": source_value.get("goal_day"),
                            "status": source_value.get("stock_status"),
                            "ends": source_value.get("stock_end_week"),
                            "code": source_value.get("abc_code"),
                            "fact": source_value.get("fact_sales"),
                            "plan": source_value.get("plan_sales"),
                        },
                        "stock": {**physical.model_dump(), **stock, "state": None},
                        "details": {
                            "retail_price": pricing.seller_price,
                            "customer_price": pricing.buyer_price,
                            "commission_percent": None,
                            "logistics": None,
                            "drr": ad["drr"],
                            "buyout_percent": buyout_percent,
                            "purchase_cost": source_value.get("purchase_price"),
                            "fulfillment_cost": source_value.get("fulfillment_cost"),
                            "acquiring": None,
                            "storage": None,
                            "tax": None,
                            "volume_l": None,
                            "weight_kg": None,
                            "category": None,
                        },
                        "history": None,
                        "glued_products": (
                            [item for item in glue_groups.get(group_id, []) if item["article"] != sku]
                            if group_id
                            else []
                        ),
                        "data_errors": errors,
                    }
                )
            )
        if calculation_api:
            result.calculations.extend(
                build_calculation_rows(
                    slug,
                    calculation_rows,
                    history,
                    start=start,
                    end=end,
                    today=today,
                    addressed=bool(article),
                )
            )
    if calculation_api:
        return result
    if include_economics:
        from app.yandex.economics import attach

        products = attach(products, start, end, today)
    result.legacy = products
    return result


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
