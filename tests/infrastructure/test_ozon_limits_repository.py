import asyncio
import hashlib
import json
import os
import tempfile
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import IsolatedAsyncioTestCase, skipUnless
from unittest.mock import patch
from uuid import uuid4

import httpx
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.schema import CreateSchema, CreateTable, DropSchema

from app.application.ozon_limits import OzonLimitsService
from app.config import OzonApiLimitsSettings, settings
from app.dto.orders import OzonCredentials
from app.dto.ozon_limits import OzonRateFeedback, OzonRateState, PerformanceIdentity, PerformanceQuotaRequest
from app.dto.ozon_price_changes import OzonPriceChangeItem, OzonPriceChangePayload
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_http import AsyncHttp
from app.infrastructure.ozon_advertising_orm import OzonAdvertisingReportRecord, OzonAdvertisingRequestRecord
from app.infrastructure.ozon_limits_repository import BUDGET, CONTROL, LEASES, OzonLimitsRepository
from app.ozon.async_price_changes import AsyncPriceChangeClient

POSTGRES_URL = os.environ.get("CHECKSTOCK_TEST_OZON_PRICE_POSTGRES_URL", "")
T = datetime(2026, 12, 21, 12, tzinfo=UTC)
A, B = "test-client-a", "test-client-b"
BASE_URL = "https://api-seller.ozon.ru"
PRICES = "/v5/product/info/prices"
IMPORT = "/v1/product/import/prices"
STOCKS = "/v1/analytics/stocks"
TIMEOUT = 10


def moment(ms):
    return T + timedelta(milliseconds=ms)


def scopes(client=A, path=PRICES):
    return OzonLimitsService.seller_scopes(BASE_URL + path, {"Client-Id": client})


class LimitsFixture(IsolatedAsyncioTestCase):
    postgres = False

    async def asyncSetUp(self):
        config = settings.model_copy(
            update={"ozon_api_limits": OzonApiLimitsSettings(seller_requests_per_second=40)}
        )
        self.enterContext(patch("app.application.ozon_limits.settings", config))
        self.ms = 0
        self.calls = []
        self.batches = []
        self.waits = asyncio.Queue()
        self.entered = asyncio.Event()
        self.hold = None
        self.reply = None
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.MockTransport(self.transport))
        )
        if self.postgres:
            target = make_url(POSTGRES_URL)
            self.assertIn(target.host, ("localhost", "127.0.0.1", "::1"))
            self.namespace = "limits_test_" + uuid4().hex
            admin = AsyncDatabase(url=POSTGRES_URL)
            self.addAsyncCleanup(admin.close)
            async with admin.transaction(write=True) as conn:
                await conn.execute(CreateSchema(self.namespace))

            async def cleanup():
                async with admin.transaction(write=True) as conn:
                    await conn.execute(DropSchema(self.namespace, cascade=True))

            self.addAsyncCleanup(cleanup)
        else:
            self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "limits.db"
        self.observer = self.database("observer")
        async with self.observer.transaction(write=True) as conn:
            for table in (
                CONTROL,
                BUDGET,
                LEASES,
                table_for(OzonAdvertisingReportRecord),
                table_for(OzonAdvertisingRequestRecord),
            ):
                await conn.execute(CreateTable(table))
        self.web = self.http("web")
        self.loader = self.http("loader")
        self.account, self.method = scopes()
        self.stock = scopes(path=STOCKS)[1]

    def database(self, name):
        if self.postgres:
            url = make_url(POSTGRES_URL).update_query_dict(
                {"search_path": self.namespace, "application_name": self.namespace + name}
            )
            db = AsyncDatabase(url=url.render_as_string(hide_password=False))
        else:
            db = AsyncDatabase(url="", path=self.path)
        self.addAsyncCleanup(db.close)
        return db

    def http(self, name):
        def clock():
            return moment(self.ms)

        repo = OzonLimitsRepository(self.database(name), clock=clock)
        limits = OzonLimitsService(repo, clock=clock, sleep=self.pause)
        return AsyncHttp(self.client, limits=limits, sleep=self.pause)

    async def pause(self, seconds):
        wake = asyncio.Event()
        self.waits.put_nowait((seconds, wake))
        await asyncio.wait_for(wake.wait(), TIMEOUT)

    async def waiting(self, seconds):
        delay, wake = await asyncio.wait_for(self.waits.get(), TIMEOUT)
        self.assertAlmostEqual(delay, seconds)
        return wake

    def start(self, coroutine):
        task = asyncio.create_task(coroutine)

        async def cleanup():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

        self.addAsyncCleanup(cleanup)
        return task

    async def transport(self, request):
        path = request.url.path
        self.calls.append((request.headers["Client-Id"], path, self.ms))
        if path == STOCKS:
            self.batches.append(json.loads(request.content)["skus"])
        reply, self.reply = self.reply, None
        hold, self.hold = self.hold, None
        self.entered.set()
        if hold:
            await asyncio.wait_for(hold.wait(), TIMEOUT)
        if reply is not None:
            return reply
        if path == IMPORT:
            self.assertEqual(json.loads(request.content)["prices"][0]["price"], "1100")
            return httpx.Response(
                200, json={"result": [{"product_id": 701, "offer_id": "A-17", "updated": True, "errors": []}]}
            )
        return httpx.Response(200, json={"price": "1100", "currency_code": "RUB"})

    async def read(self, http, path=PRICES, *, client=A, attempts=1, barrier=None, sku=1):
        if barrier:
            await barrier.wait()
        return await http.request(
            "POST",
            BASE_URL + path,
            headers={"Client-Id": client, "Api-Key": "key-web" if http is self.web else "key-loader"},
            json={"skus": [sku]} if path == STOCKS else {"filter": {"offer_id": ["A-17"]}},
            backoff=1,
            attempts=attempts,
        )

    async def import_price(self, client):
        seller = AsyncPriceChangeClient(self.web, OzonCredentials(client_id=client, api_key="key-web"))
        item = OzonPriceChangeItem(
            product_id=701, price=1100, currency_code="RUB", old_price=1600, min_price=500
        )
        receipt = await asyncio.wait_for(seller.update(OzonPriceChangePayload(prices=(item,))), TIMEOUT)
        self.assertTrue(receipt.result[0].updated)
        self.assertEqual(receipt.result[0].product_id, 701)

    async def seed(self, *rates):
        async with self.observer.transaction(write=True) as conn:
            for scope, ms, spacing in rates:
                await conn.execute(
                    CONTROL.insert().values(
                        scope=scope.key,
                        payload=json.dumps({"next_at": moment(ms).isoformat(), "spacing": spacing}),
                    )
                )

    async def rows(self, *, lock=False):
        async with self.observer.transaction(write=lock) as conn:
            query = select(CONTROL.c.scope, CONTROL.c.payload)
            if lock:
                query = query.with_for_update(nowait=True)
            return dict((await conn.execute(query)).all())

    async def deadlines(self, *expected):
        rows = await self.rows()
        for scope, ms in expected:
            state = OzonRateState.model_validate_json(rows[scope.key])
            self.assertEqual(state.next_at, moment(ms), scope.key)


class SqliteLimitsTests(LimitsFixture):
    # Тест-кейс: L08 · SQLite, прежний формат.
    # allureid: 36e438e7-dd7f-4e38-b47f-917441fdc20f
    async def test_old_spacing_used_only_for_existing_deadline(self):
        """Тест-кейс: L08 · В прежнем JSON есть разовая пауза и spacing=120.
        Ожидается допуск двух клиентов с интервалом 25 мс после паузы без миграции.
        """

        # Given
        async def schema():
            async with self.observer.transaction() as conn:
                return await conn.scalar(text("SELECT sql FROM sqlite_master WHERE name='ozon_api_control'"))

        account_digest = hashlib.sha256(A.encode()).hexdigest()
        method_digest = hashlib.sha256((account_digest + PRICES).encode()).hexdigest()
        self.assertEqual(self.account.key, "seller:" + account_digest)
        self.assertEqual(self.method.key, "seller-method:" + method_digest)
        await self.seed((self.account, 0, 0.025), (self.method, 5000, 120))
        original = await schema()
        self.hold = hold = asyncio.Event()

        # When
        tasks = [self.start(self.read(http)) for http in (self.web, self.loader)]
        wakes = [await self.waiting(5) for _ in tasks]
        self.ms = 4999
        self.assertEqual(self.calls, [])
        self.ms = 5000
        for wake in wakes:
            wake.set()
        await asyncio.wait_for(self.entered.wait(), TIMEOUT)
        second = await self.waiting(0.025)
        hold.set()
        self.ms = 5024
        self.assertEqual(self.calls, [(A, PRICES, 5000)])
        self.ms = 5025
        second.set()
        responses = await asyncio.gather(*tasks)

        # Then
        self.assertTrue(all(response.is_success for response in responses))
        self.assertEqual(self.calls, [(A, PRICES, 5000), (A, PRICES, 5025)])
        self.observer = self.database("reopened")
        self.assertEqual(await schema(), original)
        self.assertEqual(
            {key for key in await self.rows() if key.startswith("seller")},
            {self.account.key, self.method.key},
        )
        await self.deadlines((self.account, 5050), (self.method, 5050))


@skipUnless(POSTGRES_URL, "CHECKSTOCK_TEST_OZON_PRICE_POSTGRES_URL is not configured")
class PostgresLimitsTests(LimitsFixture):
    postgres = True

    @asynccontextmanager
    async def locked(self, key):
        async with self.database("holder").transaction(write=True) as conn:
            row = await conn.scalar(select(CONTROL.c.scope).where(CONTROL.c.scope == key).with_for_update())
            self.assertEqual(row, key)
            yield await conn.scalar(text("SELECT pg_backend_pid()"))

    async def blocked_by(self):
        async with asyncio.timeout(TIMEOUT):
            while True:
                async with self.observer.transaction() as conn:
                    pids = await conn.scalar(
                        text(
                            "SELECT pg_blocking_pids(pid) FROM pg_stat_activity WHERE application_name = :name AND wait_event_type = 'Lock'"
                        ),
                        {"name": self.namespace + "loader"},
                    )
                if pids:
                    return pids
                await asyncio.sleep(0.01)

    # Тест-кейс: L01 · PostgreSQL, независимые кабинеты.
    # allureid: 4034b952-8de3-4d94-b905-3baa122ab627
    async def test_independent_accounts(self):
        """Тест-кейс: L01 · Удерживаются coordination и кабинет A.
        Ожидается импорт B и затем чтение A без ожидания общей строки.
        """
        # Given
        account_b, method_b = scopes(B, IMPORT)
        await self.seed(*[(scope, -1, 0.025) for scope in (self.account, self.method, account_b, method_b)])
        async with self.observer.transaction(write=True) as conn:
            await conn.execute(CONTROL.insert().values(scope="coordination", payload="{}"))

        # When
        async with self.locked("coordination"):
            async with self.locked(self.account.key) as owner:
                read = self.start(self.read(self.loader))
                self.assertEqual(await self.blocked_by(), [owner])
                self.assertEqual(self.calls, [])
                await self.import_price(B)
                self.assertEqual(self.calls, [(B, IMPORT, 0)])
                await self.deadlines((account_b, 25), (method_b, 25))
            result = await asyncio.wait_for(read, TIMEOUT)

        # Then
        self.assertTrue(result.is_success)
        self.assertEqual(self.calls, [(B, IMPORT, 0), (A, PRICES, 0)])

    # Тест-кейс: L02 · PostgreSQL, сначала метод.
    # allureid: 10c1ba46-2f93-4e8e-b60f-af62a611fd6f
    async def test_waiting_method_does_not_lock_account(self):
        """Тест-кейс: L02 · Чтение ждёт занятую строку метода.
        Ожидается успешный импорт в этот кабинет и чтение только спустя 25 мс.
        """
        # Given
        await self.seed(*[(scope, -1, 0.025) for scope in (self.account, self.method, scopes(A, IMPORT)[1])])

        # When
        async with self.locked(self.method.key) as owner:
            read = self.start(self.read(self.loader))
            self.assertEqual(await self.blocked_by(), [owner])
            async with self.observer.transaction(write=True) as conn:
                await conn.execute(
                    select(CONTROL).where(CONTROL.c.scope == self.account.key).with_for_update(nowait=True)
                )
            await self.import_price(A)
            await self.deadlines((self.account, 25))
        wake = await self.waiting(0.025)
        self.ms = 24
        self.assertEqual(self.calls, [(A, IMPORT, 0)])
        self.ms = 25
        wake.set()
        result = await read

        # Then
        self.assertTrue(result.is_success)
        self.assertEqual(self.calls, [(A, IMPORT, 0), (A, PRICES, 25)])

    async def race(self, path, delay):
        barrier = asyncio.Barrier(2)
        tasks = (
            self.start(self.read(self.web, path, barrier=barrier, sku=1)),
            self.start(self.read(self.loader, STOCKS, barrier=barrier, sku=2)),
        )
        wake = await self.waiting(delay)
        done, pending = await asyncio.wait(tasks, timeout=TIMEOUT, return_when=asyncio.FIRST_COMPLETED)
        self.assertEqual(len(done), 1)
        self.assertTrue(done.pop().result().is_success)
        self.assertEqual(len(self.calls), 1)
        return pending.pop(), wake

    # Тест-кейс: L03 · PostgreSQL, первое обращение.
    # allureid: cdda371d-b7af-4d6a-a9c9-db9f7f9a67de
    async def test_shared_rate_on_first_requests(self):
        """Тест-кейс: L03 · Два метода одного кабинета одновременно стартуют с разными ключами.
        Ожидается один допуск в T и следующий через 25 мс без опережающего резерва.
        """
        # Given
        self.assertFalse(await self.rows())

        # When
        pending, wake = await self.race(PRICES, 0.025)
        first = self.calls[0][1]
        second = STOCKS if first == PRICES else PRICES
        intervals = {PRICES: 25, STOCKS: 1500}
        await self.deadlines((self.account, 25), (scopes(A, first)[1], intervals[first]))
        saved = (await self.rows()).get(scopes(A, second)[1].key)
        if saved:
            self.assertLessEqual(OzonRateState.model_validate_json(saved).next_at, T)
        self.ms = 24
        self.assertEqual(self.calls, [(A, first, 0)])
        self.ms = 25
        wake.set()
        result = await pending

        # Then
        self.assertTrue(result.is_success)
        self.assertEqual(self.calls, [(A, first, 0), (A, second, 25)])
        keys = {key for key in await self.rows() if key.startswith("seller")}
        self.assertEqual(keys, {scope.key for scope in (self.account, self.method, self.stock)})
        for key in keys:
            self.assertNotIn(A, key)
            self.assertNotIn("key-", key)
        await self.deadlines(
            (self.account, 50),
            (scopes(A, first)[1], intervals[first]),
            (scopes(A, second)[1], 25 + intervals[second]),
        )

    # Тест-кейс: L04 · PostgreSQL, один метод.
    # allureid: 683e4b11-a9a8-4844-8427-936a47a27c93
    async def test_first_stock_batches_follow_method_interval(self):
        """Тест-кейс: L04 · Два пакета остатков стартуют одновременно.
        Ожидается интервал 1,5 с для остатков, цены доступны уже через 25 мс.
        """
        # Given
        self.assertFalse(await self.rows())

        # When
        pending, wake = await self.race(STOCKS, 1.5)
        await self.deadlines((self.account, 25), (self.stock, 1500))
        self.ms = 24
        read = self.start(self.read(self.web))
        price_wake = await self.waiting(0.001)
        self.ms = 25
        price_wake.set()
        await read
        await self.deadlines((self.account, 50), (self.method, 50), (self.stock, 1500))
        self.ms = 1499
        self.assertEqual(self.calls, [(A, STOCKS, 0), (A, PRICES, 25)])
        self.ms = 1500
        wake.set()
        result = await pending

        # Then
        self.assertTrue(result.is_success)
        self.assertEqual(self.calls, [(A, STOCKS, 0), (A, PRICES, 25), (A, STOCKS, 1500)])
        self.assertCountEqual(self.batches, [[1], [2]])
        await self.deadlines((self.stock, 3000))

    async def assert_web_released_rows(self):
        rows = await self.rows(lock=True)
        self.assertIn(self.account.key, rows)
        self.assertIn(self.method.key, rows)
        async with self.observer.transaction() as conn:
            active = await conn.scalar(
                text(
                    "SELECT count(*) FROM pg_stat_activity WHERE application_name = :name AND xact_start IS NOT NULL"
                ),
                {"name": self.namespace + "web"},
            )
        self.assertEqual(active, 0)

    # Тест-кейс: L05 · PostgreSQL, повтор чтения.
    # allureid: 4eb33cff-ee2e-463b-b435-bdd51265810d
    async def test_retry_reserves_account_again_after_429(self):
        """Тест-кейс: L05 · В момент повтора чтения после 429 кабинет занял загрузчик.
        Ожидается новый допуск после общего интервала, при HTTP и сне строки свободны.
        """
        # Given
        self.hold = hold = asyncio.Event()
        self.reply = httpx.Response(429, headers={"Retry-After": "90"})

        # When
        request = self.start(self.read(self.web, attempts=2))
        await asyncio.wait_for(self.entered.wait(), TIMEOUT)
        await self.assert_web_released_rows()
        hold.set()
        retry = await self.waiting(90)
        await self.assert_web_released_rows()
        await self.deadlines((self.account, 25), (self.method, 90000))
        self.ms = 89999
        self.assertEqual(self.calls, [(A, PRICES, 0)])
        self.ms = 90000
        await self.read(self.loader, STOCKS)
        retry.set()
        wake = await self.waiting(0.025)
        self.ms = 90024
        self.assertEqual(self.calls, [(A, PRICES, 0), (A, STOCKS, 90000)])
        self.ms = 90025
        wake.set()
        response = await request

        # Then
        self.assertEqual(response.json(), {"price": "1100", "currency_code": "RUB"})
        await self.deadlines((self.account, 90050), (self.method, 90050))
        self.assertEqual(
            OzonRateState.model_validate_json((await self.rows())[self.method.key]).spacing, 0.025
        )
        self.ms = 90050
        await self.read(self.loader)
        self.assertEqual(
            self.calls, [(A, PRICES, 0), (A, STOCKS, 90000), (A, PRICES, 90025), (A, PRICES, 90050)]
        )

    # Тест-кейс: L06 · PostgreSQL, поздний успех.
    # allureid: 6d10f6fd-0cc0-4da9-b156-af52b29d9e39
    async def test_old_success_cannot_clear_newer_pause(self):
        """Тест-кейс: L06 · Ранее начатый запрос вернул 200 после 429 того же метода.
        Ожидается сохранение паузы на 60 с для следующего клиента только по ценам.
        """
        # Given
        self.ms = -25
        self.hold = hold = asyncio.Event()
        first = self.start(self.read(self.web))
        await asyncio.wait_for(self.entered.wait(), TIMEOUT)
        self.ms = 0
        self.reply = httpx.Response(429, headers={"Retry-After": "60"})
        self.assertEqual((await self.read(self.loader)).status_code, 429)
        await self.deadlines((self.method, 60000))

        # When
        self.ms = 1000
        hold.set()
        self.assertTrue((await first).is_success)
        renewed = self.http("restarted")
        await self.deadlines((self.method, 60000))
        prices = self.start(self.read(renewed))
        wake = await self.waiting(59)
        await self.read(renewed, STOCKS)
        self.ms = 59999
        self.assertEqual(self.calls, [(A, PRICES, -25), (A, PRICES, 0), (A, STOCKS, 1000)])
        self.ms = 60000
        wake.set()
        result = await prices

        # Then
        self.assertTrue(result.is_success)
        self.assertEqual(
            self.calls, [(A, PRICES, -25), (A, PRICES, 0), (A, STOCKS, 1000), (A, PRICES, 60000)]
        )

    # Тест-кейс: L07 · PostgreSQL, откат.
    # allureid: 50680106-024a-496a-b854-6fae7f5cee46
    async def test_failure_on_second_update_rolls_back_both(self):
        """Тест-кейс: L07 · Ошибка БД при обновлении второго срока.
        Ожидается откат обоих сроков до HTTP и успешная попытка без задержки.
        """
        # Given
        await self.seed((self.account, -1, 0.025), (self.method, -1, 0.025))
        before = await self.rows()
        async with self.observer.transaction(write=True) as conn:
            await conn.exec_driver_sql("CREATE SEQUENCE writes")
            await conn.exec_driver_sql("""
                CREATE FUNCTION reject_second() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    IF nextval('writes') = 2 THEN
                        RAISE EXCEPTION 'second deadline write';
                    END IF;
                    RETURN NEW;
                END; $$
            """)
            await conn.exec_driver_sql("""
                CREATE TRIGGER reject_update AFTER UPDATE ON ozon_api_control
                FOR EACH ROW EXECUTE FUNCTION reject_second()
            """)

        # When
        with self.assertRaisesRegex(DBAPIError, "second deadline write"):
            await self.read(self.web)

        # Then
        self.assertEqual(self.calls, [])
        self.assertEqual(await self.rows(lock=True), before)
        async with self.observer.transaction(write=True) as conn:
            await conn.exec_driver_sql("DROP TRIGGER reject_update ON ozon_api_control")
        self.assertTrue((await self.read(self.loader)).is_success)
        self.assertEqual(self.calls, [(A, PRICES, 0)])
        await self.deadlines((self.account, 25), (self.method, 25))

    # Тест-кейс: L09 · Performance API.
    # allureid: eca546ad-da04-4fa3-8b93-b310dc177bb6
    async def test_performance_adaptive_rate_budget_and_lease(self):
        """Тест-кейс: L09 · Во время паузы Performance выполняются чтения Seller.
        Ожидается интервал 4 с после одного успеха, бюджет и слот не изменены.
        """

        # Given
        async def quota():
            async with self.observer.transaction() as conn:
                return [(await conn.execute(select(table))).all() for table in (BUDGET, LEASES)]

        identity = PerformanceIdentity(
            store_slug="TEST", account_scope="test-account", organization_scope="test-org"
        )
        repo = OzonLimitsRepository(self.database("performance"), clock=lambda: moment(self.ms))
        performance = OzonLimitsService(repo, clock=lambda: moment(self.ms), sleep=self.pause)
        second_client = self.http("other-performance").limits
        self.assertIsNotNone(await repo.acquire_report(identity, T))
        await performance.reserve_performance(
            PerformanceQuotaRequest(
                identity=identity, account_export_limit=10, export_units=1, request_key="one"
            )
        )
        before = await quota()
        self.assertEqual([len(rows) for rows in before], [1, 1])

        # When
        await performance.wait_performance(identity)
        key = "performance:" + identity.account_scope
        self.assertEqual(OzonRateState.model_validate_json((await self.rows())[key]).spacing, 1.2)
        await performance.observe_performance(identity, OzonRateFeedback(status=429))
        second = self.start(second_client.wait_performance(identity))
        wake = await self.waiting(4)
        await self.read(self.web)
        self.ms = 25
        await self.read(self.loader)
        self.assertEqual(await quota(), before)
        self.ms = 3999
        self.assertFalse(second.done())
        self.ms = 4000
        wake.set()
        await second
        await second_client.observe_performance(identity, OzonRateFeedback(status=200))
        third = self.start(performance.wait_performance(identity))
        wake = await self.waiting(4)
        self.ms = 5200
        self.assertFalse(third.done())
        self.ms = 8000
        wake.set()
        await third

        # Then
        self.assertEqual(self.calls, [(A, PRICES, 0), (A, PRICES, 25)])
        state = OzonRateState.model_validate_json((await self.rows())[key])
        self.assertEqual((state.spacing, state.next_at), (4, moment(12000)))
        self.assertEqual(await quota(), before)

    # Тест-кейс: L10 · PostgreSQL, исчерпание квоты.
    # allureid: 4a5d196a-176f-4970-94dc-9395097ab2d5
    async def test_exhausted_quota_pauses_one_method_of_one_account(self):
        """Тест-кейс: L10 · Успешный ответ содержит нулевую квоту и Retry-After.
        Ожидается пауза 12 с только для метода данного кабинета.
        """
        # Given
        self.reply = httpx.Response(
            200,
            json={"price": "1100", "currency_code": "RUB"},
            headers={"Ratelimit-Remaining": "0", "Retry-After": "12"},
        )

        # When
        first = await self.read(self.web, attempts=2)
        self.assertEqual(first.json(), {"price": "1100", "currency_code": "RUB"})
        pending = self.start(self.read(self.loader))
        wake = await self.waiting(12)
        await self.read(self.loader, client=B)
        stocks = self.start(self.read(self.web, STOCKS))
        stocks_wake = await self.waiting(0.025)
        self.ms = 24
        self.assertEqual(self.calls, [(A, PRICES, 0), (B, PRICES, 0)])
        self.ms = 25
        stocks_wake.set()
        await stocks
        self.ms = 11999
        self.assertEqual(self.calls, [(A, PRICES, 0), (B, PRICES, 0), (A, STOCKS, 25)])
        self.ms = 12000
        wake.set()
        result = await pending

        # Then
        self.assertTrue(result.is_success)
        self.assertEqual(self.calls, [(A, PRICES, 0), (B, PRICES, 0), (A, STOCKS, 25), (A, PRICES, 12000)])
