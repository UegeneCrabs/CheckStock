from collections import defaultdict
from datetime import date

from app import db
from app.core.export_journal import product_diagnostics
from app.core.stores import STORES, StoreSlug
from app.dto.yandex_unit_economics import (
    YandexAddressedCalculation,
    YandexCalculationProduct,
    YandexCatalogProduct,
    YandexPrices,
    YandexProductTag,
    YandexRelatedProduct,
    YandexStockProduct,
)
from app.economics.period import EconomicsPeriod
from app.economics.yandex import calculations
from app.exports import stock_sheet_inbound
from app.repositories import unit_economics_yandex as metrics
from app.repositories import (
    yandex_assortment,
    yandex_economics,
    yandex_product_statuses,
    yandex_source_values,
    yandex_storefront,
)
from app.stock.catalog_identity import display_barcode

MARKETPLACE = calculations.MARKETPLACE


def read_catalog(stores: tuple[StoreSlug, ...], article: str | None) -> list[YandexCatalogProduct]:
    result: list[YandexCatalogProduct] = []
    for store_slug in stores:
        store = str(store_slug)
        archived = yandex_assortment.archived_articles(store)
        products = [row for row in db.get_catalog_items(store, MARKETPLACE) if row["article"] not in archived]
        groups = yandex_economics.catalog_group_ids(store)
        related: dict[str, list[YandexRelatedProduct]] = defaultdict(list)
        for item in products:
            if group := groups.get(item["article"]):
                related[group].append(
                    YandexRelatedProduct(article=item["article"], name=item.get("name") or item["article"])
                )
        for_sku = {
            str(row["sku"]): row for row in metrics.get_snapshot(store, "reputation").get("data") or []
        }
        statuses = yandex_product_statuses.get_statuses(store)
        source_values = yandex_source_values.get_values(store)
        prices = yandex_storefront.get_prices(store)
        for row in products:
            sku = row["article"]
            if article is not None and article != sku:
                continue
            reputation = for_sku.get(sku) or for_sku.get(str(row.get("mp_sku") or "")) or {}
            values = source_values.get(sku, {})
            group = groups.get(sku)
            result.append(
                YandexCatalogProduct(
                    store_name=STORES[store]["name"],
                    store_slug=store,
                    article=sku,
                    name=row.get("name") or sku,
                    barcode=display_barcode(row, MARKETPLACE) or None,
                    image_url=row.get("image_url") or None,
                    mp_sku=row.get("mp_sku") or None,
                    mp_product_id=row.get("mp_product_id") or None,
                    glued_products=[item for item in related[group] if item.article != sku] if group else [],
                    rating=reputation.get("rating"),
                    reviews_count=reputation.get("reviews_count"),
                    is_new=statuses[sku]["status"] == "new" if sku in statuses else None,
                    tag_data=YandexProductTag(
                        goal_week=values.get("goal_week"),
                        goal_day=values.get("goal_day"),
                        status=values.get("stock_status"),
                        ends=values.get("stock_end_week"),
                        code=values.get("abc_code"),
                        fact=values.get("fact_sales"),
                        plan=values.get("plan_sales"),
                    ),
                    price_check=YandexPrices.model_validate(prices.get(sku, {}), extra="ignore"),
                    purchase_price=values.get("purchase_price"),
                    fulfillment_cost=values.get("fulfillment_cost"),
                )
            )
    return result


def read_stock(stores: tuple[StoreSlug, ...], article: str | None) -> list[YandexStockProduct]:
    result: list[YandexStockProduct] = []
    for store_slug in stores:
        store = str(store_slug)
        archived = yandex_assortment.archived_articles(store)
        products = [row for row in db.get_catalog_items(store, MARKETPLACE) if row["article"] not in archived]
        inbound = stock_sheet_inbound.load(store, MARKETPLACE, products)
        stocks = {
            row["article"]: row
            for row in db.get_stock_items(
                store, MARKETPLACE, ("fbs", "fbo"), article=article, include_yandex_sellable=True
            )
        }
        for row in inbound.catalog:
            sku = row["article"]
            if sku in archived or (article is not None and article != sku):
                continue
            quantities = calculations.StockQuantities.model_validate(stocks.get(sku, {}), extra="ignore")
            stock = calculations.physical_stock(sku, quantities, inbound)
            result.append(
                YandexStockProduct(
                    store_slug=store,
                    article=sku,
                    name=row.get("name") or sku,
                    barcode=display_barcode(row, MARKETPLACE) or None,
                    **stock.model_dump(),
                )
            )
    return result


def read_calculations(
    stores: tuple[StoreSlug, ...],
    article: str | None,
    period: EconomicsPeriod,
    today: date,
) -> list[YandexAddressedCalculation | YandexCalculationProduct]:
    products = calculations.load_products(
        stores,
        article=article or "",
        today=today,
        date_from=period.start,
        date_to=period.end,
        include_period_orders=True,
    )
    payloads = [product.model_dump(exclude_unset=True) for product in products]
    product_diagnostics(MARKETPLACE, payloads)
    model = YandexAddressedCalculation if article is not None else YandexCalculationProduct
    result = []
    for product, payload in zip(products, payloads, strict=True):
        economics = payload["economics_7d"]
        # Legacy's period margin is the total profit of the days included in the ROI basis.
        period_profit = product.economics_7d.margin
        economics["profit"] = period_profit
        economics["roi_profit"] = period_profit
        result.append(model.model_validate(payload, extra="ignore"))
    return result
