import asyncio
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, call, patch

from sqlalchemy import select

from app.application.integration_views import schedule_for
from app.application.ozon_procurement import ProcurementService
from app.config import settings
from app.core.constants import JOBS, TIME, JobStatus, ProcurementAdReason, ProcurementIssue
from app.dto.ozon_economics import OzonCatalogProduct
from app.dto.ozon_margin import OzonMarginDay, OzonMarginInputs
from app.dto.ozon_procurement import (
    ProcurementAd,
    ProcurementDestination,
    ProcurementError,
    ProcurementItem,
    ProcurementResult,
)
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.async_job_repository import RUNS, SCHEDULES, SETTINGS, STATES, AsyncJobRepository
from app.infrastructure.orm import OrmBase
from app.integrations.ozon_procurement_sheet import OzonProcurementSheet
from app.jobs import ozon, ozon_price_recovery
from app.jobs.async_scheduling import run_scheduled_step
from app.jobs.locks import SyncJobBusyError
from app.jobs.scheduling import AsyncBackgroundJob
from tests.infrastructure import test_ozon_procurement_repository as fixtures
from tests.integrations import test_ozon_procurement_sheet as sheets

OLD = date(2026, 12, 15)
CURRENT = date(2026, 12, 16)
BOUNDARY = datetime(2026, 12, 17, 5, tzinfo=TIME.moscow_timezone)
POLL = BOUNDARY + timedelta(seconds=35)
NEXT = BOUNDARY + timedelta(days=1)


def item(day, store, seller, buyout, article="A-1"):
    return ProcurementItem(
        product=OzonCatalogProduct(
            id=f"ozon:{store}:{article}",
            store_slug=store,
            store_name=store.upper(),
            article=article,
            barcode=None,
            name="Тест",
            image_url=None,
            mp_sku="1234",
            mp_product_id="7001",
        ),
        seller=Decimal(seller) if seller is not None else None,
        storefront=Decimal(400) if seller is not None else None,
        card=Decimal(380) if seller is not None else None,
        economics=OzonMarginDay(
            day=day,
            inputs=OzonMarginInputs(),
            buyout_percent=buyout,
            orders=5,
            expected_buyouts=4 if buyout is not None else None,
            margin=250 if buyout is not None else None,
            roi=62.5 if buyout is not None else None,
            margin_percent=25 if buyout is not None else None,
        ),
        has_margin_snapshot=buyout is not None,
    )


class ProcurementScheduleCase(IsolatedAsyncioTestCase):
    database_url = ""

    async def asyncSetUp(self):
        self.name = JOBS.ozon_procurement.name
        folder = self.enterContext(TemporaryDirectory())
        self.db = AsyncDatabase(url=self.database_url, path=Path(folder) / "job.sqlite")
        self.addAsyncCleanup(self.db.close)
        async with self.db.transaction(write=True) as db:
            await db.run_sync(OrmBase.metadata.create_all, tables=[STATES, SETTINGS, RUNS, SCHEDULES])
        self.jobs = AsyncJobRepository(self.db)
        self.resources = SimpleNamespace(database=self.db, jobs=self.jobs)
        self.now = datetime(2026, 12, 16, 5, tzinfo=TIME.moscow_timezone)
        self.enterContext(patch("app.jobs.scheduling._now", side_effect=lambda: self.now.astimezone(UTC)))
        self.enterContext(patch("app.jobs.ozon_procurement.local_now", side_effect=lambda: self.now))
        configured = settings.model_copy(
            update={
                "background_sync_enabled": True,
                "ozon_procurement_enabled": True,
                "ozon_procurement_document_id": sheets.DOC,
                "ozon_procurement_sheet_id": sheets.TARGET,
            }
        )
        self.enterContext(patch("app.jobs.catalog.settings", configured))
        self.google = sheets.SheetsEmulator()
        destination = ProcurementDestination(document_id=sheets.DOC, sheet_id=sheets.TARGET)
        self.adapter = OzonProcurementSheet(self.google, destination, self.google.publications)
        previous = sheets.ProcurementSheetTests.table(10, day=sheets.PREVIOUS)
        self.google.cells[sheets.TARGET][0] = list(previous.header)
        clock = self.enterContext(patch("app.integrations.ozon_procurement_sheet.datetime", wraps=datetime))
        clock.now.side_effect = lambda tz: self.now.astimezone(tz)
        self.now -= timedelta(days=1)
        await self.adapter.publish(previous)
        self.now += timedelta(days=1)
        self.google.writes = self.google.swaps = 0
        self.saved = self.google.snapshot()
        self.sheet = AsyncMock(wraps=self.adapter, spec=OzonProcurementSheet)
        self.source = AsyncMock()
        self.source.load.side_effect = self.load
        self.service = ProcurementService(self.source, self.sheet)
        self.enterContext(
            patch("app.jobs.ozon_procurement.ozon_procurement_service", return_value=self.service)
        )
        self.enterContext(patch("app.infrastructure.async_job_repository.diagnostic"))
        self.failure = None
        self.finish_at = None
        self.revision = 0

    def load(self, stores, day):
        if self.finish_at:
            self.now, self.finish_at = self.finish_at, None
        if isinstance(self.failure, Exception):
            raise self.failure
        daily = (day - OLD).days
        items = []
        for store, _, price, buyout in sheets.ACCOUNTS:
            if store not in stores:
                continue
            failure = self.failure if store == "tris" else None
            if failure == "economics":
                price = 500
            entry = item(
                day,
                store,
                None if failure == "prices" else price + daily * 100 + self.revision,
                None if failure == "economics" else buyout + daily * 10,
            )
            if failure in ("card", "both"):
                entry = replace(entry, card=None)
            if failure in ("storefront", "both"):
                entry = replace(entry, storefront=None)
            if failure in ("ads", "final"):
                entry = replace(
                    item(day, store, 1000, 80),
                    storefront=Decimal(800),
                    card=Decimal(750),
                    advertising=(
                        ProcurementAd(store=store, source="CPC", reason=ProcurementAdReason.PRELIMINARY),
                    )
                    if failure == "ads"
                    else (),
                )
            items.append(entry)
        return tuple(items)

    def tris(self):
        return next(r for r in self.google.cells[sheets.TARGET] if r[0] == "ТРИС")

    async def partial_attempts(self, count, reason="card"):
        self.failure = reason
        for number, delay in enumerate((60, 300, 900, 1800)[:count], 1):
            due = self.now + timedelta(seconds=delay)
            self.assertEqual(await self.step(), due)
            await self.saved_schedule(due, number)
            self.assertEqual((await self.row(STATES))["status"], "partial")
            self.now = due
        self.failure = None

    async def interrupted(self):
        with (
            patch.object(self.jobs, "_finished", side_effect=RuntimeError("crash")),
            self.assertRaisesRegex(RuntimeError, "crash"),
        ):
            await self.step()
        running = (await self.history())[-1]
        self.assertEqual(running["status"], "running")
        self.assertEqual((await self.row(SCHEDULES))["active_run_id"], running["id"])
        saved = self.google.snapshot()
        calls = self.source.load.await_count
        await self.restart()
        due = await self.step(self.now + timedelta(minutes=3))
        self.assertEqual(self.source.load.await_count, calls)
        self.assertEqual(self.google.snapshot(), saved)
        latest = (await self.history())[-1]
        self.assertEqual(latest["id"], running["id"])
        self.assertEqual(latest["status"], (await self.row(STATES))["status"])
        return due

    async def check_success_time(self, at):
        self.assertEqual((await self.row(STATES))["last_success_at"], at.astimezone(UTC).isoformat())

    async def cross_partial(self, attempt, reason, end):
        await self.previous_success()
        await self.partial_attempts(attempt - 1, reason)
        saved = self.google.snapshot()
        self.failure = reason
        self.finish_at = end
        self.assertEqual(await self.step(BOUNDARY - timedelta(seconds=5)), end)
        await self.saved_schedule(end)
        self.assertEqual(self.google.snapshot(), saved)
        await self.check_success_time(self.last_success)
        self.assertEqual(self.google.swaps, 1)
        latest = (await self.history())[-1]
        self.assertEqual(latest["status"], "partial")
        self.assertIn("tris", latest["error"])
        self.assertIn(OLD.isoformat(), latest["error"])

    async def step(self, now=None):
        if now is not None:
            self.now = now
        (job,) = (job for job in ozon.jobs() if job.name == self.name)
        return await run_scheduled_step(job, self.resources)

    async def history(self):
        async with self.db.transaction() as db:
            query = select(RUNS).where(RUNS.c.name == self.name).order_by(RUNS.c.started_at)
            return (await db.execute(query)).mappings().all()

    async def row(self, table):
        async with self.db.transaction() as db:
            return (await db.execute(select(table).where(table.c.name == self.name))).mappings().one()

    async def saved_schedule(self, due, attempt=0):
        schedule = await self.row(SCHEDULES)
        state = await self.row(STATES)
        self.assertIsNone(schedule["active_run_id"])
        self.assertEqual(schedule["attempt_number"], attempt)
        self.assertEqual(schedule["next_run_at"], due.astimezone(UTC).isoformat())
        self.assertEqual(state["next_run_at"], schedule["next_run_at"])

    async def previous_success(self):
        self.last_success = self.now - timedelta(days=1)
        await self.step(self.last_success)
        self.now += timedelta(days=1)
        self.sheet.reset_mock()
        self.assertEqual(
            (await self.row(STATES))["last_success_at"], self.last_success.astimezone(UTC).isoformat()
        )

    async def prepare_retry(self, attempt=2):
        await self.previous_success()
        self.failure = ProcurementError(ProcurementIssue.SOURCE)
        for _ in range(attempt - 1):
            self.now = (await self.step()).astimezone(TIME.moscow_timezone)
        await self.saved_schedule(self.now, attempt - 1)
        self.failure = None
        self.now = BOUNDARY - timedelta(seconds=5)
        self.sheet.reset_mock()
        self.source.reset_mock()

    async def finish_old(self, *, end=BOUNDARY + timedelta(seconds=5), error=None, due=None, attempt=0):
        started = self.now
        self.finish_at = end
        following = await self.step()
        state = await self.row(STATES)
        latest = (await self.history())[-1]
        stamp = end.astimezone(UTC).isoformat()
        self.assertEqual(latest["started_at"], started.astimezone(UTC).isoformat())
        self.assertEqual(latest["finished_at"], stamp)
        self.assertEqual(latest["status"], "error" if error else "success")
        self.assertEqual(latest["error"], error)
        self.assertEqual(state["error"], error)
        if error:
            self.assertEqual(state["last_success_at"], self.last_success.astimezone(UTC).isoformat())
            self.assertEqual(self.google.snapshot(), self.saved)
            self.assertEqual(self.google.writes, 0)
        else:
            self.assertEqual(state["last_success_at"], stamp)
            self.sheet.read.assert_awaited_once_with(OLD)
            self.assertTrue(await self.adapter.published(OLD))
        await self.saved_schedule(due or end, attempt)
        self.assertEqual(following, due or end)

    async def check_versions(self, *days):
        self.assertEqual(self.google.swaps, len(days))
        self.assertEqual([c.args[0].day for c in self.sheet.publish.await_args_list], list(days))
        self.assertTrue(await self.adapter.published(days[-1]))
        self.assertEqual([r["status"] for r in (await self.history())[-len(days) :]], ["success"] * len(days))

    async def restart(self):
        await self.db.close()
        self.db = AsyncDatabase(url=self.database_url, path=self.db.path)
        self.addAsyncCleanup(self.db.close)
        self.jobs = AsyncJobRepository(self.db)
        self.resources = SimpleNamespace(database=self.db, jobs=self.jobs)

    async def disable(self):
        async with self.db.transaction(write=True) as db:
            await db.execute(
                SETTINGS.insert().values(
                    name=self.name,
                    store_slug="",
                    marketplace="",
                    enabled=0,
                    updated_at=self.now.isoformat(),
                )
            )

    async def concurrent_step(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def publishing(table):
            entered.set()
            await release.wait()
            return await self.adapter.publish(table)

        with patch.object(self.sheet.publish, "side_effect", publishing):
            async with asyncio.TaskGroup() as group:
                group.create_task(self.step())
                await asyncio.wait_for(entered.wait(), 5)
                try:
                    with self.assertRaises(SyncJobBusyError):
                        await self.step()
                    self.assertEqual([r["status"] for r in await self.history()].count("running"), 1)
                finally:
                    release.set()


class ProcurementScheduleTests(ProcurementScheduleCase):
    # Тест-кейс: Время и дата
    # allureid: da97b4e3-455e-41fa-a535-bef407f437c7
    async def test_daily_boundary(self):
        """Тест-кейс: Время и дата.
        Ожидается один запуск за 31 декабря и следующее обновление в пять утра.
        """
        # Given
        self.now = datetime(2027, 1, 1, 3, tzinfo=TIME.moscow_timezone)
        due = self.now.replace(hour=5)
        # When
        first = await self.step()
        await self.saved_schedule(due)
        second = await self.step(due - timedelta(seconds=1))
        self.assertEqual(await self.history(), [])
        following = await self.step(due)
        # Then
        self.assertEqual((first, second), (due, due))
        self.sheet.read.assert_awaited_once_with(date(2026, 12, 31))
        await self.check_versions(date(2026, 12, 31))
        self.assertEqual(following, due + timedelta(days=1))
        self.assertEqual(len(await self.history()), 1)
        self.assertEqual(schedule_for(self.name).hours, (5,))

    # Тест-кейс: Восстановление
    # allureid: f225ed26-f7c5-473c-9afa-fa581cfd5841
    async def test_catch_up(self):
        """Тест-кейс: Восстановление.
        Ожидается восстановление пропущенной попытки без второй публикации при перезапуске.
        """
        # Given
        self.now = self.now.replace(minute=20)
        self.source.load.side_effect = None
        self.source.load.return_value = (item(OLD, "tris", 500, 80, "001"),)
        # When
        await self.step()
        await self.restart()
        following = await self.step(self.now + timedelta(minutes=5))
        # Then
        await self.check_versions(OLD)
        row = self.google.cells[sheets.TARGET][1]
        self.assertEqual((row[3], row[4], row[7]), ("001", 500, 80))
        self.assertEqual(following, self.now.replace(day=17, minute=0))
        self.assertEqual(len(await self.history()), 1)

        # Последний повтор до простоя не расходует попытки следующего дня.
        self.source.load.side_effect = self.load
        self.failure = "ads"
        for interrupted in (False, True):
            previous = self.now
            self.now = (previous + timedelta(days=1)).replace(minute=0)
            async with self.db.transaction(write=True) as db:
                await db.execute(
                    SCHEDULES.update()
                    .where(SCHEDULES.c.name == self.name)
                    .values(
                        attempt_number=4, next_run_at=previous.isoformat(), updated_at=previous.isoformat()
                    )
                )
            if interrupted:
                schedule = await self.jobs.ensure(self.name, previous, previous)
                await self.jobs.begin(schedule, previous)
                self.assertEqual(await self.step(), self.now)
                self.assertEqual((await self.history())[-1]["status"], "error")
            self.assertEqual(await self.step(), self.now + timedelta(minutes=1))
            self.sheet.read.assert_awaited_with(self.now.date() - timedelta(days=1))
            self.assertEqual((await self.history())[-1]["status"], "partial")
            self.assertEqual(self.tris()[8:11], ["—"] * 3)

        # К утру 20 декабря повтор 18 декабря устарел, а срок 19 декабря уже наступил.
        self.now = self.now.replace(day=20, hour=4, minute=59, second=55)
        self.assertEqual(await self.step(), self.now + timedelta(seconds=60))
        self.sheet.read.assert_awaited_with(date(2026, 12, 18))
        await self.saved_schedule(self.now + timedelta(seconds=60), 1)

    # Тест-кейс: Конкурентный старт
    # allureid: bbeea450-e743-4004-b705-2325be9eb43e
    async def test_concurrency(self):
        """Тест-кейс: Конкурентный старт.
        Ожидается одна попытка для двух конкурирующих обработчиков.
        """
        # Given
        self.assertEqual(await self.history(), [])
        # When
        await self.concurrent_step()
        # Then
        self.assertEqual(len(await self.history()), 1)
        self.sheet.read.assert_awaited_once()
        await self.check_versions(OLD)

    # Тест-кейс: Сверка не завершена
    # allureid: 02ef872d-a73d-4516-9478-e51bb189c001
    async def test_delayed_advertising(self):
        """Тест-кейс: Сверка не завершена.
        Ожидается одна публикация, пять частичных итогов и сохранение последнего успеха.
        """
        # Given
        await self.previous_success()
        # When
        await self.partial_attempts(4, "ads")
        self.failure = "ads"
        regular = await self.step()
        await self.step(self.now + timedelta(minutes=10))
        # Then
        self.assertEqual(regular, BOUNDARY)
        await self.saved_schedule(BOUNDARY)
        self.assertEqual(self.tris()[4:12], [1000, 800, 750, 80, "—", "—", "—", 20])
        self.assertEqual(self.google.swaps, 1)
        self.sheet.publish.assert_awaited_once()
        history = (await self.history())[1:]
        self.assertEqual([r["status"] for r in history], ["partial"] * 5)
        for record in history:
            for detail in ("CPC", "tris", OLD.isoformat()):
                self.assertIn(detail, record["error"])
        await self.check_success_time(self.last_success)

    # Тест-кейс: Задача отключена
    # allureid: 1ab4e548-0821-4807-8d60-3e9005f5ae00
    async def test_disabled(self):
        """Тест-кейс: Задача отключена.
        Ожидается пропуск отключённого задания без обращения к таблице.
        """
        # Given
        await self.disable()
        # When
        following = await self.step()
        # Then
        self.assertEqual(following, self.now + timedelta(days=1))
        self.assertEqual(await self.history(), [])
        self.assertEqual(JOBS.ozon_procurement.marketplaces, ())
        self.sheet.read.assert_not_awaited()
        self.sheet.publish.assert_not_awaited()

    # Тест-кейс: Успех ровно в 05:00
    # allureid: 9c627430-7f1c-4161-ac63-cd32c3d7bf7a
    async def test_success_on_boundary(self):
        """Тест-кейс: Успех ровно в 05:00.
        Ожидается немедленный запуск новой даты после последней обычной попытки.
        """
        # Given
        await self.prepare_retry(4)
        # When
        await self.finish_old(end=BOUNDARY)
        following = await self.step(BOUNDARY + timedelta(seconds=1))
        await self.step()
        # Then
        self.assertEqual(following, NEXT)
        await self.check_versions(OLD, CURRENT)
        self.assertEqual(len(await self.history()), 6)

    # Тест-кейс: Успех после 05:00
    # allureid: 1e33bf46-f286-452e-9f80-33a1c10e1a5b
    async def test_success_after_boundary(self):
        """Тест-кейс: Успех после 05:00.
        Ожидается по одной версии на каждую дату со своими ценами и выкупом всех семи кабинетов.
        """
        # Given
        await self.prepare_retry()
        # When
        await self.finish_old()
        first = self.google.snapshot()
        self.assertEqual(await self.step(POLL), NEXT)
        second = self.google.snapshot()
        await self.step()
        # Then
        await self.check_versions(OLD, CURRENT)
        self.assertEqual(len(await self.history()), 4)
        for snapshot, extra_price, extra_buyout in ((first, 0, 0), (second, 100, 10)):
            self.assertCountEqual(
                [(r[0], r[3], r[4], r[7]) for r in snapshot.rows[1:] if r[0]],
                [
                    (account, "A-1", price + extra_price, buyout + extra_buyout)
                    for _, account, price, buyout in sheets.ACCOUNTS
                ],
            )

    # Тест-кейс: Дата закреплена до обращения к сервису
    # allureid: 2a8239e3-f0a2-4903-82eb-c7077c024318
    async def test_date_fixed_at_begin(self):
        """Тест-кейс: Дата закреплена до обращения к сервису.
        Ожидается одинаковая дата маркера, чтения источников и записи при смене срока после старта.
        """
        # Given
        await self.prepare_retry()
        begin = self.jobs.begin

        async def change_time(schedule, now):
            run_id = await begin(schedule, now)
            self.now = BOUNDARY + timedelta(seconds=1)
            return run_id

        # When
        with patch.object(self.jobs, "begin", change_time):
            await self.finish_old()
        await self.step(POLL)
        # Then
        self.assertEqual(self.sheet.read.await_args_list, [call(OLD), call(CURRENT)])
        self.assertEqual([c.args[1] for c in self.source.load.await_args_list], [OLD, CURRENT])
        await self.check_versions(OLD, CURRENT)

    # Тест-кейс: Ошибка до исчерпания повторов
    # allureid: 3850b57b-c2bd-48cd-9a16-9febe61936c9
    async def test_error_on_boundary(self):
        """Тест-кейс: Ошибка до исчерпания повторов.
        Ожидается первая пауза нового дня в 60 секунд без переноса старой задержки.
        """
        # Given
        await self.prepare_retry()
        self.failure = ProcurementError(ProcurementIssue.SOURCE)
        start = BOUNDARY + timedelta(seconds=5)
        due = start + timedelta(seconds=60)
        # When
        await self.finish_old(end=BOUNDARY, error="source_unavailable 2026-12-15")
        self.assertEqual(await self.step(start), due)
        await self.saved_schedule(due, 1)
        self.failure = None
        await self.step(due - timedelta(seconds=1))
        self.assertEqual(self.google.snapshot(), self.saved)
        await self.step(due)
        # Then
        self.assertEqual((await self.history())[-2]["error"], "source_unavailable 2026-12-16")
        self.assertEqual((await self.row(STATES))["last_success_at"], due.astimezone(UTC).isoformat())
        await self.check_versions(CURRENT)

    # Тест-кейс: Исчерпание попыток при потере источника
    # allureid: 1c690141-be65-4b96-b860-c5c933a55271
    async def test_missing_source_after_last_retry(self):
        """Тест-кейс: Исчерпание попыток при потере источника.
        Ожидается полный бюджет для новой даты независимо от пятой попытки старого срока.
        """
        # Given
        await self.cross_partial(5, "prices", BOUNDARY + timedelta(seconds=5))
        self.assertEqual(self.tris()[4:7], ["—"] * 3)
        self.assertIn("missing_prices", (await self.history())[-1]["error"])
        self.now = POLL
        # When
        await self.partial_attempts(4, "economics")
        self.assertEqual(self.tris()[4:8], [600, 400, 380, "—"])
        for record in (await self.history())[-4:]:
            self.assertIn("missing_economics", record["error"])
            self.assertIn(CURRENT.isoformat(), record["error"])
        await self.check_success_time(self.last_success)
        success = self.now
        await self.step()
        await self.step(BOUNDARY + timedelta(hours=1))
        # Then
        self.assertEqual(len(await self.history()), 11)
        self.assertEqual((await self.history())[-1]["status"], "success")
        self.assertEqual(self.tris()[4:8], [600, 400, 380, 84])
        self.assertEqual(self.google.swaps, 3)
        await self.check_success_time(success)
        await self.saved_schedule(NEXT)

    # Тест-кейс: Исключение на границе
    # allureid: 7f062656-ea74-4f2c-a8d9-bb82102c24cb
    async def test_exception_after_boundary(self):
        """Тест-кейс: Исключение на границе.
        Ожидается сохранённая ошибка обработчика и один успешный запуск за новый день.
        """
        # Given
        await self.prepare_retry()

        async def fail(day, **kwargs):
            self.now, self.finish_at = self.finish_at, None
            raise RuntimeError(f"failure {day} SECRET-ARTICLE")

        # When
        with (
            patch.object(self.service, "run", fail),
            self.assertLogs("app.jobs.async_scheduling", "ERROR") as logged,
        ):
            await self.finish_old(error="RuntimeError: 2026-12-15 RuntimeError")
        self.assertNotIn("SECRET-ARTICLE", str(logged.output))
        await self.step(POLL)
        # Then
        await self.check_versions(CURRENT)
        self.assertEqual(len(await self.history()), 4)

    # Тест-кейс: Незакрытая реклама на границе
    # allureid: 44ad51c0-4d23-400e-b944-efa22e6565b5
    async def test_pending_on_boundary(self):
        """Тест-кейс: Незакрытая реклама на границе.
        Ожидается сброс старой паузы и независимое дополнение за новую дату.
        """
        # Given
        await self.cross_partial(4, "ads", BOUNDARY)
        self.assertIn("CPC", (await self.history())[-1]["error"])
        due = POLL + timedelta(seconds=60)
        # When
        self.assertEqual(await self.step(POLL), due)
        await self.saved_schedule(due, 1)
        latest = (await self.history())[-1]
        self.assertEqual(latest["status"], "partial")
        self.assertIn("CPC", latest["error"])
        self.assertIn(CURRENT.isoformat(), latest["error"])
        self.assertEqual(self.tris()[8:11], ["—"] * 3)
        await self.check_success_time(self.last_success)
        self.failure = "final"
        await self.step(due)
        await self.step(BOUNDARY + timedelta(hours=1))
        # Then
        self.assertEqual(self.google.swaps, 3)
        self.assertEqual(self.tris()[8:11], [250, 62.5, 25])
        self.assertEqual(len(await self.history()), 7)
        await self.check_success_time(due)
        await self.saved_schedule(NEXT)

    # Тест-кейс: Завершение до границы
    # allureid: 8332d121-7af3-4e12-99ab-3fcbca4cc12e
    async def test_success_before_boundary(self):
        """Тест-кейс: Завершение до границы.
        Ожидается ожидание до 05:00 и один новый запуск точно в срок.
        """
        # Given
        await self.prepare_retry()
        # When
        with patch("app.jobs.ozon_procurement.local_now", return_value=BOUNDARY):
            await self.finish_old(end=BOUNDARY - timedelta(seconds=1), due=BOUNDARY)
        self.assertEqual(await self.step(), BOUNDARY)
        self.assertEqual(len(await self.history()), 3)
        following = await self.step(BOUNDARY)
        # Then
        self.assertEqual(following, NEXT)
        await self.check_versions(OLD, CURRENT)

    # Тест-кейс: Пауза пересекает 05:00
    # allureid: 07f491b2-7abc-456a-8318-c6b046a4a5a7
    async def test_delay_crosses_boundary(self):
        """Тест-кейс: Пауза пересекает 05:00.
        Ожидается обычная задержка до смены срока и новый отчёт на границе.
        """
        # Given
        await self.prepare_retry()
        self.failure = ProcurementError(ProcurementIssue.SOURCE)
        end = BOUNDARY - timedelta(seconds=1)
        due = end + timedelta(seconds=300)
        # When
        await self.finish_old(end=end, error="source_unavailable 2026-12-15", due=due, attempt=2)
        self.failure = None
        self.assertEqual(await self.step(), due)
        self.assertEqual(await self.step(BOUNDARY), NEXT)
        await self.step(due)
        # Then
        await self.check_versions(CURRENT)
        self.assertEqual(len(await self.history()), 4)

    # Тест-кейс: Полночь внутри срока
    # allureid: 3ac0e92c-8c8b-4624-9c5a-345428883328
    async def test_midnight(self):
        """Тест-кейс: Полночь внутри срока.
        Ожидается сохранение номера и даты при переходе через полночь.
        """
        # Given
        await self.prepare_retry()
        self.failure = ProcurementError(ProcurementIssue.SOURCE)
        self.now -= timedelta(hours=5)
        end = BOUNDARY.replace(hour=0, second=5)
        due = end + timedelta(minutes=5)
        # When
        await self.finish_old(end=end, error="source_unavailable 2026-12-15", due=due, attempt=2)
        self.failure = None
        self.assertEqual(await self.step(due - timedelta(seconds=1)), due)
        self.assertEqual(await self.step(due), BOUNDARY)
        # Then
        await self.check_versions(OLD)
        self.assertEqual(self.sheet.read.await_args_list, [call(OLD), call(OLD)])

    # Тест-кейс: Перезапуск после перехода
    # allureid: fbc65713-10a0-48ff-adfb-53de0cf4df97
    async def test_restart_after_boundary(self):
        """Тест-кейс: Перезапуск после перехода.
        Ожидается один выпуск новой даты без прерывания или дубля при перезапуске.
        """
        # Given
        await self.prepare_retry()
        await self.finish_old()
        # When
        await self.restart()
        await self.saved_schedule(self.now)
        self.assertEqual((await self.history())[-1]["status"], "success")
        self.assertEqual(await self.step(POLL), NEXT)
        await self.restart()
        self.assertEqual(await self.step(BOUNDARY + timedelta(minutes=1)), NEXT)
        # Then
        await self.check_versions(OLD, CURRENT)
        self.assertEqual(len(await self.history()), 4)

    # Тест-кейс: Отключение между опросами
    # allureid: 3e78bbce-61da-4d32-9cb5-9aada6c1af8d
    async def test_disabled_after_boundary(self):
        """Тест-кейс: Отключение между опросами.
        Ожидается сохранение прежней версии без обращения к листу за новую дату.
        """
        # Given
        await self.prepare_retry()
        await self.finish_old()
        last_success = self.now
        saved = self.google.snapshot()
        # When
        self.now = BOUNDARY + timedelta(seconds=10)
        await self.disable()
        await self.step(POLL)
        await self.step(BOUNDARY + timedelta(minutes=1))
        # Then
        await self.saved_schedule(NEXT)
        self.assertEqual(
            (await self.row(STATES))["last_success_at"], last_success.astimezone(UTC).isoformat()
        )
        self.sheet.read.assert_awaited_once_with(OLD)
        self.assertEqual(self.google.snapshot(), saved)
        self.assertEqual(len(await self.history()), 3)

    # Тест-кейс: Конкуренция после перехода
    # allureid: 9710226c-c5dc-45cf-ab65-5438335ddf8e
    async def test_concurrent_after_boundary(self):
        """Тест-кейс: Конкуренция после перехода.
        Ожидается одна активная попытка за новую дату и одна замена.
        """
        # Given
        await self.prepare_retry()
        await self.finish_old()
        self.now = POLL
        # When
        await self.concurrent_step()
        await self.step()
        # Then
        await self.saved_schedule(NEXT)
        await self.check_versions(OLD, CURRENT)
        self.assertEqual(len(await self.history()), 4)

    # Тест-кейс: Маркер актуальной даты
    # allureid: 84e602d7-f97e-41a8-844d-d0ad5ffb0319
    async def test_existing_version_after_boundary(self):
        """Тест-кейс: Маркер актуальной даты.
        Ожидается подтверждение существующей версии без записи.
        """
        # Given
        await self.prepare_retry()
        await self.finish_old()
        published_at = self.now = BOUNDARY + timedelta(seconds=20)
        await self.adapter.publish(
            replace(
                sheets.ProcurementSheetTests.table(day=CURRENT), expected=await self.adapter.read(CURRENT)
            )
        )
        saved, writes = self.google.snapshot(), self.google.writes
        # When
        following = await self.step(POLL)
        # Then
        self.assertEqual(following, NEXT)
        self.assertEqual(self.sheet.read.await_args_list, [call(OLD), call(CURRENT)])
        self.assertEqual((await self.history())[-1]["status"], "success")
        await self.check_success_time(published_at)
        self.assertEqual((self.google.snapshot(), self.google.writes), (saved, writes))

    # Тест-кейс: Защита более свежей версии
    # allureid: c6456186-3181-4458-99f8-a5e00eb7eb0a
    async def test_newer_version_after_boundary(self):
        """Тест-кейс: Защита более свежей версии.
        Ожидается ошибка попытки записать отчёт поверх более свежей версии.
        """
        # Given
        await self.prepare_retry()
        await self.finish_old()
        last_success = self.now
        await self.adapter.publish(
            replace(
                sheets.ProcurementSheetTests.table(day=BOUNDARY.date()),
                expected=await self.adapter.read(BOUNDARY.date()),
            )
        )
        saved, writes = self.google.snapshot(), self.google.writes
        # When
        following = await self.step(POLL)
        # Then
        self.assertEqual(following, POLL + timedelta(minutes=1))
        self.assertEqual((await self.history())[-1]["error"], "newer_version_exists 2026-12-16")
        self.assertEqual(
            (await self.row(STATES))["last_success_at"], last_success.astimezone(UTC).isoformat()
        )
        self.assertEqual((self.google.snapshot(), self.google.writes), (saved, writes))

    # Тест-кейс: Несколько пропущенных сроков
    # allureid: 22af5608-c6c1-44fd-b48b-b9689f7e1dac
    async def test_multiple_missed_windows(self):
        """Тест-кейс: Несколько пропущенных сроков.
        Ожидается публикация последнего дня с первого опроса после долгого простоя.
        """
        # Given
        await self.prepare_retry()
        self.failure = ProcurementError(ProcurementIssue.SOURCE)
        await self.finish_old(end=BOUNDARY.replace(day=19, second=5), error="source_unavailable 2026-12-15")
        self.failure = None
        await self.restart()
        # When
        following = await self.step(BOUNDARY.replace(day=20, hour=6))
        await self.check_versions(date(2026, 12, 19))
        await self.step()
        # Then
        self.assertEqual(following, BOUNDARY.replace(day=21))
        self.assertEqual(len(await self.history()), 4)
        self.assertEqual(self.google.swaps, 1)

    # Тест-кейс: Атомарность завершения
    # allureid: 38bed00b-64ca-42dd-b855-8b021a94f371
    async def test_finish_rollback(self):
        """Тест-кейс: Атомарность завершения.
        Ожидается откат расписания, истории и состояния при отказе в транзакции завершения.
        """
        # Given
        await self.prepare_retry()
        original = self.service.run
        self.failure = ProcurementError(ProcurementIssue.SOURCE)
        self.finish_at = BOUNDARY + timedelta(seconds=5)
        started = []

        async def record_start(day, **kwargs):
            started.extend([await self.row(SCHEDULES), await self.row(STATES), await self.history()])
            return await original(day, **kwargs)

        # When
        with (
            patch.object(self.service, "run", record_start),
            patch.object(self.jobs, "_finished", side_effect=RuntimeError("transaction aborted")),
            self.assertRaisesRegex(RuntimeError, "transaction aborted"),
        ):
            await self.step()
        await self.restart()
        # Then
        self.assertEqual([await self.row(SCHEDULES), await self.row(STATES), await self.history()], started)
        self.assertIsNotNone(started[0]["active_run_id"])
        self.assertEqual(started[0]["active_run_id"], started[2][-1]["id"])
        self.assertEqual(started[2][-1]["status"], "running")
        self.assertEqual(self.google.snapshot(), self.saved)

    # Тест-кейс: Задача без особого расписания
    # allureid: 74a08e3b-2088-4a18-ab33-ed9e1fc43f18
    async def test_job_without_window(self):
        """Тест-кейс: Задача без особого расписания.
        Ожидается обычная задержка в 300 секунд и штатный часовой интервал после успеха.
        """
        # Given
        self.name = "regular_test_job"
        self.now = BOUNDARY - timedelta(seconds=65)
        failure = SimpleNamespace(error="failed")

        async def callback(resources):
            if self.now == BOUNDARY - timedelta(seconds=5):
                self.now = BOUNDARY + timedelta(seconds=5)
            return failure if self.now <= POLL else ProcurementResult()

        job = AsyncBackgroundJob(self.name, callback, lambda: 3600, retry_delays=(60, 300, 900))
        self.now = (await run_scheduled_step(job, self.resources)).astimezone(TIME.moscow_timezone)
        due = BOUNDARY + timedelta(minutes=5, seconds=5)
        # When
        self.assertEqual(await run_scheduled_step(job, self.resources), due)
        await self.saved_schedule(due, 2)
        self.now = POLL
        self.assertEqual(await run_scheduled_step(job, self.resources), due)
        self.now = due
        following = await run_scheduled_step(job, self.resources)
        # Then
        self.assertEqual(following, due + timedelta(hours=1))
        await self.saved_schedule(following)
        self.assertEqual([r["status"] for r in await self.history()], ["error", "error", "success"])

    # Тест-кейс: Перезапуск после полуночи до 05:00
    # allureid: 791797ff-5d0a-422a-965d-cf89299879b1
    async def test_restart_before_next_boundary(self):
        """Тест-кейс: Перезапуск после полуночи до 05:00.
        Ожидается восстановление текущего срока до 05:00 и один новый выпуск на границе.
        """
        # Given
        await self.prepare_retry()
        await self.finish_old()
        await self.restart()
        # When
        self.assertEqual(await self.step(NEXT - timedelta(seconds=10)), NEXT)
        await self.check_versions(OLD, CURRENT)
        self.assertEqual(await self.step(NEXT - timedelta(seconds=1)), NEXT)
        self.assertEqual(len(await self.history()), 4)
        following = await self.step(NEXT)
        # Then
        self.assertEqual(following, NEXT + timedelta(days=1))
        await self.check_versions(OLD, CURRENT, BOUNDARY.date())

    # Тест-кейс: Исчерпание повторов при отсутствии снимка
    # allureid: 5714a855-de10-462c-9983-d04729264010
    async def test_exhausted_missing_economics(self):
        """Тест-кейс: Исчерпание повторов при отсутствии снимка.
        Ожидается одна частичная публикация без исправления выданной цены при смене ревизии.
        """
        # Given
        await self.previous_success()
        self.failure = "economics"
        start = self.now
        # When
        for revision, minute in enumerate((0, 1, 6, 21, 51)):
            self.revision = revision
            due = start + timedelta(minutes=minute)
            if revision:
                self.assertEqual(await self.step(due - timedelta(seconds=1)), due)
                self.assertEqual(self.source.load.await_count, revision)
            following = await self.step(due)
            await self.saved_schedule(following, (revision + 1) % 5)
            self.assertEqual(self.source.load.await_count, revision + 1)
            self.assertEqual(self.tris()[4:12], [500, 400, 380, "—", "—", "—", "—", 20])
        self.failure = None
        await self.step(start + timedelta(hours=1))
        # Then
        self.assertEqual(following, BOUNDARY)
        await self.saved_schedule(BOUNDARY)
        history = (await self.history())[1:]
        self.assertEqual([r["status"] for r in history], ["partial"] * 5)
        for record in history:
            for detail in ("missing_economics", "tris", OLD.isoformat()):
                self.assertIn(detail, record["error"])
        await self.check_success_time(self.last_success)
        self.sheet.publish.assert_awaited_once()

    # Тест-кейс: Общий бюджет повторов при ожидании только M
    # allureid: 5a84507e-3e46-4fb4-98ba-308ee1003c35
    async def test_drr_retry_budget(self):
        """Тест-кейс: Общий бюджет повторов при ожидании только M.
        Ожидается одна частичная публикация и пять попыток до следующего слота.
        """
        # Given
        start = self.now = self.now.replace(day=28)
        await self.previous_success()
        self.google.swaps = 0

        def load(stores, day):
            return tuple(
                replace(entry, drr_issue=ProcurementIssue.PENDING)
                if entry.product.store_slug == "tris"
                else replace(entry, drr=Decimal(0))
                for entry in self.load(stores, day)
            )

        self.source.load.side_effect = load
        # When
        starts = [
            start + timedelta(minutes=m, seconds=s) for m, s in ((0, 0), (1, 10), (6, 20), (21, 30), (51, 40))
        ]
        boundary = start + timedelta(days=1)
        for i, current in enumerate(starts):
            self.failure = OSError("db") if i == 1 else None
            self.finish_at = current + timedelta(seconds=10)
            due = await self.step(current)
            self.assertEqual(due, starts[i + 1] if i < 4 else boundary)
            await self.saved_schedule(due, (i + 1) % 5)
            await self.check_success_time(self.last_success)
            if i == 0:
                saved = self.google.snapshot()
            if i == 1:
                await self.restart()
            else:
                summary = (await self.row(STATES))["error"]
                self.assertIn("products=1", summary)
                self.assertIn("advertising_pending 2026-12-27 tris M count=1", summary)
            self.assertEqual(self.google.snapshot(), saved)
            self.assertEqual(self.tris()[12], "—")
        # Then
        self.assertEqual(await self.step(boundary - timedelta(seconds=1)), boundary)
        self.assertEqual(self.google.swaps, 1)
        self.assertEqual(
            [r["status"] for r in (await self.history())[1:]],
            ["partial", "error", "partial", "partial", "partial"],
        )
        await self.step(boundary)
        await self.saved_schedule(boundary + timedelta(seconds=60), 1)
        self.assertEqual(self.google.marker["day"], "2026-12-28")

    # Тест-кейс: Перезапуск после первой записи
    # allureid: fdd4c311-8848-4ab3-a9d4-3a510b95bec1
    async def test_recover_partial(self):
        """Тест-кейс: Перезапуск после первой записи.
        Ожидается восстановление первой попытки без замены до появления G и M.
        """
        # Given
        await self.previous_success()
        self.failure = "card"

        def load(stores, day):
            items = []
            for entry in self.load(stores, day):
                if entry.product.store_slug == "toyka":
                    entry = replace(entry, card=None if self.failure else Decimal(350))
                if entry.product.store_slug == "tris" and self.failure:
                    entry = replace(entry, card=Decimal(380), drr_issue=ProcurementIssue.ORDERS)
                else:
                    entry = replace(entry, drr=Decimal(12))
                items.append(entry)
            return tuple(items)

        self.source.load.side_effect = load
        # When
        due = await self.interrupted()
        await self.saved_schedule(due, 1)
        self.assertEqual(self.google.swaps, 1)
        self.assertEqual(self.tris()[12], "—")
        summary = (await self.history())[-1]["error"]
        self.assertIn("gaps=2", summary)
        self.assertIn("recovered_partial 2026-12-15 tris M count=1", summary)
        self.assertIn("recovered_partial 2026-12-15 toyka G count=1", summary)
        self.assertEqual((await self.history())[-1]["status"], "partial")
        await self.check_success_time(self.last_success)
        self.failure = None
        await self.step(due)
        # Then
        self.assertEqual(self.google.swaps, 2)
        self.assertEqual(self.tris()[12], 12)
        self.assertEqual(next(row[6] for row in self.google.cells[sheets.TARGET] if row[0] == "TOYKA"), 350)
        self.assertEqual([r["status"] for r in (await self.history())[1:]], ["partial", "success"])
        await self.check_success_time(due)
        await self.saved_schedule(BOUNDARY)

    # Тест-кейс: Полная запись на последней попытке
    # allureid: 55d1672a-38a3-40d4-b96b-9460ae7c25eb
    async def test_recover_last_success(self):
        """Тест-кейс: Полная запись на последней попытке.
        Ожидается восстановление последнего полного успеха по времени версии, без шестого запуска.
        """
        # Given
        await self.previous_success()
        await self.partial_attempts(4)
        published_at = self.now
        # When
        due = await self.interrupted()
        await self.step(self.now + timedelta(hours=1))
        # Then
        self.assertEqual(due, BOUNDARY)
        await self.saved_schedule(BOUNDARY)
        self.assertEqual(self.google.swaps, 2)
        self.assertEqual(self.tris()[6], 380)
        self.assertEqual([r["status"] for r in (await self.history())[1:]], ["partial"] * 4 + ["success"])
        await self.check_success_time(published_at)

    # Тест-кейс: Частичная запись на последней попытке
    # allureid: 76706c47-819e-4b73-b609-467feb4da1ed
    async def test_recover_last_partial(self):
        """Тест-кейс: Частичная запись на последней попытке.
        Ожидается сохранение улучшения пятой попытки с исчерпанным бюджетом.
        """
        # Given
        await self.previous_success()
        await self.partial_attempts(4, "both")
        self.failure = "storefront"
        # When
        due = await self.interrupted()
        self.failure = None
        await self.step(self.now + timedelta(hours=1))
        # Then
        self.assertEqual(due, BOUNDARY)
        await self.saved_schedule(BOUNDARY)
        self.assertEqual(self.google.swaps, 2)
        self.assertEqual(self.tris()[5:7], ["—", 380])
        self.assertEqual(self.tris()[11], "—")
        self.assertEqual([r["status"] for r in (await self.history())[1:]], ["partial"] * 5)
        await self.check_success_time(self.last_success)

    # Тест-кейс: Параллельное дополнение
    # allureid: 9e4c55cf-d23d-4404-b5b2-ff2eb46c028c
    async def test_concurrent_completion(self):
        """Тест-кейс: Параллельное дополнение.
        Ожидается один владелец, одна завершённая дозагрузка и отсутствие дублей.
        """
        # Given
        await self.partial_attempts(1)
        partial = self.google.snapshot()
        # When
        await self.concurrent_step()
        await self.step()
        await self.step()
        # Then
        self.assertNotEqual(partial.markers, self.google.markers)
        self.assertEqual(self.google.swaps, 2)
        self.assertEqual(self.tris()[6], 380)
        self.assertEqual([r["status"] for r in await self.history()], ["partial", "success"])
        await self.saved_schedule(BOUNDARY)

    # Тест-кейс: Выключение перед повтором
    # allureid: 76d44e47-c53b-43ef-8c40-00f27ef3482e
    async def test_disabled_before_completion(self):
        """Тест-кейс: Выключение перед повтором.
        Ожидается сохранение частичного выпуска без обращений после выключения.
        """
        # Given
        await self.previous_success()
        await self.partial_attempts(1)
        saved = self.google.snapshot()
        self.sheet.reset_mock()
        # When
        await self.disable()
        await self.step()
        await self.step(self.now + timedelta(minutes=1))
        # Then
        self.assertEqual(self.google.snapshot(), saved)
        self.sheet.read.assert_not_awaited()
        self.sheet.publish.assert_not_awaited()
        self.assertEqual([r["status"] for r in await self.history()], ["success", "partial"])
        await self.check_success_time(self.last_success)
        await self.saved_schedule(BOUNDARY)

    # Тест-кейс: Просроченная дозагрузка
    # allureid: 6730f081-e6f7-4133-aff6-5b5a92824715
    async def test_expired_completion(self):
        """Тест-кейс: Просроченная дозагрузка.
        Ожидается новая дата с собственным бюджетом и составом данных.
        """
        # Given
        await self.partial_attempts(4)
        self.source.reset_mock()
        self.source.load.side_effect = lambda stores, day: tuple(
            replace(entry, card=None) if entry.product.store_slug == "tris" and day == CURRENT else entry
            for entry in self.load(stores, day)
        )
        # When
        await self.restart()
        due = await self.step(BOUNDARY)
        await self.step(due - timedelta(seconds=1))
        # Then
        self.assertEqual(due, BOUNDARY + timedelta(seconds=60))
        await self.saved_schedule(due, 1)
        self.assertEqual([c.args[1] for c in self.source.load.await_args_list], [CURRENT])
        self.assertEqual(self.sheet.publish.await_args.args[0].day, CURRENT)
        self.assertEqual(self.tris()[4:7], [604, 400, "—"])
        self.assertEqual(self.google.swaps, 2)
        self.assertEqual((await self.row(STATES))["status"], "partial")

    # Тест-кейс: Технические отказы до записи
    # allureid: 1c52a297-109e-4d36-8828-08dc6af0a340
    async def test_technical_failures(self):
        """Тест-кейс: Технические отказы до записи.
        Ожидается ровно четыре ошибки до первого выпуска и сохранение прежней версии.
        """
        # Given
        await self.previous_success()
        self.failure = OSError("database unavailable")
        start = self.now
        # When
        for number, (minute, following) in enumerate(((0, 1), (1, 6), (6, 21), (21, None)), 1):
            due = await self.step(start + timedelta(minutes=minute))
            self.assertEqual(due, start + timedelta(minutes=following) if following else BOUNDARY)
            await self.saved_schedule(due, number % 4)
        await self.step(start + timedelta(minutes=51))
        # Then
        self.assertEqual(self.google.snapshot(), self.saved)
        self.assertEqual([r["status"] for r in (await self.history())[1:]], ["error"] * 4)
        await self.check_success_time(self.last_success)

    # Тест-кейс: Смена причин и длительные попытки
    # allureid: b55e552b-9460-4157-a69e-37cef24f6b48
    async def test_mixed_failures(self):
        """Тест-кейс: Смена причин и длительные попытки.
        Ожидается общий бюджет попыток по разным причинам с паузами от завершения.
        """
        # Given
        await self.previous_success()
        start = self.now
        attempts = (
            (0, 0, OSError("db"), ""),
            (1, 10, "card", ""),
            (6, 20, None, "reject"),
            (21, 30, "card", ""),
            (51, 40, None, ""),
        )
        # When
        for number, (minute, second, failure, fault) in enumerate(attempts, 1):
            due = start + timedelta(minutes=minute, seconds=second)
            if number > 1:
                self.assertEqual(await self.step(due - timedelta(seconds=1)), due)
            self.failure = failure
            self.google.fault = fault
            self.finish_at = due + timedelta(seconds=10)
            following = await self.step(due)
            await self.saved_schedule(following, number % 5)
            if number < 5:
                await self.check_success_time(self.last_success)
            if number == 2:
                partial = self.google.snapshot()
            if number in (3, 4):
                self.assertEqual(self.google.snapshot(), partial)
        # Then
        self.assertEqual(following, BOUNDARY)
        self.assertEqual(
            [r["status"] for r in (await self.history())[1:]],
            ["error", "partial", "error", "partial", "success"],
        )
        await self.check_success_time(start + timedelta(minutes=51, seconds=50))
        self.assertEqual(self.tris()[6], 380)

    # Тест-кейс: Сбой последнего дополнения
    # allureid: 6bbe1c93-94bb-4f6d-8bc0-505e38524c1b
    async def test_rejected_completions(self):
        """Тест-кейс: Сбой последнего дополнения.
        Ожидается исчерпание расширенного бюджета после подтверждения частичного выпуска.
        """
        # Given
        await self.previous_success()
        await self.partial_attempts(1)
        partial = self.google.snapshot()
        self.google.fault = "reject"
        # When
        for number, delay in enumerate((300, 900, 1800, None), 2):
            due = await self.step()
            self.assertEqual(due, self.now + timedelta(seconds=delay) if delay else BOUNDARY)
            await self.saved_schedule(due, number % 5)
            if delay:
                self.now = due.astimezone(TIME.moscow_timezone)
        self.google.fault = ""
        await self.step(self.now + timedelta(minutes=10))
        # Then
        self.assertEqual([r["status"] for r in (await self.history())[1:]], ["partial"] + ["error"] * 4)
        self.assertEqual(self.google.snapshot(), partial)
        self.assertEqual((await self.row(STATES))["status"], "error")
        self.assertEqual(self.tris()[6], "—")
        await self.check_success_time(self.last_success)

        # При недоступной метке применяется бюджет ранее подтверждённого выпуска текущего срока.
        self.now = BOUNDARY
        await self.partial_attempts(1)
        self.google.fault = "offline"
        for delay in (300, 900, 1800):
            self.assertEqual(await self.step(), self.now + timedelta(seconds=delay))
            self.now += timedelta(seconds=delay)
        self.assertEqual(await self.step(), NEXT)
        await self.check_success_time(self.last_success)
        await self.saved_schedule(NEXT)

        # Лист подтвердился при следующем чтении, но попытка завершилась ошибкой источника.
        self.now = NEXT
        self.failure = "card"
        self.google.fault = "lost_offline"
        self.assertEqual(await self.step(), NEXT + timedelta(minutes=1))
        self.assertIn("publication_unconfirmed", (await self.row(STATES))["error"])
        saved = self.google.snapshot()
        self.now += timedelta(minutes=1)
        self.google.fault = ""
        self.failure = OSError("db")
        self.assertEqual(await self.step(), NEXT + timedelta(minutes=6))
        await self.restart()
        self.google.fault = "offline"
        for minute, delay in ((6, 900), (21, 1800)):
            self.now = NEXT + timedelta(minutes=minute)
            self.assertEqual(await self.step(), self.now + timedelta(seconds=delay))
        self.assertEqual(await self.step(NEXT + timedelta(minutes=51)), NEXT + timedelta(days=1))
        await self.saved_schedule(NEXT + timedelta(days=1))
        self.assertEqual([r["status"] for r in (await self.history())[-5:]], ["error"] * 5)
        self.assertEqual(self.google.snapshot(), saved)
        await self.check_success_time(self.last_success)

    # Тест-кейс: Типизированный результат
    # allureid: 4f729948-e880-4d60-9f6a-14c3ee94824d
    async def test_typed_attempt(self):
        """Тест-кейс: Типизированный результат.
        Ожидается выбор числа повторов по типу результата независимо от текста.
        """
        # Given
        await self.previous_success()
        for status, error in (
            (JobStatus.ERROR, "advertising_pending 2026-12-15 tris"),
            (JobStatus.PARTIAL, None),
        ):
            with self.subTest(status=status):
                result = ProcurementResult(status=status, error=error)
                # When
                with patch.object(self.service, "run", return_value=result):
                    for delay in (60, 300, 900):
                        following = await self.step()
                        self.assertEqual(following, self.now + timedelta(seconds=delay))
                        self.now = following.astimezone(TIME.moscow_timezone)
                    following = await self.step()
                # Then
                if status == JobStatus.ERROR:
                    self.assertEqual(following, BOUNDARY)
                else:
                    self.assertEqual(following, self.now + timedelta(seconds=1800))
                self.assertEqual((await self.row(STATES))["status"], status.value)
                self.assertEqual((await self.history())[-1]["status"], status.value)
                await self.check_success_time(self.last_success)
                self.now = BOUNDARY

    # Тест-кейс: Восстановление цен Ozon
    # allureid: d3c7cbdf-5980-4539-ae62-256c8ab06c35
    async def test_separate_price_recovery(self):
        """Тест-кейс: Восстановление цен Ozon.
        Ожидается независимое расписание восстановления цен с отсчётом от начала.
        """
        # Given
        start = self.now
        self.failure = "card"
        self.finish_at = start + timedelta(seconds=10)

        async def recovery_step(resources):
            self.now += timedelta(seconds=5)
            return ozon_price_recovery.RecoveryJobResult()

        recovery = replace(
            ozon_price_recovery.job(),
            is_enabled=AsyncMock(return_value=True),
            callback=recovery_step,
            next_delay=lambda: 30,
        )
        # When
        next_export = await self.step()
        self.now = start
        with patch("app.jobs.async_scheduling.monotonic", side_effect=[0, 5, 30, 35]):
            next_recovery = await run_scheduled_step(recovery, self.resources)
            self.now = start + timedelta(seconds=30)
            self.assertEqual(await self.step(), next_export)
            await run_scheduled_step(recovery, self.resources)
        self.assertEqual((await self.row(STATES))["status"], "partial")
        self.failure = None
        await self.step(next_export)
        # Then
        self.assertEqual(next_recovery, start + timedelta(seconds=30))
        self.assertEqual(next_export, start + timedelta(seconds=70))
        self.assertEqual([r["status"] for r in await self.history()], ["partial", "success"])
        self.name = recovery.name
        self.assertEqual([r["status"] for r in await self.history()], ["success", "success"])
        await self.saved_schedule(start + timedelta(seconds=60))


class ProcurementDrrBoundaryTests(fixtures.WeeklyDrrCase):
    async def close_day(self, day, run):
        for scheme in ("fbo", "fbs"):
            state = fixtures.OzonOrderDayState(
                store_slug=self.store,
                scheme=scheme,
                day=day,
                listed=True,
                finalized=True,
                ok=True,
                attempted_at=run,
            )
            await self.insert(
                fixtures.ozon_order_days,
                store_slug=self.store,
                scheme=scheme,
                day=day.isoformat(),
                payload=state.model_dump_json(),
            )
        await self.full_price(store=self.store, article=self.article, product_id="2233", seller=2000)
        await self.margin(store=self.store, article=self.article, at=fixtures.OBSERVED, price=2000)
        for source in fixtures.AdvertisingSource:
            await self.ad(0, 150 if source == fixtures.CPC else 0, source)

    # Тест-кейс: Окна ДРР привязаны к московскому слоту
    # allureid: 03bdd14e-bd7c-47a5-b93b-1dd4954a61b2
    async def test_weekly_slot_after_midnight(self):
        """Тест-кейс: Окна ДРР привязаны к московскому слоту.
        Ожидается 4,17 после полуночи и 10 после следующего запуска в 05:00.
        """
        # Given
        await self.seed(fbo=0)
        run = fixtures.RUN
        next_run = run + timedelta(days=1)
        await self.buyout_snapshot(self.store, self.article, received=1, cancelled=1, day=next_run.date())
        for stamp, amount in (
            ("20T20:59:59", 9000),
            ("20T21:00:00", 500),
            ("27T20:59:59", 1000),
            ("27T21:00:00", 2000),
        ):
            local = datetime.fromisoformat("2026-12-" + stamp + "+00:00").astimezone(TIME.moscow_timezone)
            await self.insert(
                fixtures.table_for(fixtures.SalesOrderLineRecord),
                store_slug=self.store,
                marketplace="OZON",
                article=self.article,
                order_key=stamp,
                line_key="line",
                scheme="fbo",
                ordered_at=local.isoformat(),
                synced_at=run.isoformat(),
                quantity=1,
                cancelled_quantity=0,
                order_amount=amount,
                cancelled_amount=0,
            )
        await self.ad(7, 900)
        windows = fixtures.table_for(fixtures.OzonAdvertisingSourceRecord)
        async with self.db.transaction(write=True) as db:
            await db.execute(
                windows.delete().where(
                    windows.c.store_slug == self.store,
                    windows.c.source == fixtures.CPC,
                    windows.c.period_from == fixtures.WEEK.start.isoformat(),
                )
            )
        with patch.object(
            fixtures,
            "WEEK",
            fixtures.AdvertisingPeriod(start=fixtures.WEEK.start + timedelta(days=1), end=fixtures.DAY),
        ):
            await self.ad(0, 0)
        self.flow.now = run.replace(hour=23, minute=59)
        load = self.flow.service.source.load

        async def finish_late(*args):
            self.flow.now += timedelta(seconds=30)
            return await load(*args)

        # When
        with patch.object(self.flow.service.source, "load", side_effect=finish_late):
            due = await self.flow.step()
        await self.assert_waiting("advertising_pending")
        self.assertEqual(due, next_run.replace(hour=0, second=30))
        await self.ad(6, 50, at=due)
        self.flow.now = due
        await self.flow.step()
        # Then
        self.assertEqual((await self.card()).total_drr.quantize(Decimal("0.01")), Decimal("4.17"))
        self.assert_row(4.17)
        await self.flow.assert_published(1, swaps=2)
        self.flow.now = next_run - timedelta(seconds=1)
        self.assertEqual(await self.flow.step(), next_run)
        self.assertEqual(self.flow.google.swaps, 2)
        with patch.multiple(
            fixtures,
            DAY=run.date(),
            RUN=next_run,
            OBSERVED=next_run - timedelta(hours=6),
            WEEK=fixtures.AdvertisingPeriod(start=run.date() - timedelta(days=6), end=run.date()),
        ):
            await self.close_day(run.date(), next_run)
            self.flow.now = next_run
            await self.flow.step()
            self.assertEqual((await self.card()).total_drr, 10)
            self.assertEqual((await self.flow.state()).status, "success")
            self.assertEqual(self.flow.google.marker["day"], "2026-12-28")
            _, row = self.flow.google.read_rows("'ОзонRBM'")
            self.assertEqual((row[4], row[12]), (2000, 10))
