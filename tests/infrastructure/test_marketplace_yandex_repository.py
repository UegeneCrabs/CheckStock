import asyncio
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sqlalchemy import insert, update

from app.core.stores import StoreSlug
from app.dto.inbound_supplies import InboundItem
from app.economics.period import parse_economics_period
from app.economics.yandex.read_api import read_calculations
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.database import database_for_path
from app.infrastructure.marketplace_yandex_repository import MarketplaceYandexRepository
from app.infrastructure.orm import (
    CatalogBarcodeRecord,
    MarketplaceStockRecord,
    OrmBase,
    SalesOrderLineRecord,
    SalesSyncStateRecord,
    StockItemRecord,
    UnitEconomicsYandexProductStatusRecord,
)
from tests.web.api.yandex_unit_economics_data_cases import (
    ALPHA,
    BETA,
    MARKETPLACE,
    STAMP,
    TODAY,
    YandexEconomicsDataCases,
    _advertising,
    _order,
    _supply,
)

ARTICLE = "Ab  12/Я"
STORES = (StoreSlug(ALPHA), StoreSlug(BETA))


class MarketplaceYandexRepositoryTests(unittest.IsolatedAsyncioTestCase):
    _inbound = YandexEconomicsDataCases._inbound
    _save_ads = YandexEconomicsDataCases._save_ads
    _save_orders = YandexEconomicsDataCases._save_orders
    _snapshot = YandexEconomicsDataCases._snapshot
    _source_1c = YandexEconomicsDataCases._source_1c
    _storefront = YandexEconomicsDataCases._storefront

    async def asyncSetUp(self) -> None:
        path = Path(self.enterContext(TemporaryDirectory())) / "marketplace-yandex.sqlite3"
        self.enterContext(patch("app.repositories.core.DB_PATH", path))
        self.database = database_for_path(path)
        self.addCleanup(self.database.dispose)
        OrmBase.metadata.create_all(self.database.engine)
        self.async_database = AsyncDatabase(url="", path=path)
        self.addAsyncCleanup(self.async_database.close)

    def _product(self, store: str, article: str, *, quantity: int = 0, **fields: object) -> int:
        key = {"store_slug": store, "marketplace": MARKETPLACE, "article": article}
        with self.database.engine.begin() as connection:
            product_id = connection.execute(
                insert(StockItemRecord)
                .values(**key, **({"name": article, "barcode": ""} | fields))
                .returning(StockItemRecord.id)
            ).scalar_one()
            connection.execute(insert(MarketplaceStockRecord).values(**key, scheme="fbo", quantity=quantity))
        return product_id

    # Тест-кейс: Каталог Яндекса из сохранённых карточек.
    # allureid: fe4269d4-54fb-4c98-81e6-21c24e9ae279
    async def test_products_read_only_saved_non_archived_cards(self) -> None:
        """Тест-кейс: Один артикул в двух кабинетах, архив, служебный товар и поставка.
        Ожидается сохранённый каталог с отображаемым баркодом и только товарными полями.
        """
        # Given
        product_id = self._product(
            ALPHA,
            ARTICLE,
            name="Товар A",
            image_url="https://test.invalid/a.jpg",
            mp_sku="ym-a",
            mp_product_id="prod-a",
            barcode="0123456789012",
        )
        self._product(BETA, ARTICLE, name="Товар B", barcode="0123456789012")
        self._product(ALPHA, "ARCH")
        self._product(ALPHA, "SERVICE", is_service=1)
        self._snapshot("archive", [{"article": "ARCH"}])
        self._snapshot("reputation", [{"sku": "ym-a", "rating": 4.6, "reviews_count": 12}])
        self._source_1c(ARTICLE)
        self._storefront(ARTICLE)
        self._inbound(_supply("approved", InboundItem(article="ONLY-INBOUND", quantity=2)))
        with self.database.engine.begin() as connection:
            connection.execute(
                insert(CatalogBarcodeRecord),
                [{"stock_item_id": product_id, "barcode": barcode} for barcode in ("99999", "1234567890123")],
            )
            connection.execute(
                insert(UnitEconomicsYandexProductStatusRecord).values(
                    store_slug=ALPHA,
                    article=ARTICLE,
                    status="new",
                    checked_on="2026-10-04",
                    updated_at=STAMP,
                    period_from="2026-09-01",
                    period_to="2026-10-03",
                )
            )

        # When
        repository = MarketplaceYandexRepository(self.async_database)
        rows = {(row.store_slug, row.article): row for row in await repository.products(STORES)}

        # Then
        self.assertEqual(set(rows), {(ALPHA, ARTICLE), (BETA, ARTICLE)})
        alpha, beta = rows[ALPHA, ARTICLE], rows[BETA, ARTICLE]
        self.assertEqual(await repository.products(STORES[:1]), [alpha])
        self.assertEqual(
            (alpha.product_key, alpha.name, alpha.barcode), (ARTICLE, "Товар A", "1234567890123")
        )
        self.assertEqual(
            (alpha.image_url, alpha.mp_sku, alpha.mp_product_id),
            ("https://test.invalid/a.jpg", "ym-a", "prod-a"),
        )
        self.assertEqual((alpha.rating, alpha.reviews_count, alpha.is_new), (4.6, 12, True))
        self.assertEqual((alpha.tag_data.code, alpha.tag_data.goal_day), ("A", 0))
        self.assertEqual((beta.image_url, beta.mp_sku, beta.mp_product_id, beta.barcode), (None,) * 4)
        self.assertTrue({"price_check", "purchase_price", "fulfillment_cost"}.isdisjoint(alpha.model_dump()))
        self.assertNotIn("INTERNAL_SOURCE_SENTINEL", alpha.model_dump_json())
        self._save_orders(ALPHA, "2026-10-03", _order(ARTICLE, "2026-10-03", 100))
        with self.database.engine.begin() as connection:
            connection.execute(
                update(MarketplaceStockRecord)
                .where(
                    MarketplaceStockRecord.store_slug == ALPHA,
                    MarketplaceStockRecord.article == ARTICLE,
                )
                .values(quantity=3)
            )
        self.assertEqual(await repository.products(STORES[:1]), [alpha])
        with self.database.engine.begin() as connection:
            connection.execute(
                update(StockItemRecord)
                .where(StockItemRecord.id == product_id)
                .values(barcode="9999999999999")
            )
        self.assertEqual((await repository.products(STORES[:1]))[0].barcode, "9999999999999")

    # Тест-кейс: Дневные факты, снимок и резерв заказов Яндекса.
    # allureid: 7a7e7be3-3eac-453e-9a3b-86e8c83c3e8f
    async def test_turnover_uses_authoritative_source_per_day(self) -> None:
        """Тест-кейс: Перекрывающиеся факты, пустой загруженный день и пропуск.
        Ожидаются приоритет источников, отдельное округление сумм и покрытие.
        """
        # Given
        self._product(ALPHA, ARTICLE, quantity=1)
        self._product(BETA, ARTICLE)
        self._save_orders(ALPHA, "2026-09-28", _order(ARTICLE, "2026-09-28", 9000))
        self._save_orders(
            ALPHA, "2026-09-29", _order(ARTICLE, "2026-09-29", 100.125) | {"cancel_amount": 40.013}
        )
        self._save_orders(ALPHA, "2026-09-30")
        self._snapshot(
            "orders",
            [
                _order(ARTICLE, day, value)
                for day, value in (("2026-09-29", 900), ("2026-09-30", 900), ("2026-10-01", 200.124))
            ],
            start="2026-09-29",
            end="2026-10-02",
        )
        with self.database.engine.begin() as connection:
            connection.execute(
                insert(SalesOrderLineRecord),
                [
                    {
                        "store_slug": ALPHA,
                        "marketplace": MARKETPLACE,
                        "order_key": day,
                        "line_key": "1",
                        "scheme": "fbo",
                        "article": ARTICLE,
                        "ordered_at": day,
                        "quantity": 1,
                        "order_amount": amount,
                        "synced_at": STAMP,
                    }
                    for day, amount in (
                        ("2026-09-29", 9000),
                        ("2026-09-30", 9000),
                        ("2026-10-01", 2000),
                        ("2026-10-02", 800),
                        ("2026-10-03", 300.122),
                        ("2026-10-04", 9000),
                    )
                ],
            )
            connection.execute(
                insert(SalesSyncStateRecord).values(
                    store_slug=ALPHA,
                    marketplace=MARKETPLACE,
                    last_attempt_at="2026-10-03",
                    last_success_at="2026-10-03",
                    lookback_days=1,
                )
            )

        # When
        repository = MarketplaceYandexRepository(self.async_database)
        received = []
        for start, end in (
            ("2026-09-29", "2026-10-03"),
            ("2026-09-30", "2026-09-30"),
            ("2026-09-27", "2026-09-30"),
        ):
            period = parse_economics_period(date(2026, 10, 3), None, start, end)
            received.append(
                {row.store_slug: row for row in await repository.turnovers(STORES, period, TODAY.date())}
            )

        # Then
        for rows, value, days, expected in zip(
            received, (560.36, 0, 9060.11), (5, 1, 3), (5, 1, 4), strict=True
        ):
            alpha, beta = rows[ALPHA], rows[BETA]
            self.assertEqual(alpha.turnover, value)
            self.assertEqual(
                (
                    alpha.turnover_coverage.days,
                    alpha.turnover_coverage.expected_days,
                    alpha.turnover_coverage.complete,
                ),
                (days, expected, days == expected),
            )
            self.assertIsNone(beta.turnover)
            self.assertEqual(
                (
                    beta.turnover_coverage.days,
                    beta.turnover_coverage.expected_days,
                    beta.turnover_coverage.complete,
                ),
                (0, expected, False),
            )

    # Тест-кейс: Активный каталог Яндекса совпадает с пакетным расчётом.
    # allureid: 10d56552-2b4a-4e6c-8ada-3f528d0bbd49
    async def test_unit_economics_turnover_has_same_keys_and_values_as_calculations(self) -> None:
        """Тест-кейс: Остаток, поставка без карточки, ТО, доставка и расход меньше копейки.
        Ожидается совпадение состава, сумм и признаков покрытия с пакетным расчётом.
        """
        # Given
        self._product(ALPHA, ARTICLE, quantity=3)
        self._product(BETA, ARTICLE)
        for article in ("TURN", "DELIVERY", "TINY-AD", "QUIET", "CANCELLED", "ARCH"):
            self._product(ALPHA, article, quantity=5 if article == "ARCH" else 0)
        self._snapshot("archive", [{"article": "ARCH"}])
        self._inbound(_supply("approved", InboundItem(article="SHIP", quantity=2)))
        first = "2026-10-01"
        self._save_orders(
            ALPHA, first, _order("TURN", first, 500), _order("CANCELLED", first, 200, cancelled=2)
        )
        self._save_orders(BETA, first, _order(ARTICLE, first, 120))
        self._save_ads(
            ALPHA,
            first,
            _advertising("DELIVERY", first, spend=0, delivered=1),
            _advertising("TINY-AD", first, spend=0.001, delivered=0),
        )
        period = parse_economics_period(date(2026, 10, 3), None, first, "2026-10-03")

        # When
        with patch("app.economics.yandex.calculation_rows.product_diagnostics"):
            baseline = await asyncio.to_thread(read_calculations, STORES, None, period, TODAY.date())
        repository = MarketplaceYandexRepository(self.async_database)
        with patch(
            "app.economics.yandex.calculations._load_products",
            side_effect=AssertionError("full calculations"),
        ):
            rows = await repository.turnovers(STORES, period, TODAY.date(), unit_economics=True)
            catalog = await repository.products(STORES)
            general_rows = await repository.turnovers(STORES, period, TODAY.date())

        # Then
        keys = {(ALPHA, article) for article in (ARTICLE, "SHIP", "TURN", "DELIVERY", "TINY-AD")} | {
            (BETA, ARTICLE)
        }
        self.assertEqual({(row.store_slug, row.product_key) for row in rows}, keys)
        self.assertEqual(
            {(row.store_slug, row.product_key): (row.turnover, row.turnover_coverage) for row in rows},
            {
                (row.store_slug, row.article): (row.economics_7d.turnover, row.economics_7d.turnover_coverage)
                for row in baseline
            },
        )
        self.assertEqual(
            {(row.store_slug, row.product_key) for row in general_rows},
            {(row.store_slug, row.article) for row in catalog},
        )
