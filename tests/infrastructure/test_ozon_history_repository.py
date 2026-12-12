import asyncio
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import UTC, date, datetime, timedelta
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from sqlalchemy import event, select
from starlette.requests import Request

from app.application.ozon_history import OzonHistoryService
from app.config import settings
from app.core.constants import OZON_ANALYTICS
from app.dto.ozon_analytics import OzonAnalyticsFunnelDay, OzonAnalyticsFunnelValue
from app.dto.ozon_history import OzonHistoryQuery
from app.infrastructure.async_catalog_repository import AsyncCatalogRepository
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.database import Database
from app.infrastructure.orm import OrmBase, SalesOrderLineRecord, StockItemRecord
from app.infrastructure.ozon_analytics_orm import OzonAnalyticsFunnelDailyRecord
from app.infrastructure.ozon_analytics_repository import OzonAnalyticsRepository
from app.infrastructure.ozon_history_repository import OzonHistoryRepository
from app.infrastructure.ozon_list_cache import OzonListCache
from app.infrastructure.ozon_list_revision import OzonListRevisionReader
from app.infrastructure.ozon_source_revisions import migrate_source_revisions
from app.web.routers.ozon_economics import product_history
from scripts.sync.backfill_ozon_history import backfill

STORE = "rockkiddo"
DAY = date(2026, 12, 5)
TODAY = date(2026, 12, 12)
STAMP = datetime(2026, 12, 12, 9, tzinfo=UTC)
DAILY = table_for(OzonAnalyticsFunnelDailyRecord)


def row(carts, *, sku="1", article="A", total=100, card=8, position=21, conversion=8):
    return OzonAnalyticsFunnelValue(
        sku=sku,
        article=article,
        carts=carts,
        total_views=total,
        card_views=card,
        search_position=position,
        cart_conversion=conversion,
    )


def metrics(point):
    return (
        point["carts"],
        point["total_views"],
        point["card_views"],
        point["search_position"],
        point["cart_conversion"],
    )


class OzonHistoryRepositoryTests(unittest.IsolatedAsyncioTestCase):
    database_url = ""

    @classmethod
    def setUpClass(cls):
        if not cls.database_url:
            cls.empty_db = Path(cls.enterClassContext(tempfile.TemporaryDirectory())) / "empty.sqlite"
            template = Database(cls.empty_db)
            try:
                with template.engine.begin() as conn:
                    conn.exec_driver_sql("BEGIN IMMEDIATE")
                    OrmBase.metadata.create_all(conn)
            finally:
                template.dispose()

    async def asyncSetUp(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "history.sqlite"
        if not self.database_url:
            shutil.copyfile(self.empty_db, path)
        self.db = AsyncDatabase(url=self.database_url, path=path)
        self.addAsyncCleanup(self.db.close)
        if self.database_url:
            async with self.db.transaction(write=True) as conn:
                await conn.run_sync(OrmBase.metadata.create_all)
        self.history = OzonHistoryService(OzonHistoryRepository(self.db))
        self.analytics = OzonAnalyticsRepository(self.db)

    async def product(self, article="A", sku="1", store=STORE):
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                table_for(StockItemRecord)
                .insert()
                .values(
                    marketplace="OZON",
                    store_slug=store,
                    article=article,
                    name=article,
                    mp_product_id="100" + sku,
                    mp_sku=sku,
                    barcode=sku,
                )
            )

    async def posting(self, sku, article="A", *, hour=12, ordered=1, sold=0):
        at = f"{DAY.isoformat()}T{hour:02d}:00:00+03:00"
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                table_for(SalesOrderLineRecord)
                .insert()
                .values(
                    marketplace="OZON",
                    store_slug=STORE,
                    scheme="fbo",
                    article=article,
                    order_key=f"{article}-{sku}",
                    line_key=sku,
                    ordered_at=at,
                    quantity=ordered,
                    sold_at=at if sold else None,
                    sold_quantity=sold,
                    synced_at=STAMP.isoformat(),
                    raw_json=json.dumps({"products": [{"sku": int(sku), "offer_id": article}]}),
                )
            )

    async def publish(
        self, *products, store=STORE, day=DAY, unmapped=(), traversal=True, mapping=False, legacy=False
    ):
        snapshot = OzonAnalyticsFunnelDay(
            store_slug=store,
            source_day=day,
            observed_at=STAMP,
            products=products,
            unmapped=unmapped,
            metrics=OZON_ANALYTICS.funnel_metrics,
            traversal_complete=traversal,
            mapping_complete=mapping,
        )
        payload = snapshot.model_dump_json(exclude={"metrics"} if legacy else None, exclude_none=True)
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                DAILY.insert().values(store_slug=store, source_day=day.isoformat(), payload=payload)
            )

    async def published(self, day=DAY):
        async with self.db.transaction() as conn:
            return await conn.scalar(
                select(DAILY.c.payload).where(
                    DAILY.c.store_slug == STORE,
                    DAILY.c.source_day == day.isoformat(),
                )
            )

    async def days(self, article="A"):
        result = await self.history.history(OzonHistoryQuery(store=STORE, article=article, days=14), TODAY)
        return {day.date: day.model_dump(mode="json") for day in result.days}

    async def cached_get(self):
        async with self.db.engine.connect() as conn:
            await conn.run_sync(lambda sync: migrate_source_revisions(sync.engine))
        config = settings.model_copy(
            update={"ozon_history_cache_seconds": 90, "ozon_advertising_daily_path": None}
        )
        cache = OzonListCache(config, OzonListRevisionReader(self.db, None), lambda: TODAY)
        self.addAsyncCleanup(cache.close)
        cache.enable_source_revisions()
        self.assertTrue(cache.history_enabled)
        resources = SimpleNamespace(database=self.db, ozon_list_cache=cache)
        self.enterContext(patch("app.container.settings", config))
        self.enterContext(patch("app.web.routers.ozon_economics.require_preview"))
        self.enterContext(patch("app.web.routers.ozon_economics.accessible_stores", return_value=(STORE,)))
        query = OzonHistoryQuery(store=STORE, article="A", days=14)
        reader = self.db.engine.sync_engine
        self.enterContext(
            patch.object(httpx.AsyncClient, "send", side_effect=AssertionError("GET вызвал внешний API"))
        )

        def prevent_write(conn, cursor, statement, params, context, many):
            if statement.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE", "REPLACE")):
                self.fail(f"Запись при чтении истории: {statement}")

        async def get():
            request = Request({"type": "http", "method": "GET", "headers": [], "state": {"user": {}}})
            event.listen(reader, "before_cursor_execute", prevent_write)
            try:
                response = await product_history(request, query, resources)
                self.assertEqual(response.status_code, 200)
                async with asyncio.timeout(5):
                    while cache.history_cache.flights:
                        await asyncio.sleep(0.005)
            finally:
                event.remove(reader, "before_cursor_execute", prevent_write)
            return next(
                point for point in json.loads(response.body)["days"] if point["date"] == DAY.isoformat()
            )

        return get

    # Тест-кейс: показатели артикула со скриншота за 05.12.2026.
    # allureid: abdbe46c-ad92-4257-9026-21ddb3f27b9b
    async def test_complete_article_history(self):
        """Тест-кейс: показатели артикула со скриншота за 05.12.2026.
        Ожидается история за 21 день с семью исходными числами без признака неполноты воронки.
        """
        # Given
        article = "824852970"
        await self.product(article)
        await self.posting("1", article, ordered=101, sold=68)
        await self.publish(
            row(308, article=article, total=24054, card=1883, position=38.283909, conversion=21.44)
        )
        # When
        days = await self.days(article)
        # Then
        self.assertEqual(len(days), 21)
        point = days[DAY]
        self.assertEqual((point["orders_count"], point["sales_units"]), (101, 68))
        self.assertEqual(metrics(point), (308, 24054, 1883, 38.283909, 21.44))
        self.assertNotIn("funnel", point["partial_fields"])

    # Тест-кейс: другие товары, магазины и соседний день UTC.
    # allureid: 09698bb0-d278-48c1-ae6a-a589473d24b2
    async def test_article_store_and_day_isolation(self):
        """Тест-кейс: другие товары, магазины и соседний день UTC.
        Ожидается 12 корзин без признака неполноты у A первого кабинета.
        """
        # Given
        await self.product()
        await self.product("B", "2")
        await self.product(store="tris")
        await self.posting("4", hour=2)
        await self.publish(row(12), row(14, sku="2", article="B"), unmapped=(row(3, sku="3", article=""),))
        await self.publish(row(90), store="tris")
        # When
        point = (await self.days())[DAY]
        # Then
        self.assertEqual(point["carts"], 12)
        self.assertNotIn("funnel", point["partial_fields"])

    # Тест-кейс: SKU из отправления за тот же день отсутствует в отчёте.
    # allureid: e2231266-9357-45b6-8e6e-6ef1ef58489b
    async def test_missing_expected_sku(self):
        """Тест-кейс: SKU из отправления за тот же день отсутствует в отчёте.
        Ожидается частичная сумма в 4 корзины при неизвестном количестве показов карточки.
        """
        # Given
        await self.product()
        await self.posting("2")
        await self.publish(row(4, card=0), mapping=True)
        # When
        point = (await self.days())[DAY]
        # Then
        self.assertEqual(point["carts"], 4)
        self.assertIn("funnel", point["partial_fields"])
        self.assertIsNone(point["card_views"])

    # Тест-кейс: незавершённый обход при заполненных метриках.
    # allureid: 4ef8fd40-c0a7-4040-84d1-3d3de856ea6c
    async def test_incomplete_traversal(self):
        """Тест-кейс: незавершённый обход при заполненных метриках.
        Ожидается сохранение известных 7 корзин с признаком неполноты.
        """
        # Given
        await self.product()
        await self.publish(row(7), traversal=False, mapping=True)
        # When
        point = (await self.days())[DAY]
        # Then
        self.assertEqual(point["carts"], 7)
        self.assertIn("funnel", point["partial_fields"])

    # Тест-кейс: один SKU в строках разных артикулов.
    # allureid: fcbef792-7823-476e-b61b-d0216efa7fc2
    async def test_sku_conflict_between_articles(self):
        """Тест-кейс: один SKU в строках разных артикулов.
        Ожидается исключение противоречивых данных из итогов и детализации обоих товаров.
        """
        # Given
        await self.product()
        await self.product("B", "2")
        await self.publish(row(3), row(9, article="B"))
        # When
        first = (await self.days("A"))[DAY]
        second = (await self.days("B"))[DAY]
        # Then
        for point in (first, second):
            self.assertIsNone(point["carts"])
            self.assertEqual(point["funnel_skus"], [])

    # Тест-кейс: повтор одной строки с тремя корзинами.
    # allureid: 4c9b0efd-f12c-4a0b-9543-1aa00aef9c86
    async def test_duplicate_sku_counted_once(self):
        """Тест-кейс: повтор одной строки с тремя корзинами.
        Ожидается однократный учёт и признак неполноты.
        """
        # Given
        await self.product()
        await self.publish(row(3), row(3), mapping=True)
        # When
        point = (await self.days())[DAY]
        # Then
        self.assertEqual(point["carts"], 3)
        self.assertIn("funnel", point["partial_fields"])

    # Тест-кейс: нулевые счётчики и конверсия при отсутствующей позиции.
    # allureid: 9ae8779b-502d-49ac-bc86-d58092a4a39d
    async def test_confirmed_zero_counters(self):
        """Тест-кейс: нулевые счётчики и конверсия при отсутствующей позиции.
        Ожидается возврат четырёх нулей и пустой позиции без общей пометки.
        """
        # Given
        await self.product()
        await self.publish(row(0, total=0, card=0, position=None, conversion=0))
        # When
        point = (await self.days())[DAY]
        # Then
        self.assertEqual(metrics(point), (0, 0, 0, None, 0))
        self.assertNotIn("funnel", point["partial_fields"])
        self.assertEqual(point["funnel_skus"], [])

    # Тест-кейс: в выбранный день опубликованы только чужие строки.
    # allureid: 23a7672d-8000-4b70-9fa2-d5a510f4c7b3
    async def test_no_article_row_for_day(self):
        """Тест-кейс: в выбранный день опубликованы только чужие строки.
        Ожидается отсутствие всех пяти значений без переноса с предыдущей даты.
        """
        # Given
        await self.product()
        await self.product("B", "2")
        previous = DAY - timedelta(days=1)
        await self.publish(row(8), day=previous)
        await self.publish(row(14, article="B", sku="2"), mapping=True)
        # When
        days = await self.days()
        # Then
        self.assertEqual(days[previous]["carts"], 8)
        self.assertEqual(metrics(days[DAY]), (None,) * 5)

    # Тест-кейс: старый снимок без расширенных полей.
    # allureid: a69c9db9-6ee1-4392-b67a-88a034795eb2
    async def test_legacy_carts_only(self):
        """Тест-кейс: старый снимок без расширенных полей.
        Ожидается возврат двух корзин и четырёх пропусков.
        """
        # Given
        await self.product()
        await self.publish(row(2, total=None, card=None, position=None, conversion=None), legacy=True)
        # When
        point = (await self.days())[DAY]
        # Then
        self.assertEqual(metrics(point), (2, None, None, None, None))

    # Тест-кейс: расширенные значения без списка метрик.
    # allureid: 2b1fce0d-9237-4c93-98e7-8c037d611058
    async def test_extended_values_without_metrics_metadata(self):
        """Тест-кейс: расширенные значения без списка метрик.
        Ожидается возврат пяти полей с явными нулями без признака неполноты.
        """
        # Given
        await self.product()
        await self.publish(row(0, conversion=0), legacy=True)
        # When
        point = (await self.days())[DAY]
        # Then
        self.assertEqual(metrics(point), (0, 100, 8, 21, 0))
        self.assertNotIn("funnel", point["partial_fields"])

    # Тест-кейс: два SKU с одинаковыми позицией и конверсией.
    # allureid: a8eb8ad8-67be-4d59-9834-68ea83b52ac6
    async def test_equal_sku_metrics(self):
        """Тест-кейс: два SKU с одинаковыми позицией и конверсией.
        Ожидается сумма по каждому счётчику с общей позицией и конверсией без детализации.
        """
        # Given
        await self.product()
        await self.posting("2")
        await self.publish(
            row(3, total=10, card=5, position=12), row(4, sku="2", total=20, card=6, position=12)
        )
        # When
        point = (await self.days())[DAY]
        # Then
        self.assertEqual(metrics(point), (7, 30, 11, 12, 8))
        self.assertNotIn("funnel", point["partial_fields"])
        self.assertEqual(point["funnel_skus"], [])

    # Тест-кейс: разные позиции и конверсии SKU.
    # allureid: 2ccd5852-f315-4a0a-9ffe-91d9fda916b6
    async def test_differing_sku_metrics(self):
        """Тест-кейс: разные позиции и конверсии SKU.
        Ожидается детализация значений по SKU с общими суммами счётчиков.
        """
        # Given
        await self.product()
        await self.posting("2")
        await self.publish(
            row(3, total=10, card=5, position=12),
            row(4, sku="2", total=20, card=6, position=19, conversion=10),
        )
        # When
        point = (await self.days())[DAY]
        # Then
        self.assertEqual(metrics(point), (7, 30, 11, None, None))
        self.assertIn("funnel_skus", point)
        self.assertCountEqual(
            point["funnel_skus"],
            [
                {"sku": "1", "search_position": 12, "cart_conversion": 8},
                {"sku": "2", "search_position": 19, "cart_conversion": 10},
            ],
        )
        self.assertNotIn("funnel", point["partial_fields"])

    # Тест-кейс: привязка SKU к артикулу и повторное чтение с кэшем.
    # allureid: 1cea0af9-87da-4da0-b99d-c32d637ef20d
    async def test_remap_refreshes_read_only_history(self):
        """Тест-кейс: привязка SKU к артикулу и повторное чтение с кэшем.
        Ожидается 7 корзин после обновления кэша без удвоения, записи или запроса Ozon при GET.
        """
        # Given
        await self.product()
        await self.publish(row(4), unmapped=(row(3, sku="2", article=""),))
        get = await self.cached_get()
        initial = await get()
        await self.posting("2")
        # When
        moved = await self.analytics.remap_posting_skus(STORE, DAY, DAY)
        repeated = await self.analytics.remap_posting_skus(STORE, DAY, DAY)
        await get()
        refreshed = await get()
        snapshot = OzonAnalyticsFunnelDay.model_validate_json(await self.published())
        # Then
        self.assertEqual(initial["carts"], 4)
        self.assertEqual((moved, repeated), (1, 0))
        self.assertCountEqual(
            [(item.sku, item.article) for item in snapshot.products], [("1", "A"), ("2", "A")]
        )
        self.assertEqual(snapshot.unmapped, ())
        self.assertEqual(refreshed["carts"], 7)

    # Тест-кейс: конфликт отправлений и отсутствие подписки при дозагрузке.
    # allureid: 43a9e1da-36bb-404b-b051-1c676d5603d5
    async def test_ambiguous_sku_and_subscription_required(self):
        """Тест-кейс: конфликт отправлений и отсутствие подписки при дозагрузке.
        Ожидается сохранение прежней публикации и пяти пропусков за недоступный день.
        """
        # Given
        await self.product()
        await self.product("B", "3")
        await self.publish(row(4), unmapped=(row(3, sku="2", article=""),))
        await self.posting("2", "A")
        await self.posting("2", "B")
        before = await self.published()
        missing = DAY + timedelta(days=1)
        http = SimpleNamespace(
            limits=object(),
            request=AsyncMock(
                return_value=httpx.Response(
                    200, json={"subscription": {"type": "BASIC", "is_premium": False}}
                )
            ),
        )
        resources = SimpleNamespace(database=self.db, http=http, catalog=AsyncCatalogRepository(self.db))
        output = StringIO()
        # When
        with (
            patch("scripts.sync.backfill_ozon_history.tokens.get_credentials", return_value=("123", "test")),
            redirect_stdout(output),
        ):
            complete = await backfill(STORE, (missing, DAY), resources)
        days = await self.days()
        # Then
        self.assertFalse(complete)
        self.assertIn("subscription_required", output.getvalue())
        self.assertEqual(await self.published(), before)
        self.assertIsNone(await self.published(missing))
        self.assertEqual(days[DAY]["carts"], 4)
        self.assertEqual(metrics(days[missing]), (None,) * 5)
