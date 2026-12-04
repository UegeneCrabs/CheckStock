import asyncio
import unittest
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sqlalchemy import event, text
from sqlalchemy.util import await_only

from app.application.loading_cache import CacheLimits
from app.application.ozon_cache_revision import ReportRevision
from app.application.ozon_products_cache import OzonProductsCache
from app.dto.inbound_supplies import InboundItem, InboundSnapshot, InboundSupply
from app.dto.ozon_economics import (
    OzonOrderDay,
    OzonProducts,
    OzonProductsQuery,
    OzonReportRequest,
    OzonTurnoverData,
)
from app.dto.ozon_product_list import OzonProductList
from app.economics import ozon
from app.exports.stock_sheet_inbound import summarize
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.async_read_models import AsyncReadModels
from app.infrastructure.orm import OrmBase
from app.infrastructure.ozon_economics_repository import base_products
from app.infrastructure.read_context import current_read_connection
from app.repositories.catalog import get_catalog_items, get_ozon_economics_items, get_stock_items


class OzonCatalogTests(unittest.IsolatedAsyncioTestCase):
    database_url = ""

    async def asyncSetUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.db = AsyncDatabase(url=self.database_url, path=Path(directory) / "catalog.sqlite")
        self.addAsyncCleanup(self.db.close)
        self.reader = AsyncReadModels(self.db)
        names = ("stock_items", "mp_stock", "ff_stock", "catalog_barcodes", "catalog_article_aliases")
        async with self.db.transaction(write=True) as conn:
            await conn.run_sync(
                OrmBase.metadata.create_all, tables=[OrmBase.metadata.tables[n] for n in names]
            )
            await conn.execute(
                text("""
                INSERT INTO stock_items (id,store_slug,marketplace,article,barcode,name,mp_sku,mp_product_id,is_service)
                VALUES (1,'trusthome','OZON','A / blue','primary','Blue','sku-a','pid-a',0),
                       (2,'trusthome','OZON','A / red','primary','Red',NULL,NULL,0),
                       (3,'trusthome','OZON','service','','Service',NULL,NULL,1),
                       (4,'tris','OZON','A / blue','other','Other',NULL,NULL,0),
                       (5,'trusthome','WB','A / blue','wb','WB',NULL,NULL,0)
            """)
            )
            await conn.execute(
                text("""
                INSERT INTO catalog_barcodes VALUES (1,'z-extra'),(1,'more'),(2,'z-extra')
            """)
            )
            await conn.execute(
                text("""
                INSERT INTO catalog_article_aliases (store_slug,marketplace,article,target_article,identity,updated_at)
                VALUES ('trusthome','OZON','old-a','A / blue','pid-a','2026-11-20')
            """)
            )
            await conn.execute(
                text("""
                INSERT INTO mp_stock (store_slug,article,marketplace,scheme,quantity)
                VALUES ('trusthome','A / blue','OZON','fbo',9),('trusthome','A / blue','OZON','fbs',0),
                       ('tris','A / blue','OZON','fbo',77),('trusthome','A / blue','WB','fbo',88)
            """)
            )
            await conn.execute(
                text("""
                INSERT INTO ff_stock (store_slug,article,fulfillment,marketplace,quantity)
                VALUES ('trusthome','A / blue','one','OZON',2),('trusthome','A / blue','two','OZON',3)
            """)
            )
        self.queries = []
        event.listen(self.db.engine.sync_engine, "before_cursor_execute", self.record)

    def record(self, conn, cursor, statement, params, context, many):
        if statement.lstrip().upper().startswith("SELECT"):
            self.queries.append(statement)

    def snapshot(self, *items):
        return InboundSnapshot(
            marketplace="OZON",
            store_slug="trusthome",
            status="ok",
            last_success=datetime.now(UTC).isoformat(),
            supplies=(
                InboundSupply(
                    key="1", supply_id="1", status="IN_TRANSIT", status_label="", stage="transit", items=items
                ),
            ),
        )

    # Тест-кейс: один запрос возвращает идентификаторы и остатки нужного магазина.
    async def test_store_marketplace_services_and_balances(self):
        """Тест-кейс: каталог включает товары с отсутствующими идентификаторами. Ожидается изоляция магазина, площадки и услуг."""

        # Given
        def read():
            return [get_ozon_economics_items(s) for s in ("trusthome", "tris", "empty")]

        # When
        first, second, empty = await self.reader.read(read)
        # Then
        self.assertEqual(len(self.queries), 3)
        self.assertEqual([r["article"] for r in first], ["A / blue", "A / red"])
        self.assertEqual((first[0]["fbo_stock"], first[0]["fbs_stock"], first[0]["ff_available"]), (9, 0, 5))
        self.assertTrue(
            all(first[1][k] is None for k in ("mp_sku", "mp_product_id", "fbo_stock", "ff_available"))
        )
        self.assertEqual([(r["barcode"], r["fbo_stock"]) for r in second], [("other", 77)])
        self.assertEqual(empty, [])

    # Тест-кейс: поставки получают прежние соответствия, включая неоднозначные.
    async def test_matching_and_legacy_full_identities(self):
        """Тест-кейс: сравнение поставок по двум каталогам. Ожидается сохранение приоритета артикула, SKU и основного штрихкода."""
        # Given
        full, stock, compact = await self.reader.read(
            lambda: (
                get_catalog_items("trusthome", "OZON"),
                get_stock_items("trusthome", "OZON"),
                get_ozon_economics_items("trusthome"),
            )
        )
        # When
        self.assertEqual(full[0]["barcodes"], ["more", "primary", "z-extra"])
        self.assertEqual(full[0]["article_aliases"], ["old-a"])
        self.assertEqual(stock[0]["barcodes"], full[0]["barcodes"])
        cases = [
            (dict(article="A / red", barcode="primary"), {"A / red": 3}),
            (dict(article="a"), {}),
            (dict(barcode="primary"), {}),
            (dict(sku="SKU-A"), {"A / blue": 3}),
            (dict(sku="pid-a"), {"A / blue": 3}),
            (dict(barcode="z-extra"), {"z-extra": 3}),
            (dict(article="old-a"), {"old-a": 3}),
        ]
        for fields, confirmed in cases:
            with self.subTest(fields=fields):
                snap = self.snapshot(InboundItem(quantity=3, **fields))
                legacy = summarize(snap, full)
                current = summarize(snap, compact)
                # Then
                self.assertEqual(current.quantities, legacy.quantities)
                self.assertEqual(current.confirmed_quantities, confirmed)
                current.catalog[0]["barcode"] = "changed by a consumer"
                self.assertEqual(compact[0]["barcode"], "primary")

    # Тест-кейс: карточка читает остатки артикула и компактные алиасы для поставок.
    async def test_build_addresses_stock_and_preserves_inbound_aliases(self):
        """Тест-кейс: узкая карточка при неоднозначной поставке. Ожидается адресный SELECT остатков и учёт соседнего артикула."""
        # Given
        snapshot = self.snapshot(InboundItem(article="A", quantity=8), InboundItem(sku="pid-a", quantity=4))
        for dep in (
            ozon.unit_economics_data_errors.source_states,
            ozon.unit_economics_repository.get_ozon_source_values,
            ozon.ozon_reputation.get_store,
        ):
            self.enterContext(patch(dep.__module__ + "." + dep.__name__, return_value={}))
        # When
        rows = await self.reader.read(
            lambda: ozon.load_products(
                ("trusthome",),
                "A / blue",
                inbound_snapshots={"trusthome": snapshot},
                include_legacy_metrics=False,
            )
        )
        # Then
        self.assertEqual(len(self.queries), 2)
        self.assertIn("si.article IN", self.queries[0])
        self.assertIn("SELECT article, barcode, mp_sku, mp_product_id", self.queries[1])
        self.assertNotIn("mp_stock", self.queries[1])
        self.assertEqual(len(rows), 1)
        self.assertEqual(
            (rows[0]["barcode"], rows[0]["mp_sku"], rows[0]["mp_product_id"]), ("primary", "sku-a", "pid-a")
        )
        self.assertEqual(
            (
                rows[0]["stock"]["fulfillment"],
                rows[0]["stock"]["inbound"],
                rows[0]["stock"]["inbound_partial"],
            ),
            (5, 4, True),
        )

    # Тест-кейс: один пакет каталога принимает более тысячи артикулов и исключает сервисные позиции.
    async def test_addressed_catalog_large_and_empty(self):
        """Тест-кейс: ограниченная выборка. Ожидается один запрос для набора и отсутствие запроса для пустого набора."""
        # Given
        articles = frozenset({"A / blue", "service", *(str(i) for i in range(1200))})
        # When
        rows = await self.reader.read(lambda: get_ozon_economics_items("trusthome", articles=articles))
        empty = await self.reader.read(lambda: get_ozon_economics_items("trusthome", articles=frozenset()))
        # Then
        self.assertEqual(len(self.queries), 1)
        self.assertEqual([row["article"] for row in rows], ["A / blue"])
        self.assertEqual(rows[0]["ff_available"], 5)
        self.assertEqual(rows[0]["fbs_stock"], 0)
        self.assertEqual(empty, [])

    # Тест-кейс: независимые сборки выполняются одновременно.
    async def test_concurrent_reads_and_catalog_update(self):
        """Тест-кейс: пересечение транзакций двух магазинов. Ожидаются независимые результаты и новые данные следующей сборки."""
        # Given
        barrier = asyncio.Barrier(2)

        def read(store):
            rows = get_ozon_economics_items(store)
            await_only(barrier.wait())
            return rows

        # When
        first, second = await asyncio.gather(
            self.reader.read(lambda: read("trusthome")), self.reader.read(lambda: read("tris"))
        )
        async with self.db.transaction(write=True) as conn:
            await conn.execute(text("UPDATE stock_items SET barcode='new' WHERE id=1"))
        updated = await self.reader.read(lambda: get_ozon_economics_items("trusthome"))
        # Then
        self.assertEqual(
            [first[0]["barcode"], second[0]["barcode"], updated[0]["barcode"]], ["primary", "other", "new"]
        )
        self.assertIsNone(current_read_connection())

    # Тест-кейс: каталог обновляется, пока менеджерская сборка ещё выполняется.
    async def test_update_during_build_keeps_materialized_rows(self):
        """Тест-кейс: смена основного штрихкода во время сборки. Ожидается сохранение исходных строк и свежие данные следующего чтения."""
        # Given
        if self.db.engine.dialect.name == "sqlite":
            async with self.db.engine.connect() as conn:
                await conn.exec_driver_sql("PRAGMA journal_mode=WAL")
        loaded, resume = asyncio.Event(), asyncio.Event()

        def read():
            rows = get_ozon_economics_items("trusthome")
            loaded.set()
            await_only(resume.wait())
            return rows

        # When
        initial = asyncio.create_task(self.reader.read(read))
        try:
            await asyncio.wait_for(loaded.wait(), 5)
            async with self.db.transaction(write=True) as conn:
                await conn.execute(text("UPDATE stock_items SET barcode='' WHERE id=1"))
        finally:
            resume.set()
        previous = await initial
        fresh = await self.reader.read(lambda: get_ozon_economics_items("trusthome"))
        # Then
        self.assertEqual(previous[0]["barcode"], "primary")
        self.assertEqual(fresh[0]["barcode"], "")
        self.assertEqual(len(self.queries), 2)

    # Тест-кейс: ошибка и отмена прерывают сборку во время чтения.
    async def test_cleanup_after_failure_and_cancellation(self):
        """Тест-кейс: выход из repository_read_scope при прерывании. Ожидается успешное независимое повторное чтение."""
        # Given
        started = asyncio.Event()

        async def broken(wait):
            def load():
                get_ozon_economics_items("trusthome")
                if wait:
                    started.set()
                    await_only(asyncio.Event().wait())
                raise ValueError("fixture")

            try:
                await self.reader.read(load)
            finally:
                self.assertIsNone(current_read_connection())

        # When
        with self.assertRaises(ValueError):
            await broken(False)
        task = asyncio.create_task(broken(True))
        await asyncio.wait_for(started.wait(), 5)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        rows = await self.reader.read(lambda: get_ozon_economics_items("tris"))
        # Then
        self.assertEqual([r["barcode"] for r in rows], ["other"])

    # Тест-кейс: клиенты и фоновое обновление используют один каталог на сборку.
    async def test_single_flight_and_background_rebuild(self):
        """Тест-кейс: группа клиентов и истечение срока. Ожидается один SELECT на холодную и один на фоновую сборку."""
        # Given
        spawned = []

        def spawn(coroutine):
            task = asyncio.create_task(coroutine)
            spawned.append(task)
            return task

        async def revision(stores):
            return ReportRevision((), None)

        cache = OzonProductsCache(
            60,
            spawn,
            revision=revision,
            limits=CacheLimits(
                ttl=0, entries=8, bytes=1000000, entry_bytes=1000000, slots=1, queue=12, waiters=20
            ),
        )
        self.addCleanup(cache.close)
        self.addAsyncCleanup(cache.pending.close)
        query = OzonReportRequest().query(("trusthome",))
        seen = []

        async def load(q):
            rows = await self.reader.read(lambda: get_ozon_economics_items(q.stores[0]))
            seen.append(rows[0]["barcode"])
            return OzonProducts(
                products=(),
                period_mode="preset",
                period_days=7,
                period_from=q.period_from,
                period_to=q.period_to,
                last_complete_day=q.period_to,
            )

        # When
        clients = await asyncio.gather(*(cache.get(query, load, accepts_gzip=True) for _ in range(10)))
        async with self.db.transaction(write=True) as conn:
            await conn.execute(text("UPDATE stock_items SET barcode='updated' WHERE id=1"))
        with patch("app.application.ozon_products_cache.monotonic", return_value=clients[0].expires_at + 1):
            stale = await cache.get(query, load, accepts_gzip=True)
        await asyncio.gather(*spawned)
        await cache.get(query, load, accepts_gzip=True)
        # Then
        self.assertTrue(all(result is stale for result in clients))
        self.assertEqual(len(spawned), 1)
        self.assertEqual(seen, ["primary", "updated"])
        self.assertEqual(len(self.queries), 2)

    # Тест-кейс: полная и облегчённая модели совпадают с вычислением на прежних источниках.
    async def test_report_dtos_match_legacy_sources(self):
        """Тест-кейс: один снимок с оборотом и поставкой. Ожидается одинаковый JSON обеих моделей."""
        # Given
        day = date(2026, 11, 20)
        store = "trusthome"
        article = "A / blue"
        days = {store: frozenset({day})}
        order = OzonOrderDay(store_slug=store, article=article, day=day, amount=Decimal("125.40"), ordered=2)
        turnover = OzonTurnoverData(
            products={(store, article): (order,)},
            confirmed_days=days,
            eligible_days=days,
            stale_stores=frozenset(),
            updated_at={},
        )
        snapshot = self.snapshot(InboundItem(sku="pid-a", quantity=5))
        query = OzonProductsQuery(stores=(store,), period_from=day, period_to=day)
        for dep in (
            ozon.unit_economics_data_errors.source_states,
            ozon.unit_economics_repository.get_ozon_source_values,
            ozon.ozon_reputation.get_store,
        ):
            self.enterContext(patch(dep.__module__ + "." + dep.__name__, return_value={}))

        def legacy(slug):
            items = get_catalog_items(slug, "OZON")
            stocks = {r["article"]: r for r in get_stock_items(slug, "OZON")}
            return [
                dict(stocks[row["article"]], **{k: row[k] for k in ("mp_sku", "mp_product_id")})
                for row in items
            ]

        def report():
            return OzonProducts(
                products=base_products(query, {store: snapshot}, turnover),
                period_days=1,
                period_mode="custom",
                period_from=day,
                period_to=day,
                last_complete_day=day,
            )

        # When
        with patch.object(ozon, "get_ozon_economics_items", legacy):
            previous = await self.reader.read(report)
        current = await self.reader.read(report)
        # Then
        self.assertEqual(current.products[0].economics_7d.turnover, 125.40)
        self.assertEqual(current.products[0].stock.inbound, 5)
        self.assertEqual(current.model_dump_json(), previous.model_dump_json())
        self.assertEqual(
            OzonProductList.model_validate(current).model_dump_json(),
            OzonProductList.model_validate(previous).model_dump_json(),
        )
