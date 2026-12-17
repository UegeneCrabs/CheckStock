import asyncio
import json
import logging
import re
import sys
import tempfile
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import httpx
from fastapi import FastAPI, Request
from sqlalchemy import select

from app import container
from app.application.integration_views import schedule_for
from app.application.ozon_limits import OzonLimitsService
from app.config import settings
from app.core.constants import (
    JOBS,
    OZON_API,
    OZON_PRICE_CHANGES,
    OZON_PRICES,
    OZON_STOCK_SOURCE,
    Marketplace,
    OzonPriceSource,
    OzonProductWorkState,
)
from app.core.logging_config import CompactFormatter, TagCatalogHandler
from app.dto.orders import OzonCredentials
from app.dto.ozon_price_changes import OzonPriceChangeOperation
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_http import AsyncHttp
from app.infrastructure.async_job_repository import RUNS, SCHEDULES, SETTINGS, STATES, AsyncJobRepository
from app.infrastructure.orm import (
    FulfillmentStockRecord,
    MarketplaceStockRecord,
    StockItemRecord,
    SyncHealthRecord,
)
from app.infrastructure.ozon_limits_repository import CONTROL, OzonLimitsRepository
from app.infrastructure.ozon_price_changes_orm import OzonPriceChangeRecord, OzonPriceChangeReservation
from app.infrastructure.ozon_price_changes_repository import OzonPriceChangeRepository
from app.infrastructure.ozon_promotion_entry_orm import (
    OzonPromotionEntryRecord,
    OzonPromotionEntryReservation,
)
from app.infrastructure.ozon_stock_repository import OzonStockRepository
from app.jobs import async_scheduling, background, catalog, scheduling, worker
from app.jobs.async_locks import hold, is_running
from app.jobs.locks import SyncJobBusyError
from app.ozon.tokens import OzonCredentialsNotFoundError
from app.web.routers import ozon_prices

JOB = "ozon_price_recovery"
LOGGER = "app.jobs.ozon_price_recovery"
OPERATIONS = table_for(OzonPriceChangeRecord)
OWNERS = table_for(OzonPriceChangeReservation)
LEGACY = table_for(OzonPromotionEntryReservation)
CLOSED = "closed_unconfirmed"


class RecoveryTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now = datetime(2026, 12, 17, 12, 15, tzinfo=UTC)
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.database = AsyncDatabase(url="", path=self.directory / "prices.sqlite")
        self.addAsyncCleanup(self.database.close)
        self.repository = OzonPriceChangeRepository(self.database)
        async with self.database.transaction(write=True) as connection:
            for table in (
                OPERATIONS,
                OWNERS,
                LEGACY,
                table_for(OzonPromotionEntryRecord),
                RUNS,
                SCHEDULES,
                SETTINGS,
                STATES,
                CONTROL,
            ):
                await connection.run_sync(table.create)
        self.enterContext(
            patch.dict(
                vars(settings),
                background_sync_enabled=False,
                unit_economics_1c_price_sync_enabled=False,
                wb_hourly_prices_enabled=False,
                ozon_price_recovery_enabled=True,
                ozon_price_recovery_interval_seconds=30,
                ozon_price_recovery_read_seconds=60,
                ozon_price_recovery_batch_size=3,
                ozon_price_recovery_timeout_seconds=1,
                ozon_price_recovery_budget_seconds=15,
                ozon_price_recovery_concurrency=2,
            )
        )
        self.enterContext(patch.object(scheduling, "_now", self.clock))
        self.enterContext(patch.object(async_scheduling, "monotonic", return_value=0))
        self.enterContext(patch.object(container, "datetime")).now.side_effect = lambda tz: self.now
        self.credentials = self.enterContext(
            patch.object(
                container, "get_order_credentials", side_effect=lambda store: OzonCredentials(store, "fake")
            )
        )
        self.enterContext(patch.object(container, "ozon_promotions_service", return_value=AsyncMock()))
        self.reads = []
        self.paths = []
        self.price = "1000"
        self.reply = None
        self.number = 0
        http = await self.enterAsyncContext(httpx.AsyncClient(transport=httpx.MockTransport(self.response)))
        self.resources = SimpleNamespace(
            database=self.database,
            http=AsyncHttp(http),
            jobs=AsyncJobRepository(self.database),
            prices=AsyncMock(),
            commissions=AsyncMock(),
            ozon_list_cache=SimpleNamespace(full_enabled=True),
        )

    async def asyncTearDown(self):
        self.assertNotIn("/v1/product/import/prices", self.paths)

    def clock(self):
        return self.now

    async def response(self, request):
        self.paths.append(request.url.path)
        if request.url.path != OzonPriceSource.SELLER:
            raise AssertionError(request.url.path)
        store = request.headers["Client-Id"]
        (article,) = json.loads(request.content)["filter"]["offer_id"]
        self.reads.append((store, article, self.now))
        if self.reply:
            response = await self.reply(store, article)
            if response is not None:
                return response
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "product_id": 47,
                        "offer_id": article,
                        "price": {"price": self.price, "currency_code": "RUB"},
                    }
                ]
            },
        )

    async def seed(
        self, store="TRIS", article="A-17", *, age=901, since_read=None, conflict=False, price="1100"
    ):
        self.number += 1
        sent = self.now - timedelta(seconds=age)
        updated = self.now - timedelta(seconds=since_read) if since_read is not None else sent
        operation = OzonPriceChangeOperation.model_validate(
            {
                "id": UUID(int=self.number, version=4),
                "user_id": 7,
                "user_name": "TEST-USER-81",
                "request": {
                    "store": store,
                    "article": article,
                    "target_field": "base_price",
                    "target_price": price,
                },
                "state": "uncertain",
                "created_at": sent,
                "updated_at": updated,
                "expires_at": sent + timedelta(seconds=180),
                "sent_at": sent,
                "price_sent_at": sent,
                "receipt": {
                    "result": [{"product_id": 47, "offer_id": article, "updated": True, "errors": []}]
                },
                "evidence": {
                    "identity": {"id": 47, "offer_id": article},
                    "prices": {
                        "product_id": 47,
                        "offer_id": article,
                        "price": {"price": "1000", "currency_code": "RUB"},
                    },
                    "promotions": {"product_id": 47, "complete": True, "checked_at": sent, "items": []},
                    "received_at": sent,
                },
                "plan": {
                    "price": price,
                    "previous_price": "1000",
                    "old_price": "1500",
                    "min_price": "500",
                    "currency": "RUB",
                    "prediction": {"base_price": price},
                    "impacts": [],
                },
            }
        )
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                OPERATIONS.insert().values(
                    id=str(operation.id),
                    store_slug=store,
                    article=article,
                    user_id=7,
                    state=operation.state,
                    created_at=sent.isoformat(),
                    sent_at=sent.isoformat(),
                    payload=operation.model_dump_json(),
                )
            )
            await connection.execute(
                OWNERS.insert().values(
                    store_slug=store,
                    article=article,
                    operation_id=str(operation.id),
                )
            )
            if conflict:
                await connection.execute(
                    LEGACY.insert().values(
                        store_slug=store,
                        article=article,
                        operation_id=str(uuid4()),
                    )
                )
        return operation

    def job(self):
        jobs = [job for job in worker._jobs_for_mode(worker.JobMode.WITHOUT_BACKUP) if job.name == JOB]
        self.assertEqual(len(jobs), 1, "Отдельная задача восстановления должна запускаться без загрузки цен")
        return jobs[0]

    async def run_pass(self):
        return await self.job().callback(self.resources)

    async def assert_state(self, operation, state):
        reloaded = await self.repository.get(operation.id)
        self.assertEqual(reloaded.state, state)
        self.assertEqual(reloaded.sent_at, operation.sent_at)
        self.assertEqual(reloaded.receipt, operation.receipt)
        async with self.database.transaction() as connection:
            owner = await connection.scalar(
                select(OWNERS.c.operation_id).where(
                    OWNERS.c.store_slug == operation.request.store,
                    OWNERS.c.article == operation.request.article,
                )
            )
        self.assertEqual(owner, str(operation.id) if state == "uncertain" else None)

    def key(self, operation):
        return OZON_PRICE_CHANGES.lock_prefix + operation.request.store + ":" + operation.request.article

    # Тест-кейс: Первое и последующие срабатывания без готового каталога.
    # allureid: f50102aa-81ef-4a05-b289-8cbec71af411
    async def test_schedule(self):
        """Тест-кейс: Обычный worker без часового обновления цен.
        Ожидается один проход при запуске и затем через 30 секунд.
        """
        # Given
        first = await self.seed()
        second = await self.seed(article="A-18", age=899, since_read=2)
        started = self.now
        # When
        job = self.job()
        # Then
        self.assertIsInstance(job, scheduling.AsyncBackgroundJob)
        self.assertIsNone(job.ready_event)
        self.assertEqual(job.startup_delay_seconds, 0)
        self.assertEqual(job.name, JOBS.ozon_price_recovery.name)
        self.assertEqual(sum(j.name == JOB for j in background.scheduled_jobs(asyncio.Event())), 1)
        self.assertEqual(sum(j.name == JOB for j in worker._jobs_for_mode(worker.JobMode.ALL)), 1)
        definitions = [j for j in catalog.job_definitions() if j.name == JOB]
        self.assertEqual(definitions, [catalog.from_metadata(JOBS.ozon_price_recovery, True)])
        self.assertFalse(definitions[0].manual_run)
        self.assertEqual(schedule_for(JOB).interval_seconds, 30)
        for offset in (0, 1, 29, 30, 60):
            self.now = started + timedelta(seconds=offset)
            next_run = await async_scheduling.run_scheduled_step(job, self.resources)
            self.assertEqual((next_run - started).total_seconds(), (offset // 30 + 1) * 30)
            await self.assert_state(first, CLOSED)
            await self.assert_state(second, CLOSED if offset >= 30 else "uncertain")
        async with self.database.transaction() as connection:
            times = await connection.scalars(
                select(RUNS.c.started_at).where(RUNS.c.name == JOB).order_by(RUNS.c.started_at)
            )
        self.assertEqual([(datetime.fromisoformat(t) - started).total_seconds() for t in times], [0, 30, 60])

        delayed = await self.seed(article="A-19")
        await self.resources.jobs.defer(JOB, self.now + timedelta(hours=2), self.now)
        restarted_at = self.now

        def elapsed():
            if self.now == restarted_at:
                self.now += timedelta(seconds=7)
                return 0
            return 7

        with patch.object(async_scheduling, "monotonic", side_effect=elapsed):
            planned = await async_scheduling.run_scheduled_step(self.job(), self.resources)
        self.assertEqual(planned, restarted_at + timedelta(seconds=30))
        await self.assert_state(delayed, CLOSED)
        self.now += timedelta(seconds=1)
        pending = await self.seed(article="A-20")
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                SETTINGS.insert().values(
                    name=JOB,
                    store_slug="TRIS",
                    marketplace="OZON",
                    enabled=0,
                    updated_at=self.now.isoformat(),
                )
            )
        first_worker, second_worker = self.job(), self.job()
        async with hold(JOB, self.database):
            with self.assertRaises(SyncJobBusyError):
                await async_scheduling.run_scheduled_step(first_worker, self.resources)
            await self.assert_state(pending, "uncertain")
        following = await async_scheduling.run_scheduled_step(first_worker, self.resources)
        self.assertEqual(following, self.now + timedelta(seconds=30))
        await self.assert_state(pending, CLOSED)
        self.now += timedelta(seconds=1)
        self.assertEqual(await async_scheduling.run_scheduled_step(second_worker, self.resources), following)
        async with self.database.transaction() as connection:
            times = await connection.scalars(select(RUNS.c.started_at).where(RUNS.c.name == JOB))
        self.assertEqual(len(times.all()), 5)

    # Тест-кейс: В отдельном процессе резервных копий нет проверки цен.
    # allureid: 83defc5a-344e-4586-8dc8-9b515c5c3901
    async def test_backup_only(self):
        """Тест-кейс: Старт worker с BACKUP_ONLY.
        Ожидается только резервное копирование при нетронутом резерве цены.
        """
        # Given
        operation = await self.seed()
        stop = asyncio.Event()
        scheduled = []

        async def record_jobs(job, *args):
            scheduled.append(job.name)
            self.now += timedelta(seconds=90)
            stop.set()

        # When
        with (
            patch.object(worker, "run_background_job", record_jobs),
            patch.object(worker, "_heartbeat", AsyncMock()),
        ):
            await worker._run_jobs(
                stop, self.directory / "heartbeat", self.resources, worker.JobMode.BACKUP_ONLY
            )
        # Then
        self.assertEqual(scheduled, [JOBS.database_backup.name])
        await self.assert_state(operation, "uncertain")
        self.assertFalse(self.paths)

    # Тест-кейс: GET личной истории в веб-процессе.
    # allureid: 1716cccb-86fe-4e1a-8577-d8f10175cb3e
    async def test_web_lifespan(self):
        """Тест-кейс: Lifespan приложения и собственная история.
        Ожидается неизменность старой отправки без открытия фоновых задач.
        """
        # Given
        operation = await self.seed()
        application = FastAPI()
        application.include_router(ozon_prices.router)

        @application.middleware("http")
        async def user(request: Request, call_next):
            request.state.user = SimpleNamespace(id=7)
            return await call_next(request)

        self.enterContext(patch.object(background, "_initialize_application"))
        self.enterContext(
            patch.object(background, "AsyncResources", return_value=nullcontext(self.resources))
        )
        self.enterContext(patch("app.stock.fbo_sync.reconcile_saved", AsyncMock()))
        self.enterContext(patch.object(ozon_prices, "authorize"))
        # When
        async with background.lifespan(application):
            for _ in range(3):
                self.now += timedelta(seconds=30)
                await asyncio.sleep(0)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=application), base_url="http://test"
            ) as client:
                response = await client.get(
                    OZON_PRICE_CHANGES.api, params={"store": "TRIS", "article": "A-17"}
                )
        # Then
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"][0]["state"], "uncertain")
        self.assertFalse(application.state.background_jobs)
        self.assertFalse(application.state.background_tasks)
        self.assertEqual(await self.repository.get(operation.id), operation)
        await self.assert_state(operation, "uncertain")
        self.assertFalse(self.paths)

    # Тест-кейс: Обход всех страниц при занятом первом товаре.
    # allureid: eeafb422-2811-4462-8491-7f4549452858
    async def test_all_stores(self):
        """Тест-кейс: Три порции просроченных резервов без реквизитов и каталога.
        Ожидается освобождение семи свободных и последующее закрытие восьмого.
        """
        # Given
        stores = ("GOGOL", "RIMILI", "ROCKKIDDO", "SOKOLOFF", "TOYKA", "TRIS", "TRUSTHOME", "TEST-NEW")
        first, *others = [await self.seed(store) for store in stores]
        self.credentials.side_effect = OzonCredentialsNotFoundError()
        async with self.database.transaction(write=True) as connection:
            for model in (StockItemRecord, SyncHealthRecord, MarketplaceStockRecord, FulfillmentStockRecord):
                await connection.run_sync(table_for(model).create)
            await connection.execute(
                table_for(StockItemRecord)
                .insert()
                .values(
                    store_slug="TOYKA",
                    article="A-17",
                    marketplace=Marketplace.OZON,
                    mp_updated_at=self.now.isoformat(),
                    name="Тест",
                    barcode="47",
                )
            )
            await connection.execute(
                table_for(SyncHealthRecord)
                .insert()
                .values(
                    store_slug="TOYKA",
                    marketplace=Marketplace.OZON,
                    scope=OZON_STOCK_SOURCE,
                    ok=1,
                    checked_at=self.now.isoformat(),
                )
            )
            await connection.execute(
                SETTINGS.insert().values(
                    name=JOBS.ozon_prices.name,
                    store_slug="RIMILI",
                    marketplace="OZON",
                    enabled=0,
                    updated_at=self.now.isoformat(),
                )
            )
        stock = OzonStockRepository(self.database)
        self.assertEqual(await stock.work_state("TOYKA", "A-17"), OzonProductWorkState.NO_STOCK)
        # When
        async with hold(self.key(first), self.database):
            await self.run_pass()
            await self.assert_state(first, "uncertain")
            for item in others:
                await self.assert_state(item, CLOSED)
        await self.run_pass()
        # Then
        await self.assert_state(first, CLOSED)
        self.credentials.assert_not_called()
        self.assertFalse(self.paths)

    # Тест-кейс: Медленный кабинет и ошибка соседа.
    # allureid: 9ccd66c9-52b8-47c6-8536-979a70d48d23
    async def test_isolated_stores(self):
        """Тест-кейс: Зависание, исключение и успешное чтение в разных магазинах.
        Ожидается обработка всех локальных закрытий до двух одновременных проверок.
        """
        # Given
        stores = ("TRIS", "GOGOL", "TOYKA")
        expired = [await self.seed(store) for store in stores]
        active = [await self.seed(store, "A-18", age=100) for store in stores]
        self.price = "1100"
        overlap = asyncio.Event()
        waiting = set()
        peak = 0
        all_closed = []

        async def barrier(store, article):
            nonlocal peak
            waiting.add(store)
            peak = max(peak, len(waiting))
            try:
                async with self.database.transaction() as connection:
                    states = await connection.scalars(
                        select(OPERATIONS.c.state).where(OPERATIONS.c.article == "A-17")
                    )
                    all_closed.append(list(states))
                if len(waiting) >= 2:
                    overlap.set()
                await overlap.wait()
                if store == "TRIS":
                    await asyncio.Event().wait()
                elif store == "GOGOL":
                    raise RuntimeError("unavailable")
            finally:
                waiting.remove(store)

        self.reply = barrier
        # When
        with patch.dict(vars(settings), ozon_price_recovery_timeout_seconds=3):
            async with asyncio.timeout(30):
                await self.run_pass()
        # Then
        self.assertCountEqual([row[0] for row in self.reads], stores)
        self.assertEqual(all_closed, [[CLOSED] * 3] * 3)
        self.assertEqual(peak, 2)
        self.assertFalse(waiting)
        for op in expired:
            await self.assert_state(op, CLOSED)
        for op in active:
            await self.assert_state(op, "succeeded" if op.request.store == "TOYKA" else "uncertain")
            self.assertFalse(await is_running(self.key(op), self.database))

        delayed = await self.seed("TRIS", "A-19", age=100)
        with patch.dict(
            vars(settings), ozon_price_recovery_timeout_seconds=30, ozon_price_recovery_budget_seconds=4
        ):
            with self.assertLogs(LOGGER, "WARNING") as logs:
                async with asyncio.timeout(15):
                    await self.run_pass()
        self.assertIn("budget_exhausted", str(logs.output))
        self.assertEqual(self.reads[-1][1], "A-19")
        self.assertFalse(waiting)
        await self.assert_state(delayed, "uncertain")
        self.assertFalse(await is_running(self.key(delayed), self.database))

    # Тест-кейс: Минутная пауза после фонового и ручного опросов.
    # allureid: 6fe1feb0-2ad9-4de5-af47-f93c8037d4b0
    async def test_read_spacing(self):
        """Тест-кейс: Сверка на 59-й и 60-й секундах до и после ручной проверки.
        Ожидается три адресных чтения при неизменном сроке отправки.
        """
        # Given
        start = datetime(2026, 12, 17, 10, tzinfo=UTC)
        self.now = start + timedelta(seconds=60)
        operation = await self.seed(age=60, since_read=0)
        # When
        for offset in (119, 120, 140, 180, 199, 200):
            self.now = start + timedelta(seconds=offset)
            if offset == 140:
                service = container.ozon_price_change_service(self.resources, "TRIS")
                view = await service.check(await self.repository.get(operation.id))
                self.assertEqual(view.verification_deadline_at, start + timedelta(seconds=900))
            else:
                if offset == 200:
                    self.price = "1100"
                await self.run_pass()
        # Then
        self.assertEqual([(t - start).total_seconds() for _, _, t in self.reads], [120, 140, 200])
        await self.assert_state(operation, "succeeded")

    # Тест-кейс: Пауза чтения по Retry-After.
    # allureid: 0fef3077-1c75-456b-9a2d-76dadbce9d4f
    async def test_rate_limit(self):
        """Тест-кейс: Ответ HTTP 429 с паузой 90 секунд.
        Ожидается сохранение ограничения в БД между проходами и своевременное локальное снятие.
        """
        # Given
        self.now = start = datetime(2026, 12, 17, 10, tzinfo=UTC)
        active = await self.seed(age=300)
        expired_soon = await self.seed(article="A-18", age=875, since_read=1)
        self.price = "1100"
        limits = OzonLimitsRepository(self.database, clock=self.clock)
        self.resources.http.limits = OzonLimitsService(limits, clock=self.clock)

        async def limited(store, article):
            if len(self.reads) == 1:
                return httpx.Response(429, headers={"Retry-After": "90"})

        self.reply = limited
        # When
        for offset in (0, 30, 60, 90, 120):
            self.now = start + timedelta(seconds=offset)
            async with asyncio.timeout(20):
                await self.run_pass()
            if offset <= 60:
                await self.assert_state(active, "uncertain")
                self.assertEqual(len(self.reads), 1)
            if offset >= 30:
                await self.assert_state(expired_soon, CLOSED)
            self.assertFalse(await is_running(self.key(active), self.database))
            if offset == 0:
                scopes = self.resources.http.limits.seller_scopes(
                    OZON_API.base_url + OzonPriceSource.SELLER, {"Client-Id": "TRIS"}
                )
                self.assertEqual(await limits.reserve_rate(scopes, start), 90)
        # Then
        self.assertEqual(len(self.reads), 2)
        self.assertGreaterEqual((self.reads[-1][2] - start).total_seconds(), 90)
        await self.assert_state(active, "succeeded")

    # Тест-кейс: Отказ хранилища при достижении границы.
    # allureid: 296f88f4-9388-4dc4-a8a1-4a5235f78650
    async def test_database_outage(self):
        """Тест-кейс: Сбой выборки на 900-й секунде и повтор через две минуты.
        Ожидается сигнал ошибки и однократное закрытие на первом исправном проходе.
        """
        # Given
        operation = await self.seed(age=899)
        self.credentials.side_effect = OzonCredentialsNotFoundError()
        self.now += timedelta(seconds=1)
        job = self.job()
        # When
        with patch.object(OzonPriceChangeRepository, "candidates", side_effect=ConnectionError("offline")):
            with self.assertLogs(LOGGER, "WARNING") as logs:
                failed = await job.callback(self.resources)
        self.assertTrue(failed.error)
        self.assertNotIn("closed_unconfirmed=1", str(logs.output))
        await self.assert_state(operation, "uncertain")
        self.now += timedelta(seconds=120)
        await self.run_pass()
        closed = await self.repository.get(operation.id)
        self.now += timedelta(seconds=30)
        await self.run_pass()
        # Then
        self.assertEqual(closed, await self.repository.get(operation.id))
        await self.assert_state(operation, CLOSED)
        self.assertFalse(self.paths)

    # Тест-кейс: Прерывание worker во время сетевого ожидания.
    # allureid: 46d3d2a1-2dce-458c-adec-a5e3262324d2
    async def test_cancel_and_restart(self):
        """Тест-кейс: Отмена незавершённой сверки и перезапуск после срока.
        Ожидается освобождение защит задачи и товара с последующим закрытием без сети.
        """
        # Given
        operation = await self.seed(age=100)
        entered, released = asyncio.Event(), asyncio.Event()

        async def delayed(store, article):
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                released.set()

        self.reply = delayed
        # When
        async with asyncio.timeout(20):
            current = asyncio.create_task(async_scheduling.run_scheduled_step(self.job(), self.resources))
            await entered.wait()
            current.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await current
        self.assertTrue(released.is_set())
        await self.assert_state(operation, "uncertain")
        for key in (self.key(operation), JOB):
            self.assertFalse(await is_running(key, self.database))
        probe = await asyncio.create_subprocess_exec(
            sys.executable,
            "-B",
            "-c",
            "from app.jobs.locks import acquire_file; from pathlib import Path; import sys; "
            "locks = [acquire_file(key, Path(sys.argv[1])) for key in sys.argv[2:]]",
            str(self.database.path),
            self.key(operation),
            JOB,
        )
        self.assertEqual(await probe.wait(), 0)
        self.reply = None
        await self.run_pass()
        self.assertEqual(len(self.reads), 1, "Отмена не разрешает повторное чтение в течение минуты")
        await self.assert_state(operation, "uncertain")
        self.now += timedelta(seconds=801)
        self.credentials.side_effect = OzonCredentialsNotFoundError()
        restarted = self.job()
        planned = await async_scheduling.run_scheduled_step(restarted, self.resources)
        if planned <= self.now:
            await async_scheduling.run_scheduled_step(restarted, self.resources)
        # Then
        await self.assert_state(operation, CLOSED)
        service = container.ozon_price_change_service(self.resources, "TRIS")
        self.assertEqual((await service.check(operation)).state, CLOSED)
        self.assertEqual(len(self.reads), 1)

    # Тест-кейс: Общая защита цен не мешает снятию просроченного резерва.
    # allureid: a02ee437-4ab6-4e8b-817e-ee931324ecbf
    async def test_store_lock(self):
        """Тест-кейс: Занята общая загрузка цен кабинета.
        Ожидается локальное закрытие перед адресной сверкой с сохранением чужой защиты.
        """
        # Given
        expired = await self.seed()
        active = await self.seed(article="A-18", age=100)
        store_lock = OZON_PRICES.lock_prefix + "TRIS"
        observed = []

        async def inspect(store, article):
            observed.append((await self.repository.get(expired.id)).state)

        self.reply = inspect
        # When
        async with hold(store_lock, self.database), asyncio.timeout(20):
            await self.run_pass()
            self.assertTrue(await is_running(store_lock, self.database))
        # Then
        self.assertEqual(observed, [CLOSED])
        await self.assert_state(expired, CLOSED)
        await self.assert_state(active, "uncertain")
        for key in (self.key(expired), self.key(active), store_lock):
            self.assertFalse(await is_running(key, self.database))

    async def summaries(self):
        with self.assertLogs(LOGGER, "INFO") as logs:
            await self.run_pass()
        result = {}
        for record in logs.records:
            if record.getMessage().startswith("ozon_price_recovery_summary "):
                store = record.log_tags.values[-1]
                self.assertNotIn(store, result)
                result[store] = dict(re.findall(r"(\w+)=(\d+)", record.getMessage()))
        return result

    # Тест-кейс: Счётчики и возраст просрочки отдельно по магазинам.
    # allureid: 15e69e1c-b293-4b86-a47b-0e4f1d861e17
    async def test_summary(self):
        """Тест-кейс: Совпадение, просрочка, занятый товар и конфликт резервов.
        Ожидается сводка оставшихся просрочек по каждому магазину и повтор после освобождения.
        """
        # Given
        self.now = datetime(2026, 12, 17, 12, tzinfo=UTC)
        self.price = "1100"
        verified = await self.seed(age=100)
        expired = await self.seed(article="A-18", age=1020)
        busy = await self.seed(article="A-19", age=945)
        other = await self.seed("GOGOL", age=930)
        conflict = await self.seed("GOGOL", "A-18", age=100, conflict=True)
        # When
        async with hold(self.key(busy), self.database):
            first = await self.summaries()
            await self.assert_state(busy, "uncertain")
            await self.assert_state(verified, "succeeded")
            await self.assert_state(expired, CLOSED)
            await self.assert_state(other, CLOSED)
        self.now += timedelta(seconds=30)
        second = await self.summaries()
        # Then
        keys = (
            "checked",
            "confirmed",
            "closed_unconfirmed",
            "busy",
            "conflicts",
            "overdue",
            "oldest_overdue_seconds",
        )
        self.assertEqual(set(first), {"TRIS", "GOGOL"})
        self.assertEqual([int(first["TRIS"][key]) for key in keys], [3, 1, 1, 1, 0, 1, 45])
        self.assertEqual([int(first["GOGOL"][key]) for key in keys], [2, 0, 1, 0, 1, 0, 0])
        self.assertEqual([int(second["TRIS"][key]) for key in keys], [1, 0, 1, 0, 0, 0, 0])
        self.assertEqual([int(second["GOGOL"][key]) for key in keys], [1, 0, 0, 0, 1, 0, 0])
        await self.assert_state(busy, CLOSED)
        await self.assert_state(conflict, "uncertain")

    # Тест-кейс: Исключение с чувствительными данными.
    # allureid: 06548114-457b-4a29-8463-d6d22117aa87
    async def test_safe_failure(self):
        """Тест-кейс: Вложенная ошибка чтения и спорная запись в другом магазине.
        Ожидается различимая диагностика без секретов, тела ответа и имени.
        """
        # Given
        failed = await self.seed("TRIS", "TEST-ART-44", age=100, price="1254.19")
        conflict = await self.seed("GOGOL", age=100, conflict=True)
        healthy = await self.seed("TOYKA")

        async def sensitive(store, article):
            try:
                raise RuntimeError("TEST-TOKEN-472 TEST-USER-81")
            except RuntimeError as error:
                raise httpx.HTTPStatusError(
                    "TEST-BODY-92",
                    request=httpx.Request("GET", "https://example.test"),
                    response=httpx.Response(502, text="TEST-BODY-92"),
                ) from error

        self.reply = sensitive
        # When
        with self.assertLogs("app", "INFO") as logs:
            await self.run_pass()
        # Then
        formatter = CompactFormatter(use_colors=False)
        rendered = "\n".join(formatter.format(record) for record in logs.records)
        self.assertIn("TRIS", rendered)
        self.assertIn("GOGOL", rendered)
        self.assertRegex(rendered, r"GOGOL.*conflict")
        self.assertRegex(rendered, r"TRIS.*failed=1")
        self.assertRegex(rendered, r"HTTPStatusError|read_failed|recovery_failed")
        self.assertNotRegex(rendered, r"TEST-TOKEN-472|TEST-USER-81|TEST-BODY-92")
        for record in logs.records:
            values = vars(record).get("log_tags")
            if values:
                for marker in (
                    str(failed.id),
                    "TEST-ART-44",
                    "1254.19",
                    "TEST-BODY-92",
                    "TEST-TOKEN-472",
                    "TEST-USER-81",
                ):
                    self.assertNotIn(marker, str(values))
        await self.assert_state(failed, "uncertain")
        await self.assert_state(conflict, "uncertain")
        await self.assert_state(healthy, CLOSED)

    # Тест-кейс: Формат сводки и каталог тегов.
    # allureid: df0ca54c-99a1-41a9-b166-4921288cbbb2
    async def test_tag_catalog(self):
        """Тест-кейс: Запись сводки и контрольного сообщения без тегов.
        Ожидается московское время, корректные поля и отдельная строка каталога на каждый тег.
        """
        # Given
        self.now = datetime(2026, 12, 17, 9, tzinfo=UTC)
        await self.seed()
        logfile = self.directory / "catalog.log"
        formatter = CompactFormatter(use_colors=False)
        # When
        with self.assertLogs(LOGGER, "INFO") as logs:
            await self.run_pass()
            logging.getLogger(LOGGER).info("control")
        handler = TagCatalogHandler(logfile)
        try:
            for record in logs.records:
                record.created = self.now.timestamp()
                handler.handle(record)
        finally:
            handler.close()
        # Then
        timestamp = "2026-12-17T12:00:00.000+03:00"
        prefix = f"{timestamp} | INFO | {LOGGER} | "
        summary, control = [formatter.format(record) for record in logs.records]
        self.assertEqual(control, prefix + "control")
        tags = ["ozon", "price_recovery", "TRIS"]
        self.assertTrue(summary.startswith(prefix + json.dumps(tags) + " | ozon_price_recovery_summary "))
        self.assertEqual(
            [json.loads(line) for line in logfile.read_text("utf8").splitlines()],
            [{"timestamp": timestamp, "tag": tag} for tag in tags],
        )
