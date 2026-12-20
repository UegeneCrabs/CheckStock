import asyncio
import gzip
import json
from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch

from app.core.constants import OZON_REPORTS, AdvertisingSource, OrderScheme, OzonStockView
from app.dto.orders import OrderPeriod, OrderSaveBatch
from app.dto.ozon_advertising import AdvertisingSnapshot, AdvertisingSourceStatus
from app.dto.ozon_economics import OzonProductsQuery
from app.infrastructure.async_database import table_for
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.async_turnover_repository import AsyncTurnoverRepository
from app.infrastructure.orm import StockItemRecord
from app.infrastructure.ozon_advertising_orm import OzonAdvertisingSourceRecord
from app.infrastructure.ozon_cabinet_orm import OzonReportSnapshotRecord
from app.infrastructure.ozon_economics_repository import OzonEconomicsRepository
from app.ozon.drr import calculator_advertising_period
from app.web.json_gzip import OZON_API
from tests.web.ozon_stock_fixture import StockTableCase
from tests.web.ozon_stock_sources import Balances, _order, _order_days, save_today, seed
from tests.web.test_ozon_stock_encoding import publication_hashes

VERSION = "X-Ozon-Report-Version"


class TodayOrdersTests(StockTableCase):
    async def save(self, store, *lines, days=(), start=None):
        await AsyncOrdersRepository(self.db).save(
            OrderSaveBatch(
                store_slug=store,
                period=OrderPeriod(
                    start=start or self.day - timedelta(days=1), end=self.day + timedelta(days=2)
                ),
                attempted_at=self.now,
                incremental=True,
                report_status=False,
                lines=lines,
                days=days,
            )
        )

    def currents(self, response):
        self.assertEqual(response.status_code, 200, response.text[:300])
        products = response.json()["products"]
        self.assertTrue(products)
        result = {}
        for product in products:
            self.assertEqual(product["article"], "X")
            current = product["current_economics"]
            self.assertIn("net_orders_count", current)
            if current["net_orders_count"] is not None:
                self.assertIs(type(current["net_orders_count"]), int)
            result[product["store_slug"]] = current
        self.assertEqual(len(result), len(products))
        return result

    async def wait_for_publication(self, previous, stock="in_stock"):
        async with asyncio.timeout(15):
            while True:
                response = await self.get("/table-version", stock=stock, view="full")
                version = response.json()["version"]
                if version != previous:
                    return version
                await asyncio.sleep(0.08)

    def custom(self):
        return {
            "stock": "in_stock",
            "date_from": (self.day - timedelta(days=14)).isoformat(),
            "date_to": (self.day - timedelta(days=8)).isoformat(),
        }

    # Тест-кейс: FBO, FBS, отмена прошлого дня и разные магазины.
    # allureid: 87e9e366-d0f5-49b1-98d3-e519180d3106
    async def test_store_day_and_period(self):
        """Тест-кейс: 13 штук в A, 3 отмены. Ожидается 10 в A и 2 в B при любом периоде."""
        # Given
        self.stores = ("trusthome", "tris")
        for store in self.stores:
            await seed(self.db, self.day, self.now, store)
        fbs = _order("trusthome", "X", self.day, 5).model_copy(
            update={"scheme": OrderScheme.FBS, "order_key": "fbs", "line_key": "fbs-1"}
        )
        yesterday = _order("trusthome", "X", self.day - timedelta(days=1), 45, cancelled=3).model_copy(
            update={"cancelled_at": fbs.ordered_at}
        )
        await self.save("trusthome", _order("trusthome", "X", self.day, 8, cancelled=3), fbs, yesterday)
        await self.save("tris", _order("tris", "X", self.day, 2))
        # When
        reports = [
            await self.get(),
            await self.get(period_days=14),
            await self.client.get(OZON_API, params=self.custom()),
        ]
        selected = await self.get(store="trusthome")
        # Then
        for response in reports:
            current = self.currents(response)
            self.assertEqual(current["tris"]["net_orders_count"], 2)
            a = current["trusthome"]
            self.assertEqual((a["net_orders_count"], a["orders"], a["turnover"]), (10, 13, 1000))
        self.assertEqual(self.currents(selected), {"trusthome": self.currents(reports[0])["trusthome"]})

    # Тест-кейс: согласованность представлений товара.
    # allureid: c9868561-ebc3-4d10-9386-e10650f511e8
    async def test_projections(self):
        """Тест-кейс: частичная отмена. Ожидается 5 из 8 во всех представлениях."""
        # Given
        await seed(self.db, self.day, self.now)
        await save_today(self.db, self.day, self.now, cancelled=3)
        # When
        reports = [await self.get(path) for path in ("", "/metrics", "/products")]
        # Then
        for report in reports:
            current = self.currents(report)["trusthome"]
            self.assertEqual((current["net_orders_count"], current["orders"]), (5, 8))

    # Тест-кейс: полный возврат количества в ноль.
    # allureid: 515017e7-f388-4a6a-b5b4-07301ccb4377
    async def test_fully_cancelled(self):
        """Тест-кейс: отменён весь заказ. Ожидается ноль при сохранении базы маржи."""
        # Given
        await seed(self.db, self.day, self.now)
        await save_today(self.db, self.day, self.now, cancelled=8)
        # When
        response = await self.get()
        # Then
        current = self.currents(response)["trusthome"]
        self.assertEqual((current["net_orders_count"], current["orders"], current["turnover"]), (0, 8, 0))

    # Тест-кейс: подтверждённое и неподтверждённое отсутствие строк.
    # allureid: 01ec5199-9897-45dd-95de-1d3b3caa46a9
    async def test_no_lines(self):
        """Тест-кейс: нет строк за сегодня. Ожидается 0 только при подтверждении обеих схем."""
        # Given
        self.stores = ("trusthome", "tris")
        for store in self.stores:
            await seed(self.db, self.day, self.now, store)
        days = tuple(
            state.model_copy(update={"finalized": True})
            for state in _order_days("tris", self.day, self.now, False)
            if state.day == self.day
        )
        await self.save("tris", days=days)
        # When
        response = await self.get()
        # Then
        current = self.currents(response)
        self.assertIsNone(current["trusthome"]["net_orders_count"])
        self.assertEqual(current["tris"]["net_orders_count"], 0)

    # Тест-кейс: те же даты отчёта после полуночи.
    # allureid: 3285af42-60ba-45c2-81b4-1975e9ddce4d
    async def test_new_moscow_day(self):
        """Тест-кейс: граница суток при неизменном периоде. Ожидается переход с 8 на 2."""
        # Given
        await seed(self.db, self.day, self.now)
        tomorrow = self.day + timedelta(days=1)
        await self.save(
            "trusthome",
            _order("trusthome", "X", self.day, 8, clock="23:59"),
            _order("trusthome", "X", tomorrow, 2),
        )
        params = self.custom()
        first = await self.client.get(OZON_API, params=params)
        # When
        self.day = tomorrow
        second = await self.client.get(OZON_API, params=params)
        # Then
        for report, count, day in ((first, 8, tomorrow - timedelta(days=1)), (second, 2, tomorrow)):
            current = self.currents(report)["trusthome"]
            self.assertEqual((current["net_orders_count"], current["period_to"]), (count, day.isoformat()))
        self.assertNotEqual(first.headers[VERSION], second.headers[VERSION])
        self.assertEqual(len({row.scope for row in await self.publications()}), 2)

    # Тест-кейс: публикация отмены без изменения исходного количества.
    # allureid: 1dd1b880-6d9d-4e37-b61a-6a4354e84331
    async def test_cancellation_publication(self):
        """Тест-кейс: отменили 3 штуки. Ожидается обновление с 8 до 5 в gzip и identity."""
        # Given
        await seed(self.db, self.day, self.now)
        await save_today(self.db, self.day, self.now)
        timing = replace(OZON_REPORTS, report_probe_seconds=0.15)
        self.enterContext(patch("app.infrastructure.ozon_list_cache.OZON_REPORTS", timing))
        first = await self.get()
        self.assertEqual(self.currents(first)["trusthome"]["net_orders_count"], 8)
        (old,) = await self.publications()
        self.assertEqual((await self.get()).headers[VERSION], old.version)
        # When
        await save_today(self.db, self.day, self.now, cancelled=3)
        await self.wait_for_publication(old.version)
        (new,) = await self.publications()
        plain = await self.get(headers={VERSION: new.version})
        compressed = await self.get(headers={VERSION: new.version, "Accept-Encoding": "gzip"})
        # Then
        self.assertNotEqual(new.version, old.version)
        self.assertEqual(old.scope, new.scope)
        self.assertNotEqual(old.source, new.source)
        self.assertEqual((new.scope, new.source), await publication_hashes(self))
        self.assertEqual(compressed.headers["Content-Encoding"], "gzip")
        self.assertNotIn("Content-Encoding", plain.headers)
        for response in (plain, compressed):
            self.assertEqual(response.headers[VERSION], new.version)
            self.assertEqual(response.content, gzip.decompress(new.payload))
            current = self.currents(response)["trusthome"]
            self.assertEqual((current["net_orders_count"], current["orders"]), (5, 8))

    # Тест-кейс: миграция ключей публикации.
    # allureid: 699592cf-6a4d-4ff7-9116-b2c19023d232
    async def test_cached_reports_before_column(self):
        """Тест-кейс: в БД прежний формат той же ревизии. Ожидается новая публикация с 8 шт."""
        # Given
        await seed(self.db, self.day, self.now)
        await save_today(self.db, self.day, self.now)
        for generation in ("v1", "v2"):
            with self.subTest(generation=generation):
                await self.assert_previous_snapshot(generation)

    async def assert_previous_snapshot(self, generation):
        table = table_for(OzonReportSnapshotRecord)
        previous = {}
        for path, view in (("", "full"), ("/metrics", "metrics")):
            response = await self.get(path)
            self.assertEqual(response.status_code, 200)
            version = response.headers[VERSION]
            data = response.json()
            current = data["products"][0]["current_economics"]
            if generation == "v1":
                current.pop("net_orders_count", None)
            else:
                current["net_orders_count"] = None
            old_body = json.dumps(data).encode()
            old = await publication_hashes(self, namespace=f"ozon.products.{view}.{generation}")
            async with self.db.transaction(write=True) as conn:
                await conn.execute(
                    table.update()
                    .where(table.c.version == version)
                    .values(scope=old.scope, payload=gzip.compress(old_body), identity_size=len(old_body))
                )
            previous[path] = (old, version)
        # When
        await self.configure()
        replies = {
            path: await self.get(path, headers={VERSION: version}) for path, (_, version) in previous.items()
        }
        # Then
        publications = {item.version: item for item in await self.publications()}
        for path, response in replies.items():
            old, version = previous[path]
            self.assertNotEqual(response.headers[VERSION], version)
            current = publications[response.headers[VERSION]]
            self.assertNotEqual(current.scope, old.scope)
            self.assertEqual(current.source, old.source)
            self.assertEqual(self.currents(response)["trusthome"]["net_orders_count"], 8)

    # Тест-кейс: заказы видимого товара на паузе.
    # allureid: b119a646-30ef-4ff1-81cf-4c2f06e66ec2
    async def test_paused_orders(self):
        """Тест-кейс: остаток исчерпан. Ожидается 5 шт. во всех выдачах, затем 0 при полной отмене."""
        # Given
        await seed(self.db, self.day, self.now, balances=Balances(schemes=(), locations=()))
        await save_today(self.db, self.day, self.now, cancelled=3)
        timing = replace(OZON_REPORTS, report_probe_seconds=0.15)
        self.enterContext(patch("app.infrastructure.ozon_list_cache.OZON_REPORTS", timing))
        # When
        reports = {
            (mode, path): await self.get(path, stock=mode)
            for mode in ("all", "out_of_stock")
            for path in ("", "/metrics", "/products")
        }
        available = await self.get()
        await save_today(self.db, self.day, self.now, cancelled=8)
        previous = reports["out_of_stock", ""].headers[VERSION]
        version = await self.wait_for_publication(previous, "out_of_stock")
        cancelled = await self.get(stock="out_of_stock", headers={VERSION: version})
        # Then
        for response in reports.values():
            current = self.currents(response)["trusthome"]
            self.assertTrue(response.json()["products"][0]["stock_paused"])
            self.assertEqual(current["net_orders_count"], 5)
            self.assertIsNone(current["orders"])
            self.assertIsNone(current["turnover"])
        self.assertEqual(available.json()["products"], [])
        self.assertEqual(self.currents(cancelled)["trusthome"]["net_orders_count"], 0)

    # Тест-кейс: общий артикул на паузе и в продаже.
    # allureid: 9274dd4c-a924-4fe3-9036-764178c815b4
    async def test_mixed_paused_orders(self):
        """Тест-кейс: X в двух магазинах. Ожидается 5 и 2 шт. из одной загрузки заказов."""
        # Given
        self.stores = ("trusthome", "tris")
        await seed(self.db, self.day, self.now, balances=Balances(schemes=(), locations=()))
        await save_today(self.db, self.day, self.now, cancelled=3)
        await seed(self.db, self.day, self.now, "tris")
        await self.save("tris", _order("tris", "X", self.day, 2))
        # When
        with patch.object(
            AsyncTurnoverRepository, "load", autospec=True, side_effect=AsyncTurnoverRepository.load
        ) as load:
            response = await self.get(stock="all")
        # Then
        current = self.currents(response)
        quantities = {store: row["net_orders_count"] for store, row in current.items()}
        self.assertEqual(quantities, {"trusthome": 5, "tris": 2})
        self.assertEqual(sum(quantities.values()), 7)
        self.assertIsNone(current["trusthome"]["orders"])
        self.assertEqual(current["tris"]["orders"], 2)
        load.assert_awaited_once()

    def economics(self):
        return OzonEconomicsRepository(self.db, inbound=self.app.state.async_resources.inbound)

    def products_query(self, stock, days):
        return OzonProductsQuery(
            stores=self.stores,
            stock=stock,
            period_from=self.day - timedelta(days=days),
            period_to=self.day - timedelta(days=1),
        )

    # Тест-кейс: заранее загруженный оборот для выборок с товарами на паузе.
    # allureid: 9e11b770-9e4b-49b7-be26-ae952d168d39
    async def test_preloaded_turnover(self):
        """Тест-кейс: готовый источник на 7 дней. Ожидается совпадение обеих сборок без второго чтения."""
        # Given
        self.stores = ("trusthome", "tris")
        await seed(self.db, self.day, self.now, balances=Balances(schemes=(), locations=()))
        await save_today(self.db, self.day, self.now, cancelled=3)
        await seed(self.db, self.day, self.now, "tris")
        await self.save("tris", _order("tris", "X", self.day, 2))
        repo = self.economics()
        for stock in (OzonStockView.ALL, OzonStockView.OUT_OF_STOCK):
            with self.subTest(stock=stock):
                query = self.products_query(stock, 7)
                expected = await repo.products(query, query.period_to, False, today=self.day)
                source = await AsyncTurnoverRepository(self.db).read(
                    repo.turnover_query(query, self.day), today=self.day
                )
                # When
                with patch.object(AsyncTurnoverRepository, "read", autospec=True) as read:
                    report = await repo.products(
                        query, query.period_to, False, today=self.day, turnover_source=source
                    )
                # Then
                read.assert_not_awaited()
                self.assertEqual(report.products, expected.products)
                counts = {p.store_slug: p.current_economics.net_orders_count for p in report.products}
                values = {"trusthome": 5}
                if stock == OzonStockView.ALL:
                    values["tris"] = 2
                self.assertEqual(counts, values)

    async def seed_zero_advertising(self):
        period = calculator_advertising_period(self.day)
        async with self.db.transaction(write=True) as connection:
            for source in AdvertisingSource:
                status = AdvertisingSourceStatus(
                    store_slug="trusthome",
                    source=source,
                    period=period,
                    state="ready",
                    attempted_at=self.now,
                    snapshot=AdvertisingSnapshot(
                        store_slug="trusthome",
                        source=source,
                        period=period,
                        synced_at=self.now,
                        includes_cpc=False,
                        finalized=True,
                    ),
                )
                await connection.execute(
                    table_for(OzonAdvertisingSourceRecord)
                    .insert()
                    .values(
                        store_slug="trusthome",
                        source=source,
                        period_from=period.start.isoformat(),
                        period_to=period.end.isoformat(),
                        payload=status.model_dump_json(),
                    )
                )

    # Тест-кейс: граница отбора по 21 закрытому дню.
    # allureid: d0501760-811d-4d4e-9793-1c0f28528140
    async def test_paused_closed_days(self):
        """Тест-кейс: вчерашнее окно активности. Ожидается учёт D−21 без D−22 и сегодняшних заказов."""
        # Given
        await seed(self.db, self.day, self.now, article="Y")
        await self.seed_zero_advertising()
        async with self.db.transaction(write=True) as connection:
            await connection.execute(
                table_for(StockItemRecord)
                .insert()
                .values(
                    store_slug="trusthome",
                    marketplace="OZON",
                    article="X",
                    name="Товар X",
                    barcode="1002",
                    mp_sku="1002",
                    mp_product_id="1002",
                    mp_updated_at=self.now.isoformat(),
                )
            )
        edge = self.day - timedelta(days=21)
        days = tuple(
            state.model_copy(update={"day": edge, "finalized": True})
            for state in _order_days("trusthome", self.day, self.now, False)
            if state.day == self.day
        )
        await self.save(
            "trusthome",
            _order("trusthome", "X", self.day, 8, cancelled=3),
            _order("trusthome", "X", edge - timedelta(days=1), 9),
            days=days,
            start=edge - timedelta(days=1),
        )
        repo = self.economics()
        # When
        for visible in (False, True):
            if visible:
                await self.save("trusthome", _order("trusthome", "X", edge, 1), start=edge)
            for stock in (OzonStockView.ALL, OzonStockView.OUT_OF_STOCK):
                with self.subTest(stock=stock, visible=visible):
                    query = self.products_query(stock, 30)
                    catalog = await repo.catalog(self.stores, stock_view=stock, today=self.day)
                    report = await repo.products(query, query.period_to, False, today=self.day)
                    # Then
                    expected = {"Y"} if stock == OzonStockView.ALL else set()
                    if visible:
                        expected.add("X")
                    self.assertEqual({p.article for p in catalog.products}, expected)
                    rows = {p.article: p for p in report.products}
                    self.assertEqual(set(rows), expected)
                    if visible:
                        self.assertTrue(rows["X"].stock_paused)
                        self.assertEqual(rows["X"].current_economics.net_orders_count, 5)
