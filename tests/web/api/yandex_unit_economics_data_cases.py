from __future__ import annotations

import json
from collections.abc import Mapping
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING
from unittest.mock import patch

from sqlalchemy import event, insert, select, update

from app.core.domain import MOSCOW_TIMEZONE
from app.dto.inbound_supplies import InboundItem, InboundStage, InboundSupply
from app.economics.yandex import calculations
from app.infrastructure.database import Database
from app.infrastructure.orm import (
    CatalogBarcodeRecord,
    FulfillmentStockRecord,
    InboundSupplySnapshotRecord,
    MarketplaceStockRecord,
    MarketplaceWarehouseStockRecord,
    OrmBase,
    SalesOrderLineRecord,
    SalesSyncStateRecord,
    StockItemRecord,
    UnitEconomicsYandexSnapshotRecord,
    UnitEconomicsYandexSourceValueRecord,
    YandexStorefrontPriceRecord,
)
from app.repositories import unit_economics_yandex as metrics
from app.repositories import (
    yandex_economics,
    yandex_product_statuses,
    yandex_source_values,
    yandex_storefront,
)
from app.yandex.api import warehouse_stock_quantities

if TYPE_CHECKING:
    from collections.abc import Iterator


CATALOG = "/api/v2/sales/unit-economics-1c/yandex-market"
STOCK = f"{CATALOG}/stock"
CALCULATIONS = f"{CATALOG}/calculations"
LEGACY = "/sales/unit-economics-1c/yandex-market"
ALPHA = "rimili"
BETA = "trusthome"
MARKETPLACE = "YANDEX MARKET"
SKU = "SKU"
TODAY = datetime(2026, 10, 4, 12, tzinfo=MOSCOW_TIMEZONE)
STAMP = TODAY.isoformat()
PERIOD = {"date_from": "2026-10-01", "date_to": "2026-10-03"}


def _supply(
    key: str,
    *items: InboundItem,
    status: str = "VALIDATED",
    stage: InboundStage = "planned",
    unavailable: bool = False,
    confirmed: bool = True,
) -> InboundSupply:
    return InboundSupply(
        key=key,
        supply_id=key,
        status=status,
        status_label=status,
        stage=stage,
        unavailable=unavailable,
        composition_confirmed=confirmed,
        items=items,
    )


def _order(article: str, day: str, amount: float, count: int = 2, cancelled: int = 0) -> dict:
    return {
        "article": article,
        "day": day,
        "orders_count": count,
        "orders_amount": amount,
        "cancel_count": cancelled,
        "cancel_amount": amount * cancelled / count if count else 0,
        "fby_orders_count": count,
        "fby_orders_amount": amount,
    }


def _advertising(article: str, day: str, *, spend: float = 30, delivered: int = 3) -> dict:
    return {
        "article": article,
        "day": day,
        "spend": spend,
        "impressions": 100,
        "clicks": 10,
        "sales_boost": {
            "spend": spend / 3,
            "attributed_amount": 150,
            "attributed_delivered": delivered,
            "delivered": delivered,
        },
        "impressions_boost": {"spend": spend * 2 / 3},
    }


class YandexEconomicsDataCases:
    database: Database

    def _insert_product(self, article: str, **fields: str) -> int:
        with self.database.engine.begin() as conn:
            return conn.execute(
                insert(StockItemRecord)
                .values(
                    **({"name": article, "barcode": ""} | fields),
                    store_slug=ALPHA,
                    marketplace=MARKETPLACE,
                    article=article,
                )
                .returning(StockItemRecord.id)
            ).scalar_one()

    def _fbo(self, quantity: int) -> None:
        with self.database.engine.begin() as conn:
            conn.execute(
                update(MarketplaceStockRecord)
                .where(
                    MarketplaceStockRecord.store_slug == ALPHA,
                    MarketplaceStockRecord.marketplace == MARKETPLACE,
                    MarketplaceStockRecord.article == SKU,
                    MarketplaceStockRecord.scheme == "fbo",
                )
                .values(quantity=quantity)
            )

    def _inbound(self, *supplies: InboundSupply, status: str = "ok", last_success: str = STAMP) -> None:
        clock = self.enterContext(patch("app.exports.stock_sheet_inbound.datetime", wraps=datetime))
        clock.now.return_value = TODAY.astimezone(UTC)
        payload = [item.model_dump(mode="json", exclude_computed_fields=True) for item in supplies]
        with self.database.engine.begin() as conn:
            conn.execute(
                insert(InboundSupplySnapshotRecord).values(
                    store_slug=ALPHA,
                    marketplace=MARKETPLACE,
                    status=status,
                    last_success=last_success,
                    payload_json=json.dumps(payload, ensure_ascii=False),
                )
            )

    def _snapshot(
        self,
        source: str,
        rows: list[dict],
        *,
        store: str = ALPHA,
        start: str | None = None,
        end: str | None = None,
    ) -> None:
        with self.database.engine.begin() as conn:
            conn.execute(
                insert(UnitEconomicsYandexSnapshotRecord).values(
                    store_slug=store,
                    source=source,
                    data_json=json.dumps(rows, ensure_ascii=False),
                    last_attempt_at=STAMP,
                    last_success_at=STAMP,
                    period_from=start,
                    period_to=end,
                )
            )

    def _storefront(
        self,
        article: str = SKU,
        store: str = ALPHA,
        *,
        seller_price: float = 1000,
        spp: float = 10,
        checked_at: str = "2026-09-20T08:00:00+00:00",
    ) -> None:
        with self.database.engine.begin() as conn:
            conn.execute(
                insert(YandexStorefrontPriceRecord).values(
                    store_slug=store,
                    article=article,
                    seller_price=seller_price,
                    buyer_price=850,
                    pay_price=800,
                    spp_percent=spp,
                    pay_discount_percent=5,
                    status="ok",
                    checked_at=checked_at,
                    seller_checked_at=checked_at,
                    price_checked_at=checked_at,
                    pay_checked_at=checked_at,
                    spp_checked_at=checked_at,
                    pay_discount_checked_at=checked_at,
                    target_json='{"internal":"INTERNAL_SOURCE_SENTINEL"}',
                )
            )

    def _source_1c(
        self,
        article: str = SKU,
        store: str = ALPHA,
        *,
        purchase_price: float | None = 120,
        fulfillment_cost: float | None = 25,
    ) -> None:
        with self.database.engine.begin() as conn:
            conn.execute(
                insert(UnitEconomicsYandexSourceValueRecord).values(
                    store_slug=store,
                    article=article,
                    purchase_price=purchase_price,
                    fulfillment_cost=fulfillment_cost,
                    goal_week=5,
                    goal_day=0,
                    stock_status="Достаточно",
                    stock_end_week="42",
                    abc_code="A",
                    fact_sales=2,
                    plan_sales=6,
                    source_sheet_id=777,
                    source_row=14,
                    source_sheet_title="INTERNAL_SOURCE_SENTINEL",
                    synced_at=STAMP,
                )
            )

    def _save_orders(self, store: str, day: str, *orders: dict) -> None:
        metrics.save_daily(store, "orders", list(orders), day, day, STAMP)

    def _save_ads(self, store: str, day: str, *ads: dict) -> None:
        metrics.save_advertising_day(store, list(ads), day, STAMP)

    @contextmanager
    def _record_sql(self, *, parameters: list[tuple] | None = None) -> Iterator[list[str]]:
        statements: list[str] = []

        def observe(_conn, _cursor, statement, arguments, _context, _executemany) -> None:
            statements.append(" ".join(statement.lower().split()))
            if parameters is not None:
                parameters.append(tuple(arguments.values()) if isinstance(arguments, Mapping) else arguments)

        event.listen(self.database.engine, "before_cursor_execute", observe)
        try:
            yield statements
        finally:
            event.remove(self.database.engine, "before_cursor_execute", observe)

    async def _addressed(self, path: str, article: str = SKU, **params: str) -> dict:
        (row,) = await self.get_collection(path, store=ALPHA, article=article, **params)
        self.assertEqual((row["store_slug"], row["article"]), (ALPHA, article))
        return row

    async def _legacy_rows(self, **params: str) -> dict:
        response = await self.request(LEGACY, {"data": "1", **params})
        self.assertEqual(response.status_code, 200, response.text[:300])
        return response.json()

    def _save_calculation_day(self, store: str, day: str) -> None:
        inputs = {
            "seller_price": 1000,
            "buyer_price": 900,
            "buyout_percent": 80,
            "commission_percent": 12,
            "vat_percent": 0,
            "usn_percent": 0,
            "loss_percent": 0,
            "payment_acceptance": 5,
            "acquiring_percent": 1.6,
            "fulfillment_cost": 25,
            "company_commission_percent": 0,
            "delivery_cost": 20,
            "transit_cost": 10,
            "middle_mile": 10,
        }
        if store == ALPHA:
            inputs["purchase_price"] = 120
        yandex_economics.save_day(store, SKU, "COMMON", day, {"day": day, "inputs": inputs})
        yandex_economics.save_day(store, SKU, "FBS", day, {"day": day, "inputs": {"seller_price": 1}})

    def _complete_calculation_period(self) -> None:
        day = "2026-10-03"
        for store in (ALPHA, BETA):
            self._save_orders(store, day)
            self._save_ads(store, day)
            self._save_calculation_day(store, day)

    def _seed_calculations(self) -> None:
        for store, amount in ((ALPHA, 300), (BETA, 700)):
            self._storefront(store=store)
            if store == ALPHA:
                self._source_1c(store=store)
            self._snapshot(
                "buyout",
                [{"article": SKU, "buyout_percent": 80}],
                store=store,
                start="2026-09-20",
                end="2026-10-03",
            )
            self._save_orders(store, "2026-10-01", _order(SKU, "2026-10-01", amount, count=3, cancelled=1))
            self._save_ads(store, "2026-10-01", _advertising(SKU, "2026-10-01"))
            self._save_orders(store, "2026-10-02")
            self._save_ads(store, "2026-10-02")
            self._save_orders(store, "2026-10-04", _order(SKU, "2026-10-04", 1200, count=4, cancelled=1))
            self._save_ads(store, "2026-10-04")
            yandex_economics.save_source(
                store, SKU, "initial:FBY", {"commission_percent": 12}, updated_at=STAMP
            )
            yandex_economics.save_source(
                store, SKU, "initial:FBS", {"commission_percent": 99}, updated_at=STAMP
            )
            with patch("app.repositories.yandex_economics.now", return_value="2026-10-03T12:00:00+03:00"):
                yandex_economics.save_settings(store, SKU, "FBS", {"commission_percent": 99}, 0, "fixture")
            with patch("app.repositories.yandex_economics.now", return_value=STAMP):
                yandex_economics.save_settings(store, SKU, "FBY", {"commission_percent": 12}, 0, "fixture")
            for day in ("2026-10-01", "2026-10-02"):
                self._save_calculation_day(store, day)

    # Тест-кейс: Каталог возвращает сохранённый ассортимент и публичные поля.
    # allureid: b1ebccd2-478b-4139-8c72-9e5e491012c2
    async def test_saved_catalog_fields_and_archive(self) -> None:
        """Тест-кейс: Каталог читает сохранённые значения.
        Ожидается неархивный ассортимент без внутренних полей.
        """
        # Given
        product_id = self._insert_product(
            "NEW",
            name="Новинка без активности",
            image_url="https://test.invalid/offer.jpg",
            mp_sku="market-sku",
            mp_product_id="product-id",
        )
        self._insert_product("ARCH")
        with self.database.engine.begin() as conn:
            conn.execute(insert(CatalogBarcodeRecord).values(stock_item_id=product_id, barcode="123456789"))
        yandex_economics.save_sources(
            ALPHA,
            [(SKU, "catalog_group", {"group_id": "pair"}), ("NEW", "catalog_group", {"group_id": "pair"})],
            updated_at=STAMP,
        )
        yandex_product_statuses.save_check(ALPHA, {"NEW"}, [], TODAY.date(), STAMP)
        self._source_1c("NEW")
        self._storefront("NEW")
        self._snapshot("archive", [{"article": "ARCH"}])
        self._snapshot(
            "reputation",
            [
                {"sku": "market-sku", "rating": 4.6, "reviews_count": 12},
                {"sku": SKU, "rating": None, "reviews_count": 0},
            ],
        )
        # When
        products = {(row["store_slug"], row["article"]): row for row in await self.get_collection(CATALOG)}
        new = await self._addressed(CATALOG, "NEW")
        # Then
        self.assertEqual(set(products), {(ALPHA, SKU), (ALPHA, "NEW"), (BETA, SKU)})
        self.assertEqual(new, products[(ALPHA, "NEW")])
        self.assertEqual(new["name"], "Новинка без активности")
        self.assertEqual(new["image_url"], "https://test.invalid/offer.jpg")
        self.assertEqual(
            (new["mp_sku"], new["mp_product_id"], new["barcode"]), ("market-sku", "product-id", "123456789")
        )
        self.assertEqual((new["rating"], new["reviews_count"], new["is_new"]), (4.6, 12, True))
        self.assertEqual([row["article"] for row in new["glued_products"]], [SKU])
        self.assertEqual((new["purchase_price"], new["fulfillment_cost"]), (120, 25))
        self.assertEqual((new["tag_data"]["goal_day"], new["tag_data"]["code"]), (0, "A"))
        self.assertEqual(products[(ALPHA, SKU)]["reviews_count"], 0)
        self.assertIsNone(products[(ALPHA, SKU)]["rating"])
        exported = json.dumps(new)
        for private_field in ("target_json", "source_sheet", "INTERNAL_SOURCE_SENTINEL"):
            self.assertNotIn(private_field, exported)

    # Тест-кейс: Сохранённая цена отличается от расчётной.
    # allureid: 4ae40bb5-6f3c-4368-b7f4-c39be83404f8
    async def test_observed_prices_differ_from_estimates(self) -> None:
        """Тест-кейс: Устаревшая цена и расчётная замена.
        Ожидаются исходные цены в каталоге и оценка в расчёте.
        """
        # Given
        self._storefront()
        # When
        observed = (await self._addressed(CATALOG))["price_check"]
        estimated = (await self._addressed(CALCULATIONS))["price_check"]
        # Then
        self.assertEqual(
            (observed["seller_price"], observed["buyer_price"], observed["pay_price"]), (1000, 850, 800)
        )
        self.assertEqual(
            (observed["spp_percent"], observed["pay_discount_percent"], observed["status"]), (10, 5, "ok")
        )
        for field in ("seller_checked_at", "price_checked_at", "pay_checked_at", "checked_at"):
            self.assertEqual(datetime.fromisoformat(observed[field]).date().isoformat(), "2026-09-20")
        self.assertEqual(
            (estimated["seller_price"], estimated["buyer_price"], estimated["pay_price"]), (1000, 900, 855)
        )
        self.assertTrue(estimated["buyer_estimated"])
        self.assertTrue(estimated["pay_estimated"])
        self.assertEqual((await self._addressed(CATALOG))["price_check"], observed)

    # Тест-кейс: Каталог независим от источников остатков и вычислений.
    # allureid: 2b6f5127-32d9-4e74-a937-8fee78d8bac2
    async def test_catalog_does_not_read_stock_or_calculations(self) -> None:
        """Тест-кейс: Каталожный пакет и карточка изолированы.
        Ожидаются сохранённые поля без складских или расчётных чтений.
        """
        # Given
        self._storefront()
        # When
        with (
            self._record_sql() as sql,
            patch(
                "app.repositories.unit_economics_yandex.get_snapshots",
                autospec=True,
            ) as get_all_snapshots,
        ):
            rows = await self.get_collection(CATALOG, store=ALPHA)
            addressed = await self._addressed(CATALOG)
        # Then
        self.assertEqual(rows, [addressed])
        self.assertEqual(addressed["price_check"]["seller_price"], 1000)
        self.assertTrue(any("stock_items" in statement for statement in sql))
        get_all_snapshots.assert_not_called()
        for table in (
            "mp_stock",
            "mp_warehouse_stock",
            "ff_stock",
            "inbound_supply_snapshots",
            "unit_economics_yandex_daily_metrics",
            "unit_economics_yandex_loaded_days",
            "yandex_economics_daily",
            "yandex_economics_settings",
            "unit_economics_1c_cabinet_settings",
            "sales_order",
            "sales_sync",
        ):
            with self.subTest(table=table):
                self.assertFalse(any(table in statement for statement in sql), sql)

    # Тест-кейс: Склад независим от истории и расчёта экономики.
    # allureid: b826975a-93ab-483b-ae1e-50838d14c930
    async def test_stock_does_not_read_history_or_calculate(self) -> None:
        """Тест-кейс: Пакетное и адресное складские чтения изолированы.
        Ожидаются количества без вызова расчёта и чтения истории.
        """
        # Given
        self._inbound(_supply("approved", InboundItem(article=SKU, quantity=7)))
        # When
        with (
            self._record_sql() as sql,
            patch("app.yandex.economics.attach", autospec=True) as attach,
            patch("app.economics.wb.calculations.calculate_stock_coverage_days", autospec=True) as days,
        ):
            rows = await self.get_collection(STOCK, store=ALPHA)
            addressed = await self._addressed(STOCK)
        # Then
        self.assertEqual(rows, [addressed])
        self.assertEqual((addressed["fbo"], addressed["inbound"]), (5, 7))
        self.assertTrue(any("mp_stock" in statement for statement in sql))
        attach.assert_not_called()
        days.assert_not_called()
        for table in (
            "unit_economics_yandex_daily_metrics",
            "unit_economics_yandex_loaded_days",
            "yandex_economics_daily",
            "yandex_economics_settings",
            "unit_economics_1c_cabinet_settings",
            "sales_order",
            "sales_sync",
        ):
            with self.subTest(table=table):
                self.assertFalse(any(table in statement for statement in sql), sql)

    # Тест-кейс: Склад нормализует сохранённые остатки FBS, FBY и ФФ.
    # allureid: c19dd4b6-60c3-483c-a901-29544e43df09
    async def test_stock_sums_physical_and_sellable_separately(self) -> None:
        """Тест-кейс: Явный ноль и резерв при нормализации склада.
        Ожидаются отдельные физический итог, остаток к продаже и поставка.
        """
        # Given
        self._fbo(20)
        self._insert_product("OLD-STOCK")
        self._inbound(_supply("approved", InboundItem(article=SKU, quantity=7)))
        common = {"store_slug": ALPHA, "marketplace": MARKETPLACE, "article": SKU}
        warehouse = (
            ("fbs", [{"type": "FIT", "count": 10}, {"type": "AVAILABLE", "count": 0}]),
            ("fbo", [{"type": "FIT", "count": 20}, {"type": "FREEZE", "count": 4}]),
        )
        with self.database.engine.begin() as conn:
            conn.execute(insert(FulfillmentStockRecord).values(**common, fulfillment="FF", quantity=3))
            conn.execute(insert(MarketplaceStockRecord).values(**common, scheme="fbs", quantity=10))
            conn.execute(
                insert(MarketplaceStockRecord).values(
                    **(common | {"article": "OLD-STOCK"}),
                    scheme="fbo",
                    quantity=5,
                )
            )
            for scheme, records in warehouse:
                stock = warehouse_stock_quantities(records)
                conn.execute(
                    insert(MarketplaceWarehouseStockRecord).values(
                        **common,
                        scheme=scheme,
                        warehouse="Весы",
                        quantity=stock.on_hand,
                        available_for_order=stock.available_for_order,
                        reserved=stock.reserved,
                    )
                )
        # When
        rows = {row["article"]: row for row in await self.get_collection(STOCK, store=ALPHA)}
        addressed = await self._addressed(STOCK)
        # Then
        self.assertEqual(rows[SKU], addressed)
        self.assertEqual(
            [addressed[key] for key in ("fbs", "fbo", "fulfillment", "total", "sellable", "inbound")],
            [10, 20, 3, 33, 16, 7],
        )
        self.assertIsNone(rows["OLD-STOCK"]["sellable"])
        self.assertNotIn("days", addressed)

    # Тест-кейс: Склад сохраняет подтверждённый ноль в пути.
    # allureid: f680ab3d-874a-436b-93e8-1b5e46d6d257
    async def test_full_snapshot_without_active_inbound_preserves_zero(self) -> None:
        """Тест-кейс: Завершённая поставка и неподтверждённый план без состава.
        Ожидается подтверждённый ноль в пути.
        """
        # Given
        self._inbound(
            _supply("completed", InboundItem(article=SKU, quantity=9), status="FINISHED", stage="completed"),
            _supply("planned", confirmed=False),
        )
        # When
        stock = await self._addressed(STOCK)
        # Then
        self.assertEqual(stock["inbound"], 0)
        self.assertFalse(stock["inbound_partial"])

    # Тест-кейс: Частичная приёмка сохраняет известную часть поставки.
    # allureid: 89c66500-1db4-4fda-ac55-48e364af6c7b
    async def test_partial_inbound_keeps_known_quantity_and_activity(self) -> None:
        """Тест-кейс: Частично принятая и неопределённая поставки одного товара.
        Ожидается известное количество с признаком неполноты и активность строки.
        """
        # Given
        self._fbo(0)
        self._inbound(
            _supply(
                "part",
                InboundItem(article=SKU, quantity=7, accepted_quantity=3),
                status="WAREHOUSE_HANDLING",
                stage="acceptance",
            ),
            _supply("unknown", InboundItem(article=SKU, quantity=9), unavailable=True),
        )
        # When
        packet = await self.get_collection(STOCK, store=ALPHA)
        stock = await self._addressed(STOCK)
        calculated = await self.get_collection(CALCULATIONS, store=ALPHA)
        # Then
        self.assertEqual(packet, [stock])
        self.assertEqual((stock["inbound"], stock["inbound_partial"], stock["total"]), (4, True, 0))
        self.assertEqual([row["article"] for row in calculated], [SKU])

    # Тест-кейс: Недоступный снимок оставляет количество в пути неизвестным.
    # allureid: 247b0ea9-4510-426c-b60f-0df6602bfbea
    async def test_stale_inbound_snapshot_is_unknown(self) -> None:
        """Тест-кейс: Сохранённая поставка из устаревшего снимка.
        Ожидается физический остаток и неизвестное количество в пути.
        """
        # Given
        self._fbo(2)
        self._inbound(
            _supply("prior", InboundItem(article=SKU, quantity=7)), last_success="2026-09-01T12:00:00+03:00"
        )
        # When
        stock = await self._addressed(STOCK)
        # Then
        self.assertEqual(stock["fbo"], 2)
        self.assertIsNone(stock["inbound"])
        self.assertTrue(stock["inbound_partial"])

    # Тест-кейс: Адресный запрос сохраняет неоднозначность поставки.
    # allureid: 6fe63a82-3fca-4638-b683-eda11d64e07f
    async def test_inbound_matching_uses_entire_catalog_in_addressed_request(self) -> None:
        """Тест-кейс: Дубликаты идентификатора и штрихкода.
        Ожидается одинаковая неполнота в пакете и адресном чтении.
        """
        # Given
        for article in ("SKU-A", "SKU-B"):
            self._insert_product(article, mp_sku="shared-sku")
        for article in ("BAR-A", "BAR-B"):
            self._insert_product(article, barcode="123456789")
        self._inbound(
            _supply(
                "mixed",
                InboundItem(sku="shared-sku", quantity=8),
                InboundItem(barcode="123456789", quantity=10),
                InboundItem(article="SKU-A", quantity=2),
            ),
        )
        # When
        stocks = {row["article"]: row for row in await self.get_collection(STOCK, store=ALPHA)}
        calculations = await self.get_collection(CALCULATIONS, store=ALPHA)
        # Then
        self.assertEqual({row["article"] for row in calculations}, {SKU, "SKU-A"})
        for article, quantity in (("SKU-A", 2), ("SKU-B", None), ("BAR-A", None), ("BAR-B", None)):
            with self.subTest(article=article):
                addressed = await self._addressed(STOCK, article)
                self.assertEqual(addressed, stocks[article])
                self.assertTrue(addressed["inbound_partial"])
                self.assertEqual(addressed["inbound"], quantity)
        for article in ("SKU-A", "BAR-A"):
            addressed = await self._addressed(CALCULATIONS, article)
            before = (await self._legacy_rows(store=ALPHA, article=article))["product"]
            self.assertIn(stocks[article]["inbound_message"], addressed["data_errors"])
            self.assertEqual(addressed["data_errors"], before["data_errors"])

    # Тест-кейс: Склад и расчёт возвращают позицию только из поставки.
    # allureid: 1249935c-7020-48d2-8935-e29cc14bbd4f
    async def test_inbound_only_item_has_no_catalog_row(self) -> None:
        """Тест-кейс: Подтверждённая поставка отсутствующего в каталоге артикула.
        Ожидается доступность позиции на складе и в расчёте.
        """
        # Given
        self._inbound(
            _supply(
                "inbound-only",
                InboundItem(
                    article="INBOUND",
                    barcode="123456789",
                    name="Название в поставке",
                    quantity=6,
                ),
            )
        )
        # When
        catalog = await self.get_collection(CATALOG, store=ALPHA)
        missing = await self.request(CATALOG, {"store": ALPHA, "article": "INBOUND"})
        stocks = await self.get_collection(STOCK, store=ALPHA)
        calculations = await self.get_collection(CALCULATIONS, store=ALPHA)
        addressed_stock = await self._addressed(STOCK, "INBOUND")
        addressed_calc = await self._addressed(CALCULATIONS, "INBOUND")
        # Then
        self.assertNotIn("INBOUND", {row["article"] for row in catalog})
        self.assertEqual(missing.status_code, 404)
        self.assertIn(addressed_stock, stocks)
        self.assertEqual(
            [addressed_stock[field] for field in ("name", "barcode", "inbound", "total")],
            ["Название в поставке", "123456789", 6, 0],
        )
        self.assertIn(addressed_calc["article"], {row["article"] for row in calculations})

    # Тест-кейс: Фильтр активности сохраняет независимые основания отбора.
    # allureid: a8408bc6-7636-4795-9796-478b3f403ade
    async def test_batch_activity_keeps_each_legacy_basis(self) -> None:
        """Тест-кейс: Остаток, поставка, оборот, доставка и расход до округления.
        Ожидается по одной активной строке на основание и доступность тихого товара адресно.
        """
        # Given
        for article in ("ARRIVAL", "TURNOVER", "DELIVERED", "TINY-AD", "QUIET", "CANCELLED"):
            self._insert_product(article)
        self._inbound(_supply("car", InboundItem(article="ARRIVAL", quantity=2)))
        day = "2026-10-03"
        self._save_orders(
            ALPHA, day, _order("TURNOVER", day, 500), _order("CANCELLED", day, 200, cancelled=2)
        )
        self._save_ads(
            ALPHA,
            day,
            _advertising("DELIVERED", day, spend=0, delivered=1),
            _advertising("TINY-AD", day, spend=0.001, delivered=0),
        )
        # When
        packet = {row["article"]: row for row in await self.get_collection(CALCULATIONS, store=ALPHA)}
        legacy = await self._legacy_rows()
        # Then
        self.assertEqual(set(packet), {SKU, "ARRIVAL", "TURNOVER", "DELIVERED", "TINY-AD"})
        self.assertEqual(
            set(packet), {row["article"] for row in legacy["products"] if row["store_slug"] == ALPHA}
        )
        self.assertEqual(packet["TINY-AD"]["advertising"]["spend"], 0)
        for path in (CATALOG, STOCK, CALCULATIONS):
            await self._addressed(path, "QUIET")

    # Тест-кейс: Пакетный расчёт FBY совпадает с legacy и отдаёт основания итогов.
    # allureid: bee7fe5f-dea8-45f5-a2b5-449d5b715f08
    async def test_batch_calculations_match_legacy_and_expose_totals_bases(self) -> None:
        """Тест-кейс: Одни снимки, периоды и кабинеты в двух HTTP-контрактах.
        Ожидаются совпадающие расчёты, покрытия и основания итогов без истории.
        """
        # Given
        self._seed_calculations()
        # When
        packet = {
            (row["store_slug"], row["article"]): row
            for row in await self.get_collection(CALCULATIONS, **PERIOD)
        }
        legacy = {
            (row["store_slug"], row["article"]): row
            for row in (await self._legacy_rows(**PERIOD))["products"]
        }
        # Then
        self.assertEqual(set(packet), {(ALPHA, SKU), (BETA, SKU)})
        self.assertEqual(packet.keys(), legacy.keys())
        for key, row in packet.items():
            with self.subTest(key=key):
                before = legacy[key]
                self.assertFalse(row.get("ym_economics"))
                self.assertNotIn("history", row)
                for block, fields in (
                    ("price", ("current", "with_spp", "with_wallet")),
                    ("price_check", ("buyer_estimated", "pay_estimated")),
                    (
                        "current_economics",
                        (
                            "margin",
                            "roi",
                            "orders",
                            "buyout_percent",
                            "day_profit",
                            "expected_buyouts",
                            "day_purchase_value",
                            "daily_complete",
                        ),
                    ),
                    (
                        "economics_7d",
                        (
                            "turnover",
                            "margin",
                            "roi",
                            "roi_purchase_value",
                            "turnover_coverage",
                        ),
                    ),
                    (
                        "advertising",
                        (
                            "drr",
                            "spend",
                            "sales_spend",
                            "sales_revenue",
                            "impression_spend",
                            "impressions_order_basis",
                            "clicks",
                            "impressions",
                            "coverage",
                            "drr_coverage",
                        ),
                    ),
                    ("stock", ("days", "orders_21d", "average_daily_orders", "coverage")),
                ):
                    for field in fields:
                        self.assertEqual(row[block][field], before[block][field], (block, field))
                self.assertEqual(row["data_errors"], before["data_errors"])
                coverage = before["economics_7d"]["margin_coverage"]
                self.assertEqual(
                    row["economics_7d"]["coverage"],
                    {
                        field: coverage[field]
                        for field in (
                            "complete",
                            "days",
                            "expected_days",
                            "missing_parameters",
                            "unavailable_dates",
                        )
                    },
                )
                self.assertEqual(row["economics_7d"]["profit"], before["ym_economics"]["period"]["margin"])
                self.assertEqual(row["economics_7d"]["roi_profit"], row["economics_7d"]["profit"])
                self.assertEqual(row["economics_7d"]["orders"], 2)
        first = packet[(ALPHA, SKU)]
        self.assertEqual(first["economics_7d"]["turnover"], 200)
        self.assertEqual(first["economics_7d"]["turnover_coverage"]["missing_dates"], ["2026-10-03"])
        first_ad = first["advertising"]
        self.assertEqual(
            [
                first_ad[field]
                for field in (
                    "sales_spend",
                    "sales_revenue",
                    "impression_spend",
                    "impressions_order_basis",
                    "clicks",
                    "impressions",
                )
            ],
            [10, 150, 20, 160, 10, 100],
        )

        # Given: точечный рекламный снимок периода и пробел в дневном покрытии.
        self._snapshot("advertising", [{"article": SKU, "spend": 70}], start="2026-10-01", end="2026-10-03")
        # When: читаем период со снимком до и после подтверждения последнего дня.
        for complete, spend in ((False, 70), (True, 30)):
            with self.subTest(complete=complete):
                if complete:
                    self._complete_calculation_period()
                packet_row = next(
                    item
                    for item in await self.get_collection(CALCULATIONS, **PERIOD)
                    if (item["store_slug"], item["article"]) == (ALPHA, SKU)
                )
                legacy_row = next(
                    item
                    for item in (await self._legacy_rows(**PERIOD))["products"]
                    if (item["store_slug"], item["article"]) == (ALPHA, SKU)
                )
                # Then: обе версии используют выбранный источник расходов и совпадают по покрытию.
                for field, value in packet_row["advertising"].items():
                    self.assertEqual(value, legacy_row["advertising"][field], field)
                self.assertEqual(packet_row["advertising"]["spend"], spend)
                self.assertTrue(packet_row["advertising"]["coverage"]["complete"])
                self.assertEqual(packet_row["advertising"]["drr_coverage"]["complete"], complete)
                self.assertEqual(packet_row["economics_7d"]["coverage"]["complete"], complete)
                self.assertEqual(packet_row["economics_7d"]["turnover_coverage"]["complete"], complete)
                for field in ("turnover", "margin", "purchase_value", "roi_purchase_value", "roi"):
                    self.assertEqual(packet_row["economics_7d"][field], legacy_row["economics_7d"][field])

    # Тест-кейс: Адресный расчёт включает параметры, расходы и дневную историю.
    # allureid: 3ee92b8a-aafd-4dd0-8c7a-dfd31c0ead4a
    async def test_addressed_calculation_has_fby_parameters_and_daily_gaps(self) -> None:
        """Тест-кейс: Запрошенный товар со своими данными и днями периода.
        Ожидаются параметры и расходы FBY, известный ноль и пропуск в истории.
        """
        # Given
        self._seed_calculations()
        # When
        row = await self._addressed(CALCULATIONS, **PERIOD)
        legacy = (await self._legacy_rows(store=ALPHA, article=SKU, **PERIOD))["product"]
        # Then
        calculated = row["ym_economics"]
        self.assertEqual(calculated["scheme"], "FBY")
        self.assertEqual(calculated["values"]["commission_percent"], 12)
        self.assertEqual(calculated["values"]["purchase_price"], 120)
        for block in ("result", "calculator_result"):
            self.assertEqual(calculated[block]["costs"], legacy["ym_economics"][block]["costs"])
            self.assertEqual(calculated[block]["costs"]["commission"], 120)
        history = calculated["history"]
        self.assertEqual([day["day"] for day in history], ["2026-10-01", "2026-10-02", "2026-10-03"])
        self.assertEqual([day["net_orders_count"] for day in history], [2, 0, None])
        self.assertEqual([day["advertising_spend"] for day in history], [30, 0, None])
        self.assertEqual([day["complete"] for day in history], [True, True, False])
        for day, before in zip(history, legacy["ym_economics"]["history"], strict=True):
            self.assertEqual(day["profit"], before["profit"])
            self.assertEqual(day["expected_buyouts"], before["expected_buyouts"])
            self.assertEqual(day["messages"], before["messages"])
        self.assertEqual(row["current_economics"]["orders"], 3)

        # Given: третий день закрыт с известным нулём заказов и рекламы.
        self._complete_calculation_period()
        # When: повторяем адресные запросы на полном периоде.
        complete = await self._addressed(CALCULATIONS, **PERIOD)
        legacy_complete = (await self._legacy_rows(store=ALPHA, article=SKU, **PERIOD))["product"]
        # Then: обе версии сохраняют порядок, показатели и покрытие полного периода.
        full_history = complete["ym_economics"]["history"]
        self.assertEqual([day["day"] for day in full_history], [day["day"] for day in history])
        self.assertEqual([day["net_orders_count"] for day in full_history], [2, 0, 0])
        self.assertEqual([day["advertising_spend"] for day in full_history], [30, 0, 0])
        for day, old_day in zip(full_history, legacy_complete["ym_economics"]["history"], strict=True):
            self.assertTrue(day["complete"])
            for field in ("day", "profit", "expected_buyouts", "advertising_spend", "messages"):
                self.assertEqual(day[field], old_day[field], field)
        self.assertTrue(complete["economics_7d"]["complete"])
        for field in ("margin", "roi", "roi_purchase_value", "turnover_coverage"):
            self.assertEqual(complete["economics_7d"][field], legacy_complete["economics_7d"][field])
        for field in ("advertising_spend", "advertising_per_buyout", "plan_drr"):
            self.assertEqual(
                complete["ym_economics"]["calculator_values"][field],
                legacy_complete["ym_economics"]["calculator_values"][field],
                field,
            )

        # Given: отрицательная корректировка стоимости фулфилмента в сохранённой 1С.
        with self.database.engine.begin() as conn:
            conn.execute(
                update(UnitEconomicsYandexSourceValueRecord)
                .where(
                    UnitEconomicsYandexSourceValueRecord.store_slug == ALPHA,
                    UnitEconomicsYandexSourceValueRecord.article == SKU,
                )
                .values(fulfillment_cost=-5)
            )
        # When: выполняем тот же адресный расчёт.
        adjusted = (await self._addressed(CALCULATIONS, **PERIOD))["ym_economics"]
        # Then: сохранённая сумма доступна в обоих read-only наборах параметров.
        self.assertEqual(adjusted["values"]["fulfillment_cost"], -5)
        self.assertEqual(adjusted["calculator_values"]["fulfillment_cost"], -5)

    # Тест-кейс: Период расчёта не меняет текущий день и окно спроса.
    # allureid: 73d13c6f-fd05-4d8e-ba6f-12a060d75869
    async def test_selected_period_preserves_today_and_stock_demand_window(self) -> None:
        """Тест-кейс: Два разных периода метрик одного товара.
        Ожидаются разные обороты и прежние показатели сегодня и запаса.
        """
        # Given
        self._seed_calculations()
        self._save_orders(ALPHA, "2026-09-21", _order(SKU, "2026-09-21", 41))
        # When
        preset = await self._addressed(CALCULATIONS, period_days="7")
        custom = await self._addressed(CALCULATIONS, date_from="2026-09-20", date_to="2026-09-22")
        # Then
        self.assertEqual(preset["economics_7d"]["turnover"], 200)
        self.assertEqual(custom["economics_7d"]["turnover"], 41)
        self.assertEqual(preset["current_economics"], custom["current_economics"])
        self.assertEqual(preset["current_economics"]["orders"], 3)
        self.assertEqual(preset["stock"], custom["stock"])
        self.assertEqual(preset["stock"]["average_daily_orders"], 1.75)
        self.assertIsNotNone(preset["stock"]["days"])

    # Тест-кейс: Расчёт читает каждый набор дневных данных один раз на кабинет.
    # allureid: 30e60d66-da77-43c6-a60e-040d9e64dd6f
    async def test_calculations_reuse_store_reads(self) -> None:
        """Тест-кейс: Повторное использование источников в двух кабинетах.
        Ожидается один запрос дневных строк и подтверждений на кабинет.
        """
        # Given
        self._seed_calculations()
        self.stores = (ALPHA, BETA)
        # When
        parameters = []
        with self._record_sql(parameters=parameters) as statements:
            rows = await self.get_collection(CALCULATIONS, period_days="7")
        # Then
        self.assertEqual(
            {row["store_slug"]: row["economics_7d"]["turnover"] for row in rows}, {ALPHA: 200, BETA: 466.67}
        )
        history_reads = [
            sql
            for sql in statements
            if "unit_economics_yandex_daily_metrics" in sql and "unit_economics_yandex_loaded_days" in sql
        ]
        self.assertEqual(len(history_reads), 2)
        for table in (
            "unit_economics_yandex_daily_metrics",
            "unit_economics_yandex_loaded_days",
            "unit_economics_yandex_source_values",
            "yandex_storefront_prices",
        ):
            with self.subTest(table=table):
                reads = [
                    (sql, args) for sql, args in zip(statements, parameters, strict=True) if table in sql
                ]
                self.assertCountEqual(
                    [{ALPHA, BETA}.intersection(args) for _, args in reads], [{ALPHA}, {BETA}]
                )
                if table in ("unit_economics_yandex_source_values", "yandex_storefront_prices"):
                    self.assertCountEqual([tuple(args) for _, args in reads], [(ALPHA,), (BETA,)])
                    for query, _ in reads:
                        self.assertNotIn("*", query.partition(" from ")[0])
                        self.assertRegex(query, r"where\s+\S*store_slug\s*=")
                        self.assertNotRegex(query, r"article\s*=")
        self._save_orders(ALPHA, "2026-10-01", _order(SKU, "2026-10-01", 80))
        (updated,) = await self.get_collection(CALCULATIONS, store=ALPHA, period_days="7")
        self.assertEqual(updated["economics_7d"]["turnover"], 80)

    # Тест-кейс: У периода, текущего дня, спроса и выкупа свои границы.
    # allureid: bbc5984b-eb16-4301-939a-99abae6537d7
    async def test_calculation_windows_cross_moscow_midnight(self) -> None:
        """Тест-кейс: Повтор расчёта по разные стороны полуночи МСК.
        Ожидается переход текущего дня в пресет при сохранении границ своего периода.
        """
        # Given
        self._seed_calculations()
        self.now = TODAY.replace(hour=23, minute=59)
        # When
        old = self.assert_contract(await self.request(CALCULATIONS, {"store": ALPHA, "period_days": "7"}))
        self.now += timedelta(minutes=1)
        new = self.assert_contract(await self.request(CALCULATIONS, {"store": ALPHA, "period_days": "7"}))
        (custom,) = await self.get_collection(CALCULATIONS, store=ALPHA, **PERIOD)
        # Then
        past, present = old["calculations"][0], new["calculations"][0]
        self.assertEqual((old["period_to"], new["period_to"]), ("2026-10-03", "2026-10-04"))
        self.assertEqual(
            (past["current_economics"]["orders"], present["current_economics"]["orders"]), (3, None)
        )
        self.assertEqual((past["economics_7d"]["turnover"], present["economics_7d"]["turnover"]), (200, 1100))
        self.assertEqual(custom["economics_7d"]["turnover"], 200)
        self.assertEqual(custom["stock"], present["stock"])
        self.assertEqual(present["stock"]["period_to"], "2026-10-05")
        self.assertEqual(present["advertising"]["buyout_period_to"], "2026-10-03")

    # Тест-кейс: Дневная загрузка и снимок перекрывают старые заказы.
    # allureid: a5df1f93-fa00-4119-9b8f-500103b968c9
    async def test_orders_source_priority_including_confirmed_zero(self) -> None:
        """Тест-кейс: Пересекающиеся данные трёх источников.
        Ожидаются 600 за пять дней и подтверждённый ноль в отдельном запросе.
        """
        # Given
        days = metrics.days_between("2026-09-29", "2026-10-03")
        self._snapshot(
            "orders",
            [_order(SKU, day, amount) for day, amount in zip(days[:3], (900, 900, 200), strict=True)],
            store=ALPHA,
            start=days[0],
            end=days[3],
        )
        self._save_orders(ALPHA, days[0], _order(SKU, days[0], 100))
        self._save_orders(ALPHA, days[1])
        with self.database.engine.begin() as conn:
            conn.execute(
                insert(SalesSyncStateRecord).values(
                    store_slug=ALPHA,
                    marketplace=MARKETPLACE,
                    last_attempt_at=STAMP,
                    last_success_at=days[-1] + "T12:00:00+03:00",
                    lookback_days=1,
                )
            )
            conn.execute(
                insert(SalesOrderLineRecord),
                [
                    {
                        "store_slug": ALPHA,
                        "marketplace": MARKETPLACE,
                        "article": SKU,
                        "order_key": day,
                        "line_key": "1",
                        "scheme": "FBY",
                        "ordered_at": day + "T12:00:00+03:00",
                        "quantity": 1,
                        "order_amount": amount,
                        "synced_at": STAMP,
                    }
                    for day, amount in zip(days, (9000, 9000, 2000, 800, 300), strict=True)
                ],
            )
        # When
        (span,) = await self.get_collection(CALCULATIONS, store=ALPHA, date_from=days[0], date_to=days[-1])
        (zero,) = await self.get_collection(CALCULATIONS, store=ALPHA, date_from=days[1], date_to=days[1])
        # Then
        self.assertEqual(span["economics_7d"]["turnover"], 600)
        self.assertEqual(span["economics_7d"]["turnover_coverage"]["dates"], days)
        self.assertEqual(zero["economics_7d"]["turnover"], 0)
        self.assertTrue(zero["economics_7d"]["turnover_coverage"]["complete"])

    # Тест-кейс: Подтверждение дня публикуется вместе с метриками.
    # allureid: 00bfd6ed-4a2f-4c51-89e6-d01e37db27aa
    async def test_calculation_sees_atomically_published_day(self) -> None:
        """Тест-кейс: Запросы до и после публикации нового дня.
        Ожидаются неполные 100 до записи и полные 150 после записи.
        """
        # Given
        self._save_orders(ALPHA, "2026-10-01", _order(SKU, "2026-10-01", 100))
        self._save_orders(ALPHA, "2026-10-02")
        # When
        (before,) = await self.get_collection(CALCULATIONS, store=ALPHA, **PERIOD)
        self._save_orders(ALPHA, "2026-10-03", _order(SKU, "2026-10-03", 50))
        (after,) = await self.get_collection(CALCULATIONS, store=ALPHA, **PERIOD)
        # Then
        self.assertEqual(before["economics_7d"]["turnover"], 100)
        self.assertFalse(before["economics_7d"]["turnover_coverage"]["complete"])
        self.assertEqual(after["economics_7d"]["turnover"], 150)
        self.assertTrue(after["economics_7d"]["turnover_coverage"]["complete"])

    # Тест-кейс: Адресный расчёт ограничивает тяжёлые чтения артикулом.
    # allureid: 202fc643-1e14-46a9-832b-4bdaf9b35c4c
    async def test_addressed_calculation_limits_heavy_reads(self) -> None:
        """Тест-кейс: У товара и его соседа разные заказы и общий кабинет.
        Ожидается адресный фильтр метрик, 1С, цен и старых заказов.
        """
        # Given
        self._seed_calculations()
        self.add_product(ALPHA, "OTHER")
        with self.database.engine.begin() as conn:
            conn.execute(
                update(StockItemRecord)
                .where(
                    StockItemRecord.store_slug == ALPHA,
                    StockItemRecord.article.in_((SKU, "OTHER")),
                )
                .values(mp_sku="shared-sku")
            )
        self._inbound(_supply("shared", InboundItem(sku="shared-sku", quantity=8)))
        self._save_orders(ALPHA, "2026-10-03", _order("OTHER", "2026-10-03", 900))
        # When
        parameters = []
        with self._record_sql(parameters=parameters) as statements:
            product = await self._addressed(CALCULATIONS, **PERIOD)
        # Then
        self.assertEqual(product["economics_7d"]["turnover"], 200)
        self.assertIsNone(product["ym_economics"]["history"][-1]["profit"])
        stock = await self._addressed(STOCK)
        self.assertTrue(stock["inbound_partial"])
        self.assertIsNone(stock["inbound"])
        self.assertIn(stock["inbound_message"], product["data_errors"])
        for table in (
            "unit_economics_yandex_daily_metrics",
            "unit_economics_yandex_source_values",
            "yandex_storefront_prices",
            "sales_order_lines",
        ):
            matching = [
                (statement, args)
                for statement, args in zip(statements, parameters, strict=True)
                if table in statement
            ]
            self.assertEqual(len(matching), 1, table)
            ((query, args),) = matching
            self.assertRegex(query, r"article\s*=\s*(?:\?|%s|%\(\w+\)s)(?:::varchar)?(?:\s|\)|$)")
            self.assertIn(SKU, args)
            if table in ("unit_economics_yandex_source_values", "yandex_storefront_prices"):
                self.assertNotIn("*", query.partition(" from ")[0])
                self.assertRegex(query, r"store_slug\s*=")
                self.assertCountEqual(args, (ALPHA, SKU))

    # Тест-кейс: Полный период имеет одно компактное покрытие и общие даты в корне.
    # allureid: 6910efb3-7ebd-4f25-82d0-574852b2097e
    async def test_compact_full_period_with_independent_source_windows(self) -> None:
        """Тест-кейс: Подтверждённый период из трёх дней.
        Ожидаются три известных дня и отдельные периоды спроса и выкупа.
        """
        # Given
        self._seed_calculations()
        self._save_orders(ALPHA, "2026-10-03")
        metrics.save_daily(ALPHA, "advertising", [], "2026-10-03", "2026-10-03", STAMP)
        # When
        packet = self.assert_contract(await self.request(CALCULATIONS, {"store": ALPHA, **PERIOD}))
        (row,) = packet["calculations"]
        # Then
        self.assertEqual(
            (packet["period_from"], packet["period_to"], packet["period_days"]),
            (PERIOD["date_from"], PERIOD["date_to"], 3),
        )
        self.assertEqual(
            row["economics_7d"]["coverage"],
            {
                "complete": True,
                "days": 3,
                "expected_days": 3,
                "missing_parameters": {},
                "unavailable_dates": [],
            },
        )
        self.assertTrue(row["advertising"]["coverage"]["complete"])
        self.assertFalse(row["advertising"]["drr_coverage"]["complete"])
        self.assertTrue({"period_from", "period_to", "period_days"}.isdisjoint(row["advertising"]))
        self.assertEqual(row["advertising"]["buyout_period_from"], "2026-09-20")
        self.assertEqual(row["stock"]["period_days"], 21)

    # Тест-кейс: Прибыль и причины ROI разделены при нуле выкупов.
    # allureid: 2102d9e0-1c45-4777-b1b4-cb69f7cd53f6
    async def test_current_profit_with_advertising_and_zero_orders(self) -> None:
        """Тест-кейс: Известная реклама и ноль заказов при неизвестной закупке.
        Ожидается прибыль −30 и отдельная причина недоступности ROI.
        """
        # Given
        self._seed_calculations()
        self._save_orders(BETA, "2026-10-04")
        self._save_ads(BETA, "2026-10-04", _advertising(SKU, "2026-10-04", spend=30))
        # When
        (packet,) = await self.get_collection(CALCULATIONS, store=BETA)
        (detail,) = await self.get_collection(CALCULATIONS, store=BETA, article=SKU)
        # Then
        today = packet["current_economics"]
        self.assertEqual(today, detail["current_economics"])
        self.assertEqual(
            (today["day_profit"], today["roi"], today["purchase_value"], today["day_purchase_value"]),
            (-30, None, None, 0),
        )
        self.assertTrue(any("нет выкупленных товаров" in message for message in today["issues"]["roi"]))
        self.assertFalse(any("нет выкупленных товаров" in message for message in today["issues"]["margin"]))

    # Тест-кейс: Именованные причины неполного покрытия.
    # allureid: d5071435-dfb2-4e82-a63e-9088c5163123
    async def test_named_missing_parameters(self) -> None:
        """Тест-кейс: Частичный период с неизвестной закупкой.
        Ожидается список дат и кодов с прежней сериализацией по датам.
        """
        # Given
        from app.economics.period import parse_economics_period
        from app.economics.yandex.read_api import read_calculations

        self._seed_calculations()
        today = TODAY.date()
        period = parse_economics_period(today, None, **PERIOD)
        # When
        (row,) = read_calculations((BETA,), None, period, today)
        coverage = row.economics_7d.coverage
        data = coverage.model_dump(mode="json")
        # Then
        self.assertEqual((coverage.days, coverage.expected_days), (2, 3))
        self.assertEqual(data["unavailable_dates"], ["2026-10-03"])
        self.assertIsNotNone(row.economics_7d.margin)
        self.assertIsNone(row.economics_7d.roi)
        reasons = {item.day.isoformat(): item.codes for item in coverage.missing_parameters}
        self.assertIn("purchase_price", reasons["2026-10-01"])
        self.assertEqual(data["missing_parameters"], reasons)
        data["missing_parameters"] = {"2026-10-01": ["future_fee"]}
        self.assertEqual(type(coverage).model_validate(data).model_dump(mode="json"), data)

    # Тест-кейс: Пакет сохраняет вычислимую прибыль и коды причин частичного периода.
    # allureid: 5507b377-53c9-46ca-8a7e-ff3a8df3e1e8
    async def test_compact_partial_period(self) -> None:
        """Тест-кейс: День с неизвестной закупкой, подтверждённый ноль и пропуск.
        Ожидается одно покрытие пакета и подробное покрытие в карточке.
        """
        # Given
        self._seed_calculations()
        # When
        (packet,) = await self.get_collection(CALCULATIONS, store=BETA, **PERIOD)
        (addressed,) = await self.get_collection(CALCULATIONS, store=BETA, article=SKU, **PERIOD)
        # Then
        compact, detailed = packet["economics_7d"], addressed["economics_7d"]
        self.assertIn("coverage", compact)
        coverage = compact["coverage"]
        self.assertEqual(
            set(coverage), {"complete", "days", "expected_days", "missing_parameters", "unavailable_dates"}
        )
        self.assertEqual((coverage["complete"], coverage["days"], coverage["expected_days"]), (False, 2, 3))
        self.assertEqual(coverage["unavailable_dates"], ["2026-10-03"])
        self.assertIn("purchase_price", coverage["missing_parameters"]["2026-10-01"])
        self.assertEqual(coverage["missing_parameters"], detailed["margin_coverage"]["missing_parameters"])
        self.assertTrue(
            {
                "messages",
                "margin_coverage",
                "roi_coverage",
                "period_from",
                "period_to",
                "period_days",
            }.isdisjoint(compact)
        )
        self.assertIsNotNone(compact["margin"])
        self.assertEqual(compact["margin"], detailed["margin"])
        self.assertIsNone(compact["roi_purchase_value"])
        self.assertIsNone(compact["roi"])

    # Тест-кейс: Источники цен передаются признаками и описаны в OpenAPI.
    # allureid: 2eec0a6f-14e9-41d0-8aef-6e95b083da2b
    async def test_calculation_price_flags(self) -> None:
        """Тест-кейс: Цена в пакете, карточке и опубликованной схеме.
        Ожидается признак свежести продавца без поля origins.
        """
        # Given
        self._storefront()
        self.add_product(ALPHA, "FRESH", 1)
        self._storefront("FRESH", checked_at=STAMP)
        with self.database.engine.begin() as conn:
            conn.execute(
                update(YandexStorefrontPriceRecord)
                .where(
                    YandexStorefrontPriceRecord.store_slug == ALPHA,
                    YandexStorefrontPriceRecord.article == "FRESH",
                )
                .values(buyer_seller_price=1000, pay_seller_price=1000, pay_buyer_price=850)
            )
        self.add_product(ALPHA, "NO-PRICE", 1)
        fresh = yandex_storefront.fresh
        # When
        with patch.object(yandex_storefront, "fresh", side_effect=lambda timestamp: fresh(timestamp, TODAY)):
            packet = {row["article"]: row for row in await self.get_collection(CALCULATIONS, store=ALPHA)}
            addressed = {
                article: await self._addressed(CALCULATIONS, article)
                for article in ("FRESH", SKU, "NO-PRICE")
            }
        catalog = await self._addressed(CATALOG)
        schema = (await self.request("/openapi.json")).json()

        def schema_properties(ref: str) -> dict:
            return schema["components"]["schemas"][ref.split("/")[-1]]["properties"]

        # Then
        for article, values, flags in (
            ("FRESH", (1000, 850, 800), (True, False, False)),
            (SKU, (1000, 900, 855), (False, True, True)),
            ("NO-PRICE", (None, None, None), (False, False, False)),
        ):
            with self.subTest(article=article):
                row = addressed[article]
                self.assertEqual(packet[article]["price"], row["price"])
                self.assertEqual(packet[article]["price_check"], row["price_check"])
                self.assertEqual(
                    row["price"], dict(zip(("current", "with_spp", "with_wallet"), values, strict=True))
                )
                self.assertNotIn("origins", row["price_check"])
                self.assertEqual(
                    tuple(
                        row["price_check"][key]
                        for key in ("seller_fresh", "buyer_estimated", "pay_estimated")
                    ),
                    flags,
                )
        self.assertEqual(
            tuple(catalog["price_check"][key] for key in ("seller_price", "buyer_price", "pay_price")),
            (1000, 850, 800),
        )
        response = schema["paths"][CALCULATIONS]["get"]["responses"]["200"]["content"]["application/json"]
        rows = schema_properties(response["schema"]["$ref"])["calculations"]["items"]["anyOf"]
        self.assertEqual(len(rows), 2)
        for row in rows:
            price_check = schema_properties(schema_properties(row["$ref"])["price_check"]["$ref"])
            self.assertNotIn("origins", price_check)
            self.assertLessEqual(
                {
                    "seller_price",
                    "buyer_price",
                    "pay_price",
                    "seller_fresh",
                    "buyer_estimated",
                    "pay_estimated",
                },
                price_check.keys(),
            )

    # Тест-кейс: Именованные источники 1С и цен для конкретного товара.
    # allureid: 02e8e9c8-4250-407a-b469-01a23f6f2e6e
    async def test_calculation_receives_article_sources(self) -> None:
        """Тест-кейс: Выбор источников для двух артикулов и двух кабинетов.
        Ожидается передача моделей репозитория и расчётного выкупа в сборку строки.
        """
        # Given
        self.add_product(ALPHA, "SKU-B", 1)
        expected = (
            (ALPHA, SKU, 120, 25, 1000, 10, 900, 80),
            (ALPHA, "SKU-B", 210, 37, 1500, 12, 1320, 40),
            (BETA, SKU, 310, 49, 2000, 15, 1700, None),
        )
        for store, article, purchase, fulfillment, seller, spp, _, _ in expected:
            self._source_1c(article, store, purchase_price=purchase, fulfillment_cost=fulfillment)
            self._storefront(article, store, seller_price=seller, spp=spp)
            self._save_orders(store, "2026-10-04", _order(article, "2026-10-04", 1000))
        self._save_ads(ALPHA, "2026-10-04", *(_advertising(a, "2026-10-04") for a in (SKU, "SKU-B")))
        metrics.save_buyout_settings(ALPHA, 14, 40, STAMP, self.user_id, "fixture")
        self._snapshot(
            "buyout", [{"article": SKU, "buyout_percent": 80}], start="2026-09-20", end="2026-10-03"
        )

        # When
        with (
            patch.object(
                calculations, "build_calculation_rows", wraps=calculations.build_calculation_rows
            ) as build,
            patch.object(yandex_storefront, "fresh", return_value=False),
        ):
            packet = {row["article"]: row for row in await self.get_collection(CALCULATIONS, store=ALPHA)}
            addressed = await self._addressed(CALCULATIONS)

        # Then
        for _, article, purchase, _, seller, _, buyer, buyout in expected[:2]:
            row = packet[article]
            self.assertEqual(row["price"]["current"], seller)
            self.assertEqual(row["price"]["with_spp"], buyer)
            self.assertEqual(row["current_economics"]["purchase_value"], purchase)
            self.assertEqual(row["current_economics"]["buyout_percent"], buyout)
        self.assertEqual(addressed["current_economics"], packet[SKU]["current_economics"])
        self.assertEqual(addressed["price"], packet[SKU]["price"])
        self.assertEqual(addressed["ym_economics"]["values"]["fulfillment_cost"], 25)

        batch, single = (call.args[1] for call in build.call_args_list)
        self.assertEqual({row.article for row in batch}, {SKU, "SKU-B"})
        self.assertEqual([row.article for row in single], [SKU])
        for item in [*batch, *single]:
            with self.subTest(article=item.article):
                row = next(row for row in expected[:2] if row[1] == item.article)
                _, article, purchase, fulfillment, seller, spp, _, buyout = row
                source = yandex_source_values.get_article_values(ALPHA, article)
                price = yandex_storefront.get_article_price(ALPHA, article)
                self.assertIsInstance(
                    getattr(item, "source_1c", None), yandex_source_values.ArticleSourceValues
                )
                self.assertIsInstance(item.price, yandex_storefront.ArticlePrice)
                self.assertEqual(item.source_1c, source)
                self.assertEqual(item.price, price)
                self.assertEqual((source.purchase_price, source.fulfillment_cost), (purchase, fulfillment))
                self.assertEqual((price.seller_price, price.spp_percent), (seller, spp))
                self.assertEqual(item.buyout_percent, buyout)

        batch_1c = yandex_source_values.get_calculation_values(ALPHA)
        batch_prices = yandex_storefront.get_calculation_prices(ALPHA)
        self.assertEqual(
            {row.article: row.source_1c for row in batch_1c}, {row.article: row.source_1c for row in batch}
        )
        self.assertEqual(
            {row.article: row.price for row in batch_prices}, {row.article: row.price for row in batch}
        )
        other_source = yandex_source_values.get_article_values(BETA, SKU)
        other_price = yandex_storefront.get_article_price(BETA, SKU)
        self.assertEqual((other_source.purchase_price, other_source.fulfillment_cost), (310, 49))
        self.assertEqual((other_price.seller_price, other_price.spp_percent), (2000, 15))

    # Тест-кейс: Ноль, NULL и отсутствие записи 1С в расчёте.
    # allureid: c54bc2d6-1d74-4ee2-b277-90bf21ab546a
    async def test_calculation_distinguishes_zero_and_missing_source_values(self) -> None:
        """Тест-кейс: Три товара с разной полнотой данных 1С.
        Ожидается сохранение нулевых значений и диагностика только применимых причин.
        """
        # Given
        self._source_1c("ZERO", purchase_price=0, fulfillment_cost=0)
        self._source_1c("NULL", purchase_price=None, fulfillment_cost=None)
        articles = ("ZERO", "NULL", "NO-1C")
        for article in articles:
            self.add_product(ALPHA, article, 1)
            self._storefront(article)
            yandex_economics.save_settings(ALPHA, article, "FBY", {"commission_percent": 12}, 0, "fixture")
        self._save_orders(ALPHA, "2026-10-04", *(_order(a, "2026-10-04", 200) for a in articles))
        self._save_ads(ALPHA, "2026-10-04", *(_advertising(a, "2026-10-04") for a in articles))
        self._snapshot(
            "buyout",
            [{"article": a, "buyout_percent": 50} for a in articles],
            start="2026-09-20",
            end="2026-10-03",
        )

        # When
        packet = {row["article"]: row for row in await self.get_collection(CALCULATIONS, store=ALPHA)}
        for article in articles:
            addressed = await self._addressed(CALCULATIONS, article)
            # Then
            with self.subTest(article=article):
                current = addressed["current_economics"]
                self.assertEqual(current, packet[article]["current_economics"])
                self.assertEqual(addressed["data_errors"], packet[article]["data_errors"])
                self.assertEqual(current["expected_buyouts"], 1)
                self.assertIsNone(current["roi"])
                value = 0 if article == "ZERO" else None
                self.assertEqual(current["purchase_value"], value)
                self.assertEqual(current["day_purchase_value"], value)
                for field in ("purchase_price", "fulfillment_cost"):
                    self.assertEqual(field in current["missing"], article != "ZERO")
                    for key in ("values", "calculator_values"):
                        self.assertEqual(addressed["ym_economics"][key][field], value)
                self.assertEqual(
                    "Не загружены данные 1С для товара ЯМ" in addressed["data_errors"], article == "NO-1C"
                )
                self.assertEqual(
                    any("Закупочная стоимость равна 0" in issue for issue in current["issues"]["roi"]),
                    article == "ZERO",
                )

    def _seed_buyout_calculation(self) -> None:
        self._source_1c()
        self._storefront()
        self._save_orders(ALPHA, "2026-10-01", _order(SKU, "2026-10-01", 200))
        self._save_ads(ALPHA, "2026-10-01", _advertising(SKU, "2026-10-01"))
        self._save_orders(ALPHA, "2026-10-04", _order(SKU, "2026-10-04", 500, count=5))
        self._save_ads(ALPHA, "2026-10-04", _advertising(SKU, "2026-10-04"))
        metrics.save_buyout_settings(ALPHA, 14, 40, STAMP, self.user_id, "fixture")

    async def _assert_calculation_buyout(
        self, *, raw: float | None, effective: float, basis: float, expected_buyouts: float
    ) -> dict:
        packet = self.assert_contract(await self.request(CALCULATIONS, {"store": ALPHA, "period_days": "7"}))
        detail = self.assert_contract(
            await self.request(CALCULATIONS, {"store": ALPHA, "article": SKU, "period_days": "7"})
        )
        (batch_row,) = packet["calculations"]
        (addressed,) = detail["calculations"]
        self.assertEqual(batch_row["advertising"], addressed["advertising"])
        self.assertEqual(batch_row["current_economics"], addressed["current_economics"])
        self.assertEqual(batch_row["data_errors"], addressed["data_errors"])
        ad = addressed["advertising"]
        self.assertEqual(ad["raw_buyout_percent"], raw)
        self.assertEqual(ad["buyout_percent"], effective)
        self.assertIs(ad["buyout_default_applied"], not raw)
        self.assertEqual(ad["impressions_order_basis"], basis)
        self.assertEqual(ad["buyout_period_from"], "2026-09-20" if raw is not None else None)
        self.assertEqual(ad["buyout_period_to"], "2026-10-03" if raw is not None else None)
        self.assertEqual(addressed["current_economics"]["buyout_percent"], effective)
        self.assertEqual(addressed["current_economics"]["expected_buyouts"], expected_buyouts)
        for field in ("values", "calculator_values"):
            self.assertEqual(addressed["ym_economics"][field]["buyout_percent"], effective)
        self.assertEqual(
            "Не загружен процент выкупа ЯМ за выбранный период" in addressed["data_errors"], raw is None
        )
        return detail

    # Тест-кейс: Отсутствие наблюдения выкупа при заданном значении по умолчанию.
    # allureid: 06a59e8c-3799-4dd9-9321-c94d9268779e
    async def test_calculation_buyout_without_observation(self) -> None:
        """Тест-кейс: Нет снимка, затем подтверждено окно без товара.
        Ожидается тот же расчётный выкуп с разным исходным значением и окном.
        """
        # Given
        self._seed_buyout_calculation()
        # When: читаем расчёт без снимка, затем подтверждаем окно без строки товара.
        # Then: проверяем исходный выкуп и границы после каждого чтения.
        await self._assert_calculation_buyout(raw=None, effective=40, basis=80, expected_buyouts=2)
        self._snapshot("buyout", [], start="2026-09-20", end="2026-10-03")
        await self._assert_calculation_buyout(raw=0, effective=40, basis=80, expected_buyouts=2)

    # Тест-кейс: Снимок выкупа другой длины после изменения настроек кабинета.
    # allureid: 7764f7a8-a9bf-476c-a3e1-46ce71f33c44
    async def test_calculation_buyout_ignores_snapshot_with_wrong_window(self) -> None:
        """Тест-кейс: Переход с 14 на 7 дней без нового снимка.
        Ожидается выкуп по умолчанию для текущей экономики с сохранением прошлых дней.
        """
        # Given
        self._seed_buyout_calculation()
        self._save_calculation_day(ALPHA, "2026-10-01")
        self._snapshot(
            "buyout", [{"article": SKU, "buyout_percent": 80}], start="2026-09-20", end="2026-10-03"
        )
        # When
        before = await self._assert_calculation_buyout(raw=80, effective=80, basis=160, expected_buyouts=4)
        metrics.save_buyout_settings(ALPHA, 7, 40, STAMP, self.user_id, "fixture")
        after = await self._assert_calculation_buyout(raw=None, effective=40, basis=80, expected_buyouts=2)
        # Then
        history = before["calculations"][0]["ym_economics"]["history"]
        saved = next(day for day in history if day["day"] == "2026-10-01")
        self.assertEqual(saved["expected_buyouts"], 1.6)
        self.assertEqual(after["calculations"][0]["ym_economics"]["history"], history)
        for field in ("period_from", "period_to", "period_days"):
            self.assertEqual(after[field], before[field])

    # Тест-кейс: Пакетный расчёт сохраняет экономику без работы калькулятора.
    # allureid: f4e85b48-a5de-49b6-b8ff-9d252e0e022b
    async def test_batch_does_not_build_calculator(self) -> None:
        """Тест-кейс: Активный товар с заказами, рекламой и дневными расчетами.
        Ожидаются прежние числа без расчёта калькуляторного ДРР и legacy DTO.
        """
        # Given
        self._seed_calculations()
        baseline = (await self._legacy_rows(store=ALPHA, **PERIOD))["products"][0]
        # When
        with (
            patch("app.yandex.economics.apply_calculator_drr", side_effect=AssertionError("calculator work")),
            patch(
                "app.dto.yandex_unit_economics.YandexLoadedProduct.model_dump",
                side_effect=AssertionError("legacy serialization"),
            ),
        ):
            (packet,) = await self.get_collection(CALCULATIONS, store=ALPHA, **PERIOD)
        # Then
        self.assertEqual(packet["data_errors"], baseline["data_errors"])
        self.assertEqual(packet["economics_7d"]["margin"], baseline["economics_7d"]["margin"])
        self.assertEqual(
            packet["current_economics"]["day_profit"], baseline["current_economics"]["day_profit"]
        )

    # Тест-кейс: Три GET не запускают синхронизацию и не изменяют данные.
    # allureid: e764d9fc-f3d5-432f-b655-c42de9ec0833
    async def test_all_reads_preserve_business_data_without_sync(self) -> None:
        """Тест-кейс: Повторное пакетное и адресное чтение локальной БД.
        Ожидаются те же ответы и таблицы, без синхронизации или внешнего HTTP.
        """
        # Given
        self._seed_calculations()
        self._inbound(_supply("once", InboundItem(article=SKU, quantity=7)))
        tables = [
            table
            for name, table in OrmBase.metadata.tables.items()
            if name.startswith(("yandex_", "unit_economics_", "sales_"))
            or name
            in {"stock_items", "mp_stock", "mp_warehouse_stock", "ff_stock", "inbound_supply_snapshots"}
        ]

        def saved_rows() -> dict:
            with self.database.engine.connect() as conn:
                return {
                    table.name: conn.execute(select(table).order_by(*table.primary_key)).all()
                    for table in tables
                }

        before = saved_rows()
        blocked = (
            "requests.sessions.Session.request",
            "urllib.request.urlopen",
            "app.yandex.unit_economics_sync.sync_store",
            "app.yandex.economics_sync.sync_all",
            "app.yandex.economics.capture_today",
            "app.yandex.economics.close_days",
            "app.stock.inbound_supplies.sync_all",
            "app.application.inbound_supplies.InboundSupplyService.sync",
        )
        # When
        with ExitStack() as stack:
            for target in blocked:
                stack.enter_context(patch(target, side_effect=AssertionError(target)))
            for path in (CATALOG, STOCK, CALCULATIONS):
                for params in ({"store": ALPHA}, {"store": ALPHA, "article": SKU}):
                    first = await self.get_collection(path, **params)
                    self.assertTrue(first)
                    second = await self.get_collection(path, **params)
                    self.assertEqual(first, second)
        # Then
        self.assertEqual(saved_rows(), before)

    # Тест-кейс: Каждый GET читает актуальные сохранённые значения.
    # allureid: 55abb266-ac6c-4706-bf2c-5d8cb7b571b4
    async def test_each_get_reads_the_latest_source_values(self) -> None:
        """Тест-кейс: Источники обновлены между одинаковыми запросами.
        Ожидаются новые каталог, остаток и оборот без смены сессии или периода.
        """
        # Given
        day = "2026-10-03"
        query = {"date_from": day, "date_to": day}

        def save(name: str, quantity: int, amount: int) -> None:
            self._fbo(quantity)
            with self.database.engine.begin() as conn:
                conn.execute(
                    update(StockItemRecord)
                    .where(
                        StockItemRecord.store_slug == ALPHA,
                        StockItemRecord.marketplace == MARKETPLACE,
                        StockItemRecord.article == SKU,
                    )
                    .values(name=name)
                )
            self._save_orders(ALPHA, day, _order(SKU, day, amount))

        # When / Then
        for name, quantity, amount in (("Первый снимок", 2, 100), ("Второй снимок", 8, 300)):
            with self.subTest(name=name):
                save(name, quantity, amount)
                self.assertEqual((await self._addressed(CATALOG))["name"], name)
                self.assertEqual((await self._addressed(STOCK))["fbo"], quantity)
                self.assertEqual(
                    (await self._addressed(CALCULATIONS, **query))["economics_7d"]["turnover"], amount
                )
