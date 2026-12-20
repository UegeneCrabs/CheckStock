import asyncio
import gzip
import json
import os
import sys
from contextlib import suppress
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import func, select

from app.application.stock import StockMovementService
from app.core.constants import OZON_REPORTS, Marketplace
from app.dto.stock import StockIncrement
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.orm import (
    FulfillmentStockRecord,
    InboundSupplySnapshotRecord,
    MarketplaceStockRecord,
    SalesOrderLineRecord,
)
from app.infrastructure.ozon_economics_repository import OzonEconomicsRepository
from app.infrastructure.stock_repository import SqlAlchemyStockUnitOfWork
from app.web.json_gzip import OZON_API
from tests.web.ozon_stock_fixture import BASE, FIELDS, StockTableCase, serve
from tests.web.ozon_stock_sources import seed, set_fbo, set_orders
from tests.web.test_ozon_stock_encoding import publication_hashes

VERSION = "X-Ozon-Report-Version"
PUBLISHED = "X-Ozon-Report-Published-At"
AFTER_FBO = (25, 8, 14, 3, 12.5, 7)


async def publish_in_child():
    case = StockTableCase()
    case.day = date.fromisoformat(sys.argv[1])
    case.now = datetime.fromisoformat(sys.argv[2])
    case.db = AsyncDatabase(url=os.environ.get("STOCK_CHILD_DB", ""), path=Path(sys.argv[3]))

    try:
        await case.configure()
        for case.stores in (("trusthome", "tris"), ("trusthome",)):
            response = await case.get()
            response.raise_for_status()
            row = next(
                item for item in await case.publications() if item.version == response.headers[VERSION]
            )
            case.assertEqual(gzip.decompress(row.payload), response.content)
            case.assertEqual((row.scope, row.source), await publication_hashes(case))
    finally:
        try:
            if hasattr(case, "resources"):
                await case.resources.aclose()
        finally:
            await case.db.close()


class RefreshTests(StockTableCase):
    async def initial(self):
        await seed(self.db, self.day, self.now)
        timing = replace(OZON_REPORTS, report_probe_seconds=0.15, report_retry_seconds=0.5)
        for module in ("app.infrastructure.ozon_list_cache", "app.web.routers.ozon_economics"):
            self.enterContext(patch(f"{module}.OZON_REPORTS", timing))
        response = await self.get()
        self.assert_stock(response)
        (self.before,) = await self.publications()
        self.assertEqual((self.before.scope, self.before.source), await publication_hashes(self))
        self.assert_response(response, self.before)
        self.assert_metadata(await self.metadata(), self.before)

    async def metadata(self):
        response = await self.get("/table-version", view="full")
        self.assertEqual(response.status_code, 200)
        return response.json()

    def assert_metadata(self, data, row):
        self.assertEqual(data["version"], row.version)
        self.assertEqual(
            datetime.fromisoformat(data["published_at"]), datetime.fromisoformat(row.published_at)
        )

    def assert_response(self, response, row):
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Content-Encoding", response.headers)
        self.assertEqual(response.headers[VERSION], row.version)
        self.assertEqual(response.headers[PUBLISHED], row.published_at)
        self.assertEqual(response.content, gzip.decompress(row.payload))
        self.assertCountEqual(
            [(item["store_slug"], item["article"]) for item in response.json()["products"]],
            [(store, "X") for store in self.stores],
        )

    async def unchanged(self, *, version=False):
        self.assert_metadata(await self.metadata(), self.before)
        response = await self.get(headers={VERSION: self.before.version} if version else None)
        self.assert_response(response, self.before)
        self.assert_stock(response)
        self.assertEqual(await self.publications(), [self.before])

    async def updated(self, expected, *, orders=42):
        async with asyncio.timeout(15):
            while (meta := await self.metadata())["version"] == self.before.version:
                await asyncio.sleep(0.06)
        (row,) = await self.publications()
        self.assert_metadata(meta, row)
        self.assertNotEqual(UUID(row.version), UUID(self.before.version))
        self.assertEqual(row.scope, self.before.scope)
        self.assertNotEqual(row.source, self.before.source)
        self.assertEqual((row.scope, row.source), await publication_hashes(self))
        response = await self.get(headers={VERSION: meta["version"]})
        self.assert_response(response, row)
        stock = self.assert_stock(response, expected)
        self.assertEqual(
            (stock["orders_21d"], stock["average_daily_orders"], stock["period_days"]),
            (orders, orders / 21, 21),
        )
        coverage = stock["coverage"]
        self.assertIs(coverage["complete"], True)
        self.assertEqual((coverage["days"], coverage["expected_days"]), (21, 21))
        self.assertEqual(coverage["missing_dates"], [])
        self.assertEqual(
            coverage["dates"], [(self.day - timedelta(days=i)).isoformat() for i in range(20, -1, -1)]
        )
        self.assertFalse(stock["inbound_partial"])
        self.assertEqual(stock["inbound_state"], "awaiting_acceptance")
        self.assertCountEqual(
            [(x["name"], x["quantity"]) for x in stock["fulfillment_locations"]],
            [("Север", 1), ("Юг", expected[3] - 1)],
        )
        return row

    async def write_fbo(self, quantity):
        await asyncio.to_thread(set_fbo, self.writer, self.now, quantity)

    # Тест-кейс: замена снимка FBO.
    # allureid: c4812b8c-8a96-47a4-a435-7e0828c0c0bf
    async def test_fbo(self):
        """Тест-кейс: растёт только FBO. Ожидается обновление общего запаса и срока."""
        # Given
        await self.initial()
        # When
        await self.write_fbo(14)
        # Then
        stock = table_for(MarketplaceStockRecord).c
        async with self.db.transaction() as conn:
            self.assertEqual(
                dict((await conn.execute(select(stock.scheme, stock.quantity))).all()),
                {"fbo": 14, "fbs": 6, "rfbs": 2},
            )
        await self.updated(AFTER_FBO)

    # Тест-кейс: ручная докладка на втором ФФ.
    # allureid: b9c1d45f-2639-4927-9ac7-6a1d6e6b4d80
    async def test_fulfillment(self):
        """Тест-кейс: поступили две штуки на ФФ. Ожидается новая версия с разбивкой 1 и 4."""
        # Given
        await self.initial()
        self.app.state.container.stock = StockMovementService(
            lambda: SqlAlchemyStockUnitOfWork(self.writer.session_factory), lambda: self.now
        )
        # When
        result = await self.client.post(
            "/stock/trusthome/add-ff-items",
            headers={"Idempotency-Key": str(uuid4())},
            json={
                "fulfillment": "Юг",
                "marketplace": "OZON",
                "confirmed": True,
                "note": "Приёмка",
                "items": [{"code": "X", "quantity": 2}],
            },
        )
        # Then
        self.assertEqual(result.status_code, 200, result.text)
        self.assertTrue(result.json()["ok"])
        await self.assert_ff(4)
        await self.updated((23, 8, 10, 5, 11.5, 7))

    # Тест-кейс: изменились только заказы.
    # allureid: 7348918d-76ba-4962-b103-beb8a8307b5f
    async def test_orders(self):
        """Тест-кейс: после отмен 63 единицы. Ожидается запас на семь дней."""
        # Given
        await self.initial()
        # When
        await set_orders(self.db, self.day, self.now, 63)
        # Then
        order = table_for(SalesOrderLineRecord).c
        async with self.db.transaction() as conn:
            quantity = await conn.scalar(
                select(func.sum(order.quantity - order.cancelled_quantity)).where(
                    order.store_slug == "trusthome",
                    order.article == "X",
                    order.ordered_at >= (self.day - timedelta(days=20)).isoformat(),
                    order.ordered_at < (self.day + timedelta(days=1)).isoformat(),
                )
            )
            self.assertEqual(quantity, 63)
        await self.updated((21, 8, 10, 3, 7, 7), orders=63)

    # Тест-кейс: изменился только состав поставки.
    # allureid: baaf2274-eb3c-4ff1-a743-8e1496cc2902
    async def test_inbound(self):
        """Тест-кейс: в пути стало 11. Ожидается прежний запас на 10,5 дня."""
        # Given
        await self.initial()
        snapshot = table_for(InboundSupplySnapshotRecord)
        async with self.db.transaction() as conn:
            previous = await conn.scalar(select(snapshot.c.payload_version))
        # When
        await self.reader.set_inbound(self.now, 11)
        # Then
        async with self.db.transaction() as conn:
            current = (await conn.execute(select(snapshot))).one()
        self.assertNotEqual(current.payload_version, previous)
        self.assertEqual(current.status, "ok")
        self.assertEqual(datetime.fromisoformat(current.last_success), self.now)
        (supply,) = json.loads(current.payload_json)
        (item,) = supply["items"]
        self.assertEqual((item["article"], item["quantity"], item["accepted_quantity"]), ("X", 13, 2))
        await self.updated((21, 8, 10, 3, 10.5, 11))

    async def assert_ff(self, south):
        ff = table_for(FulfillmentStockRecord).c
        async with self.db.transaction() as conn:
            rows = await conn.execute(select(ff.store_slug, ff.article, ff.fulfillment, ff.quantity))
            self.assertCountEqual(
                rows.all(), [("trusthome", "X", "Север", 1), ("trusthome", "X", "Юг", south)]
            )

    def rollback_ff(self):
        def read(connection):
            return tuple(
                connection.execute(
                    "SELECT quantity, version FROM ff_stock JOIN ozon_cache_source_revisions USING(store_slug) "
                    "WHERE source='ff_stock' AND fulfillment='Юг' AND article='X'"
                )
                .fetchone()
                .values()
            )

        with SqlAlchemyStockUnitOfWork(self.writer.session_factory) as uow:
            previous = read(uow.connection)
            uow.repository.increment(
                StockIncrement(
                    store_slug="trusthome",
                    article="X",
                    fulfillment="Юг",
                    marketplace=Marketplace.OZON,
                    quantity=2,
                    updated_at=self.now,
                )
            )
            uncommitted = read(uow.connection)
            uow.rollback()
        with self.writer.connect() as conn:
            self.assertEqual(read(conn), previous)
        self.assertEqual((previous[0], uncommitted[0]), (2, 4))
        self.assertGreater(uncommitted[1], previous[1])

    # Тест-кейс: складская операция отменена.
    # allureid: 2606dd32-e714-4ecf-9ff5-10b5d1cec71c
    async def test_rollback(self):
        """Тест-кейс: откат ФФ с ревизией. Ожидается неизменная публикация после двух опросов."""
        # Given
        await self.initial()
        # When
        await asyncio.to_thread(self.rollback_ff)
        await self.assert_ff(2)
        with patch.object(self.cache, "revision", wraps=self.cache.revision) as probe:
            async with asyncio.timeout(10):
                while probe.await_count < 3:
                    await asyncio.sleep(0.05)
        # Then
        self.assertEqual((self.before.scope, self.before.source), await publication_hashes(self))
        await self.unchanged(version=True)

    def delay_next_report(self, *, fail=False):
        original = OzonEconomicsRepository.products
        self.assembled = asyncio.Event()
        self.resume = asyncio.Event()
        self.retry = asyncio.Event()
        self.allow_retry = asyncio.Event()

        async def hold(repo, *args, **kwargs):
            if self.assembled.is_set():
                self.retry.set()
                await self.allow_retry.wait()
                return await original(repo, *args, **kwargs)
            result = await original(repo, *args, **kwargs)
            self.intermediate = result.products[0].stock.fbo
            self.assembled.set()
            await self.resume.wait()
            if fail:
                raise RuntimeError("Искусственный отказ сборки")
            return result

        self.enterContext(patch.object(OzonEconomicsRepository, "products", hold))

    # Тест-кейс: отказ фоновой сборки.
    # allureid: c34ea25f-8e89-4740-a763-0a78bbc594b5
    async def test_failed_build(self):
        """Тест-кейс: ошибка до публикации. Ожидается сохранение V0 до успешного повтора."""
        # Given
        await self.initial()
        self.delay_next_report(fail=True)
        # When
        await self.write_fbo(14)
        await asyncio.wait_for(self.assembled.wait(), 10)
        self.resume.set()
        await asyncio.wait_for(self.retry.wait(), 10)
        # Then
        self.assertEqual(self.intermediate, 14)
        await self.unchanged()
        self.allow_retry.set()
        await self.updated(AFTER_FBO)

    # Тест-кейс: ревизия изменилась во время сборки.
    # allureid: da58a2a4-794a-49da-aab9-330a46097505
    async def test_revision_changed(self):
        """Тест-кейс: FBO 10 → 14 → 16. Ожидается публикация только последнего изменения."""
        # Given
        await self.initial()
        self.delay_next_report()
        # When
        await self.write_fbo(14)
        await asyncio.wait_for(self.assembled.wait(), 10)
        middle = await publication_hashes(self)
        await self.write_fbo(16)
        latest = await publication_hashes(self)
        self.resume.set()
        await asyncio.wait_for(self.retry.wait(), 10)
        # Then
        self.assertEqual(self.intermediate, 14)
        self.assertEqual(len({self.before.source, middle.source, latest.source}), 3)
        await self.unchanged()
        self.allow_retry.set()
        await self.updated((27, 8, 16, 3, 13.5, 7))

    # Тест-кейс: полная таблица и события готовности.
    # allureid: 6c42b3c3-efee-4cf4-bcdc-2561a1742405
    async def test_stream(self):
        """Тест-кейс: активная SSE-подписка. Ожидаются ровно две согласованные версии."""
        # Given
        await self.initial()
        self.delay_next_report()
        # На клиенте могут оставаться keepalive, отправленные до паузы.
        during_pause = bytearray()
        frame_sent = asyncio.Event()

        async def watch_stream(scope, receive, send):
            async def observe(message):
                if self.assembled.is_set() and not self.resume.is_set():
                    during_pause.extend(message.get("body", b""))
                    if b"\n\n" in during_pause:
                        frame_sent.set()
                await send(message)

            await self.app(scope, receive, observe)

        url = await self.enterAsyncContext(serve(watch_stream))
        client = await self.enterAsyncContext(
            AsyncClient(base_url=url, cookies={"paketa_session": "fixture"})
        )
        async with client.stream(
            "GET", OZON_API + "/table-events", params={"period_days": 7, "stock": "in_stock", "view": "full"}
        ) as events:
            self.assertEqual(events.status_code, 200)
            self.assertTrue(events.headers["content-type"].startswith("text/event-stream"))
            lines = events.aiter_lines()

            async def next_line():
                async with asyncio.timeout(10):
                    async for line in lines:
                        if line:
                            return line
                self.fail("Соединение SSE закрыто")

            async def next_event():
                async with asyncio.timeout(10):
                    while (line := await next_line()) == ": keepalive":
                        pass
                self.assertTrue(line.startswith("data: "))
                return json.loads(line[6:])

            self.assert_metadata(await next_event(), self.before)
            # When
            await self.write_fbo(14)
            await asyncio.wait_for(self.assembled.wait(), 10)
            await self.unchanged(version=True)
            await asyncio.wait_for(frame_sent.wait(), 10)
            self.assertEqual(set(bytes(during_pause).splitlines()) - {b""}, {b": keepalive"})
            self.assertEqual(await next_line(), ": keepalive")
            self.resume.set()
            # Then
            published = await next_event()
            row = await self.updated(AFTER_FBO)
            self.assert_metadata(published, row)
            self.assertEqual(await next_line(), ": keepalive")

    async def publish_in_subprocess(self):
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-B",
            "-m",
            "tests.web.test_ozon_stock_refresh",
            self.day.isoformat(),
            self.now.isoformat(),
            str(self.path),
            env=dict(os.environ, STOCK_CHILD_DB=self.url),
        )
        try:
            self.assertEqual(await asyncio.wait_for(process.wait(), 60), 0)
        finally:
            if process.returncode is None:
                with suppress(ProcessLookupError):
                    process.kill()
                await process.wait()

    # Тест-кейс: чтение после остановки процесса сборки.
    # allureid: eec03252-40ac-4304-8594-40cd232f23db
    async def test_cross_process(self):
        """Тест-кейс: новая память с общей БД. Ожидается готовая версия только для своих прав."""
        # Given
        both = ("trusthome", "tris")
        for store in both:
            await seed(self.db, self.day, self.now, store)
        await self.publish_in_subprocess()
        narrow = ("trusthome",)
        rows = {r.scope: r for r in await self.publications()}
        self.assertEqual(len(rows), 2)
        self.stores = both
        ab = rows[(await publication_hashes(self)).scope]
        self.stores = narrow
        a = rows[(await publication_hashes(self)).scope]
        self.assertNotEqual(UUID(ab.version), UUID(a.version))
        # When
        with patch.object(
            OzonEconomicsRepository, "products", side_effect=AssertionError("Пересборка")
        ) as build:
            for self.stores, requested, expected in ((both, ab, ab), (narrow, ab, a), (narrow, a, a)):
                response = await self.get(headers={VERSION: requested.version})
                # Then
                self.assert_response(response, expected)
                values = [
                    (p["store_slug"], tuple(p["stock"][k] for k in FIELDS))
                    for p in response.json()["products"]
                ]
                wanted = [("trusthome", BASE)]
                if self.stores == both:
                    wanted.append(("tris", (12, 4, 6, 2, 4, 1)))
                else:
                    self.assertNotIn(ab.version, response.text)
                self.assertCountEqual(values, wanted)
            build.assert_not_awaited()
        self.assertEqual({r.scope: r for r in await self.publications()}, rows)


if __name__ == "__main__":
    asyncio.run(publish_in_child())
