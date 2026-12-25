import asyncio
import unittest
from datetime import timedelta
from threading import Event
from unittest.mock import patch

from sqlalchemy import event, insert
from sqlalchemy.ext.asyncio import AsyncConnection

from app.economics.yandex import read_api
from app.infrastructure.orm import StockItemRecord
from tests.web.api.test_marketplace_products_turnover import (
    MARKETPLACES,
    ROOT,
    YESTERDAY,
    MarketplaceReadFixture,
)


class MarketplaceReadPerformanceTests(MarketplaceReadFixture, unittest.IsolatedAsyncioTestCase):
    # Тест-кейс: число предметных SQL не растёт вместе с числом товаров.
    # allureid: c288d603-d644-43fb-bd86-3b27a76c4408
    async def test_batch_reads(self):
        """Тест-кейс: Пакетное чтение с двумя кабинетами.
        Ожидается неизменное число SQL при росте количества товаров.
        """
        # Given
        sql = []

        def observe(conn, cursor, statement, params, context, executemany):
            if statement.lstrip().startswith(("SELECT", "WITH")) and "sessions." not in statement:
                sql.append(statement)

        for engine in (self.async_db.engine.sync_engine, self.sync_db.engine):
            event.listen(engine, "before_cursor_execute", observe)
            self.addCleanup(event.remove, engine, "before_cursor_execute", observe)

        for store in ("trusthome", "rimili", "tris"):
            await self.daily_facts(store, "12345678", YESTERDAY)
            await self.daily_facts(store, "12345678", YESTERDAY - timedelta(days=366))

        async def sample(first, stop):
            async with self.async_db.transaction(write=True) as conn:
                await conn.execute(
                    insert(StockItemRecord),
                    [
                        {
                            "marketplace": market,
                            "store_slug": store,
                            "article": str(12345678 + index),
                            "barcode": "",
                            "name": f"Товар {index}",
                        }
                        for market in MARKETPLACES.values()
                        for store in ("trusthome", "rimili", "tris")
                        for index in range(first, stop)
                    ],
                )
            counts = {}
            for market, expected_turnover in zip(MARKETPLACES, (90, 180, 270), strict=True):
                for resource, parameters in (
                    ("products", {}),
                    ("turnover", {"period_days": 7}),
                    ("turnover", {"date_from": YESTERDAY - timedelta(days=365), "date_to": YESTERDAY}),
                ):
                    sql.clear()
                    rows = await self.collection(market, resource, **parameters)
                    self.assertEqual(len(rows), stop * 2)
                    self.assertEqual({row["store_slug"] for row in rows}, {"trusthome", "rimili"})
                    counts[market, resource, len(parameters)] = len(sql)
                    if resource == "turnover":
                        self.assertEqual(
                            [row["turnover"] for row in rows if row["product_key"] == "12345678"],
                            [expected_turnover, expected_turnover],
                        )
            for parameters in (
                {"period_days": 7},
                {"date_from": YESTERDAY - timedelta(days=365), "date_to": YESTERDAY},
            ):
                sql.clear()
                rows = await self.collection(
                    "yandex-market", "turnover", scope="unit_economics", **parameters
                )
                self.assertEqual([row["product_key"] for row in rows], ["12345678", "12345678"])
                counts["yandex-market", "unit_economics", len(parameters)] = len(sql)
            return counts

        # When
        small = await sample(0, 4)
        large = await sample(4, 40)
        # Then
        self.assertEqual(small, large)
        self.assertTrue(all(count > 0 for count in large.values()))

    # Тест-кейс: параллельный каталог Ozon проходит при задержке нативного чтения ТО.
    # allureid: e84270a2-a97e-42fe-9aea-2b22b6a29a8a
    async def test_native_ozon_reads(self):
        """Тест-кейс: Перекрывающиеся асинхронные запросы Ozon.
        Ожидаются два успешных ответа и отдельные асинхронные соединения.
        """
        # Given
        for store in ("trusthome", "rimili"):
            await self.product("ozon", store, "A")
            await self.confirm(store, YESTERDAY)
            await self.order(store, YESTERDAY, "A", 125, 25)
        entered, release = asyncio.Event(), asyncio.Event()
        execute = AsyncConnection.execute
        order_connections, catalog_connections = set(), set()

        async def observe(conn, statement, *args, **kwargs):
            sql = str(statement)
            if "sales_order_lines" in sql:
                order_connections.add(conn)
                entered.set()
                await release.wait()
            elif "stock_items" in sql and "stock_items.name" in sql:
                catalog_connections.add(conn)
            return await execute(conn, statement, *args, **kwargs)

        def reject_sync_subject(conn, cursor, statement, *args):
            if "sales_order_lines" in statement or "stock_items" in statement:
                self.fail("Ozon subject SQL ran on a synchronous engine")

        event.listen(self.sync_db.engine, "before_cursor_execute", reject_sync_subject)
        self.addCleanup(event.remove, self.sync_db.engine, "before_cursor_execute", reject_sync_subject)

        # When
        with patch.object(AsyncConnection, "execute", observe):
            pending = asyncio.create_task(self.request(f"{ROOT}/ozon/turnover"))
            waiting = asyncio.create_task(entered.wait())
            try:
                done, _ = await asyncio.wait(
                    (waiting, pending), timeout=10, return_when=asyncio.FIRST_COMPLETED
                )
                if pending in done:
                    self.assert_response(pending.result())
                self.assertIn(waiting, done, "No awaited SQL for the Ozon turnover")
                catalog = await asyncio.wait_for(self.collection("ozon", "products"), timeout=10)
                self.assertEqual(len(catalog), 2)
                self.assertFalse(pending.done())
            finally:
                release.set()
                waiting.cancel()
                reply = await pending

        # Then
        rows = self.assert_response(reply)["turnovers"]
        self.assertEqual([row["turnover"] for row in rows], [100, 100])
        self.assertTrue(catalog_connections)
        self.assertTrue(order_connections.isdisjoint(catalog_connections))
        self.assertEqual(len(await self.collection("ozon", "products")), 2)

    # Тест-кейс: длительный расчёт Яндекса оставляет доступными лёгкие запросы.
    # allureid: 01d29386-7358-4e6b-a8e9-361b1ae1fb79
    async def test_turnover_while_calculations_wait(self):
        """Тест-кейс: Лёгкие маршруты во время задержки синхронного расчёта.
        Ожидается получение каталога и ТО до завершения расчёта.
        """
        # Given
        for market in ("yandex-market", "wb"):
            await self.product(market)
        await self.daily_facts("trusthome", "12345678", YESTERDAY)
        entered, release = asyncio.Event(), Event()
        loop = asyncio.get_running_loop()

        def calculation(*args):
            loop.call_soon_threadsafe(entered.set)
            if not release.wait(15):
                raise TimeoutError("Calculation was not released")
            return []

        # When
        with patch.object(read_api, "read_calculations", side_effect=calculation):
            pending = asyncio.create_task(
                self.request("/api/v2/sales/unit-economics-1c/yandex-market/calculations")
            )
            try:
                await asyncio.wait_for(entered.wait(), 10)
                data = await asyncio.wait_for(
                    asyncio.gather(
                        self.collection("yandex-market", "products"),
                        self.collection("wb", "turnover"),
                    ),
                    10,
                )
                self.assertFalse(pending.done())
            finally:
                release.set()
                response = await pending

        # Then
        self.assertEqual([len(rows) for rows in data], [1, 1])
        self.assertEqual(self.assert_response(response)["calculations"], [])

        execute = AsyncConnection.execute
        for market, table, other_market, amount in (
            ("yandex-market", "unit_economics_yandex_daily_metrics", "wb", 90),
            ("wb", "wb_funnel_daily_orders", "yandex-market", 270),
        ):
            with self.subTest(market=market):
                reading, finish = asyncio.Event(), asyncio.Event()

                async def hold_read(
                    connection, statement, *args, table=table, reading=reading, finish=finish, **kwargs
                ):
                    if table in str(statement) and not reading.is_set():
                        reading.set()
                        await finish.wait()
                    return await execute(connection, statement, *args, **kwargs)

                with patch.object(AsyncConnection, "execute", hold_read):
                    pending = asyncio.create_task(self.request(f"{ROOT}/{market}/turnover"))
                    try:
                        await asyncio.wait_for(reading.wait(), 10)
                        products = await asyncio.wait_for(self.collection(other_market, "products"), 10)
                        self.assertEqual([row["product_key"] for row in products], ["12345678"])
                        self.assertFalse(pending.done())
                    finally:
                        finish.set()
                        response = await pending
                self.assertEqual(
                    [row["turnover"] for row in self.assert_response(response)["turnovers"]], [amount]
                )
                self.assertEqual(len(await self.collection(market, "products")), 1)
