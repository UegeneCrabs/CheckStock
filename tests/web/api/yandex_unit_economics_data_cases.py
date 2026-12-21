from __future__ import annotations

import json
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from unittest.mock import patch

from sqlalchemy import event, insert, select, update

from app.core.domain import MOSCOW_TIMEZONE
from app.dto.inbound_supplies import InboundItem, InboundStage, InboundSupply
from app.infrastructure.database import Database
from app.infrastructure.orm import (
    CatalogBarcodeRecord,
    FulfillmentStockRecord,
    InboundSupplySnapshotRecord,
    MarketplaceStockRecord,
    MarketplaceWarehouseStockRecord,
    OrmBase,
    StockItemRecord,
    UnitEconomicsYandexSnapshotRecord,
    UnitEconomicsYandexSourceValueRecord,
    YandexStorefrontPriceRecord,
)
from app.repositories import unit_economics_yandex as metrics
from app.repositories import yandex_economics, yandex_product_statuses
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

    def _storefront(self, article: str = SKU, store: str = ALPHA) -> None:
        stale = "2026-09-20T08:00:00+00:00"
        with self.database.engine.begin() as conn:
            conn.execute(
                insert(YandexStorefrontPriceRecord).values(
                    store_slug=store,
                    article=article,
                    seller_price=1000,
                    buyer_price=850,
                    pay_price=800,
                    spp_percent=10,
                    pay_discount_percent=5,
                    status="ok",
                    checked_at=stale,
                    seller_checked_at=stale,
                    price_checked_at=stale,
                    pay_checked_at=stale,
                    spp_checked_at=stale,
                    pay_discount_checked_at=stale,
                    target_json='{"internal":"INTERNAL_SOURCE_SENTINEL"}',
                )
            )

    def _source_1c(self, article: str = SKU, store: str = ALPHA) -> None:
        with self.database.engine.begin() as conn:
            conn.execute(
                insert(UnitEconomicsYandexSourceValueRecord).values(
                    store_slug=store,
                    article=article,
                    purchase_price=120,
                    fulfillment_cost=25,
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
    def _record_sql(self) -> Iterator[list[str]]:
        statements: list[str] = []

        def observe(_conn, _cursor, statement, _parameters, _context, _executemany) -> None:
            statements.append(" ".join(statement.lower().split()))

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
            for day in ("2026-10-01", "2026-10-02"):
                yandex_economics.save_day(store, SKU, "COMMON", day, {"day": day, "inputs": inputs})
                yandex_economics.save_day(store, SKU, "FBS", day, {"day": day, "inputs": {"seller_price": 1}})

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
                            "complete",
                            "messages",
                            "turnover_coverage",
                            "margin_coverage",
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
