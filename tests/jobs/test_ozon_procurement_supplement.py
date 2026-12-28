from dataclasses import replace
from datetime import UTC, timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from app.core.constants import JobStatus, ProcurementIssue
from app.dto.ozon_procurement import ProcurementDates, ProcurementError, ProcurementFailure
from app.infrastructure.async_job_repository import SCHEDULES, STATES
from app.integrations.ozon_procurement_sheet import _checksum
from app.jobs import async_locks, ozon_procurement
from tests.jobs.test_ozon_procurement import NEXT, ProcurementScheduleCase, item

DAY = NEXT.date() - timedelta(days=1)
FOLLOWING = NEXT + timedelta(days=1)
CONFLICT = ProcurementIssue.REVISION


class ProcurementSupplementTests(ProcurementScheduleCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.now = NEXT
        self.buyout = 80
        self.current = False
        self.source.load.side_effect = self.items

    def items(self, stores, day):
        return tuple(
            self.target(day) if store == "tris" else replace(item(day, store, 500, 80), drr=Decimal(0))
            for store in stores
        )

    def target(self, day):
        base = item(day, "tris", 500, self.buyout, article="0005")
        return replace(
            base,
            storefront=Decimal(450 if self.current else 400),
            dates=ProcurementDates(day, day if self.current else day - timedelta(days=1), day),
        )

    async def seed(self, count=5):
        for delay in (60, 300, 900, 1800, None)[:count]:
            due = await self.step()
            self.assertEqual(due, self.now + timedelta(seconds=delay) if delay else FOLLOWING)
            if delay:
                self.now = due.astimezone(NEXT.tzinfo)
        self.token = self.google.marker["version"]
        self.checksum = self.google.marker["checksum"]
        self.current = True
        self.assertEqual((self.tris()[5], self.tris()[11]), (400, 20))
        self.now = NEXT.replace(hour=8) if count == 5 else self.now
        self.sheet.reset_mock()

    async def command(self):
        return await ozon_procurement.operator_supplement(self.resources, DAY, self.token, self.checksum)

    async def deny(self):
        saved = self.google.snapshot()
        history = await self.history()
        schedule = await self.row(SCHEDULES)
        state = await self.row(STATES)
        with self.assertRaises(ProcurementError):
            await self.command()
        self.assertEqual(saved, self.google.snapshot())
        self.assertEqual(history, await self.history())
        self.assertEqual(schedule, await self.row(SCHEDULES))
        self.assertEqual(state, await self.row(STATES))

    async def concurrent(self, day):
        self.current = True
        result = await self.service.run(day)
        self.assertEqual(result.status, JobStatus.SUCCESS, result.error)
        return self.google.snapshot()

    async def unstable(self, stores, day):
        self.now += timedelta(seconds=5)
        raise ProcurementError(CONFLICT)

    # Тест-кейс: Штатный повтор уже назначен
    # allureid: 34facef6-c0fd-4d6d-b8bd-7701ce33ac74
    async def test_pending(self):
        """Тест-кейс: Штатный повтор уже назначен.
        Ожидается следующий результат. Внеплановая замена запрещена, в 08:05 одно штатное дополнение
        """
        # Given
        self.now = NEXT.replace(hour=7, minute=59)
        await self.seed(2)
        due = self.now
        self.now -= timedelta(minutes=5)
        # When
        await self.deny()
        self.sheet.read.assert_not_awaited()
        await self.step(due - timedelta(seconds=1))
        self.assertEqual(len(await self.history()), 2)
        await self.step(due)
        # Then
        self.assertEqual((self.tris()[5], self.tris()[11]), (450, 10))
        self.assertEqual([r["status"] for r in await self.history()], ["partial", "partial", "success"])
        await self.saved_schedule(FOLLOWING)

    # Тест-кейс: Отдельный выпуск после исчерпания
    # allureid: fc5e7936-e288-4446-9d71-ae496bcc95fa
    async def test_exhausted(self):
        """Тест-кейс: Отдельный выпуск после исчерпания.
        Ожидается следующий результат. Под блокировкой одна V2, F/L = 450/10, дата F = Y, отдельный успех в истории
        """
        # Given
        await self.seed()
        before = self.google.snapshot()

        async def locked(stores, day):
            self.assertTrue(await async_locks.is_running(self.name, self.db))
            return self.items(stores, day)

        self.source.load.side_effect = locked
        # When
        result = await self.command()
        await self.deny()
        await self.restart()
        await self.step()
        # Then
        self.assertEqual(result.status, JobStatus.SUCCESS, result.error)
        self.assertNotEqual(self.google.marker["version"], self.token)
        self.assertEqual(self.google.swaps, 2)
        self.assertEqual((self.tris()[5], self.tris()[11]), (450, 10))
        for old, new in zip(before.rows, self.google.snapshot().rows, strict=True):
            self.assertEqual(old[:5] + old[6:11], new[:5] + new[6:11])
        history = await self.history()
        self.assertEqual([r["trigger"] for r in history], ["scheduled"] * 5 + ["manual"])
        self.assertEqual(history[-1]["status"], "success")
        await self.saved_schedule(FOLLOWING)
        await self.check_success_time(self.now)

    # Тест-кейс: Остались ожидаемые поля
    # allureid: 848595b8-6b73-4374-9c3c-c4a222aa18ab
    async def test_still_partial(self):
        """Тест-кейс: Остались ожидаемые поля.
        Ожидается следующий результат. F/L дополнены, в истории отдельный `partial`, новый цикл повторов не открыт
        """
        # Given
        self.buyout = None
        await self.seed()
        # When
        result = await self.command()
        # Then
        self.assertEqual(result.status, JobStatus.PARTIAL, result.error)
        self.assertIn("H", result.error)
        self.assertEqual((self.tris()[5], self.tris()[7], self.tris()[11]), (450, "—", 10))
        version = await self.adapter.read(DAY)
        index = next(i for i, row in enumerate(version.rows) if row.offer_id == "0005")
        self.assertEqual(version.dates[index].storefront, DAY)
        self.assertIsNone((await self.row(STATES))["last_success_at"])
        self.assertEqual((await self.history())[-1]["trigger"], "manual")
        await self.saved_schedule(FOLLOWING)

    # Тест-кейс: Отключённая выгрузка
    # allureid: 307fca6c-393e-4fbc-82f9-aede68feb86e
    async def test_disabled(self):
        """Тест-кейс: Отключённая выгрузка.
        Ожидается следующий результат. Отказ, нет захвата запуска и публикации
        """
        # Given
        await self.seed()
        await self.disable()
        self.sheet.reset_mock()
        # When
        await self.deny()
        # Then
        self.sheet.publish.assert_not_awaited()
        self.assertFalse(await async_locks.is_running(self.name, self.db))

    # Тест-кейс: Активная работа
    # allureid: 93c5d3c4-a77b-41b4-b52e-1a82436ff3be
    async def test_busy(self):
        """Тест-кейс: Активная работа.
        Ожидается следующий результат. Команда не выполняет второе дополнение
        """
        # Given
        await self.seed()
        await self.jobs.start_manual(self.name, self.now.astimezone(UTC))
        self.sheet.reset_mock()
        # When
        await self.deny()
        # Then
        self.sheet.read.assert_not_awaited()
        self.sheet.publish.assert_not_awaited()
        self.assertFalse(await async_locks.is_running(self.name, self.db))

    # Тест-кейс: Публикация отсутствует
    # allureid: 0fe76253-d1c2-4a39-9870-2073ef70bb3d
    async def test_missing(self):
        """Тест-кейс: Публикация отсутствует.
        Ожидается следующий результат. Первичный выпуск через дозагрузку запрещён
        """
        # Given
        await self.seed()
        self.google.markers.clear()
        self.sheet.reset_mock()
        # When
        await self.deny()
        # Then
        self.sheet.publish.assert_not_awaited()
        self.assertFalse(await async_locks.is_running(self.name, self.db))

    # Тест-кейс: Полная версия
    # allureid: 501951b3-adb7-4216-8c52-12103acedee0
    async def test_closed(self):
        """Тест-кейс: Полная версия.
        Ожидается следующий результат. Команда не открывает закрытый день заново
        """
        # Given
        await self.seed()
        await self.concurrent(DAY)
        self.token = self.google.marker["version"]
        self.checksum = self.google.marker["checksum"]
        self.sheet.reset_mock()
        # When
        await self.deny()
        # Then
        self.sheet.publish.assert_not_awaited()
        self.assertFalse(await async_locks.is_running(self.name, self.db))

    # Тест-кейс: Изменился состав
    # allureid: 74decf2e-8d97-481f-bced-f96876939a72
    async def test_composition(self):
        """Тест-кейс: Изменился состав.
        Ожидается следующий результат. Отказ по несоответствию проверенному составу
        """
        # Given
        await self.seed()
        self.tris()[3] = "different"
        marker = self.google.marker
        marker["checksum"] = _checksum(tuple(tuple(r) for r in self.google.snapshot().rows[1:]))
        self.google.set_marker(**marker)
        self.sheet.reset_mock()
        # When
        await self.deny()
        # Then
        self.sheet.publish.assert_not_awaited()
        self.assertFalse(await async_locks.is_running(self.name, self.db))

    # Тест-кейс: Изменено содержимое
    # allureid: d8d3d3e0-7b9a-49b9-aebc-7cd225853201
    async def test_manual_change(self):
        """Тест-кейс: Изменено содержимое.
        Ожидается следующий результат. Контрольная сумма блокирует запись
        """
        # Given
        await self.seed()
        self.tris()[6] = 1
        self.sheet.reset_mock()
        # When
        await self.deny()
        # Then
        self.sheet.publish.assert_not_awaited()
        self.assertFalse(await async_locks.is_running(self.name, self.db))

    # Тест-кейс: На листе более новая дата
    # allureid: d3eaf221-052f-4ff7-80b6-d28a6ced8239
    async def test_newer(self):
        """Тест-кейс: На листе более новая дата.
        Ожидается следующий результат. Более свежий выпуск защищён
        """
        # Given
        await self.seed()
        await self.concurrent(DAY + timedelta(days=1))
        self.sheet.reset_mock()
        # When
        await self.deny()
        # Then
        self.sheet.publish.assert_not_awaited()
        self.assertFalse(await async_locks.is_running(self.name, self.db))

    # Тест-кейс: Занята блокировка
    # allureid: 01e1bae2-e5d0-4fcc-97b2-5c498ba20c74
    async def test_locked(self):
        """Тест-кейс: Занята блокировка.
        Ожидается следующий результат. Второй писатель не начинает публикацию
        """
        # Given
        await self.seed()
        saved = self.google.snapshot()
        # When
        async with async_locks.hold(self.name, self.db):
            with self.assertRaises(ProcurementError):
                await self.command()
            self.assertEqual(saved, self.google.snapshot())
            self.assertTrue(await async_locks.is_running(self.name, self.db))
            competing = await self.concurrent(DAY)
        await self.deny()
        # Then
        self.assertEqual(competing, self.google.snapshot())
        self.assertEqual(len(await self.history()), 5)

    # Тест-кейс: Другая версия перед отправкой
    # allureid: 800db88b-700f-470b-aa63-457af0dde60f
    async def test_token_changed(self):
        """Тест-кейс: Другая версия перед отправкой.
        Ожидается следующий результат. Устаревший пакет не записан
        """
        # Given
        await self.seed()
        saved = self.google.snapshot()
        marker = self.google.marker
        marker["version"] = str(uuid4())
        self.google.after_check = lambda: self.google.set_marker(**marker)
        # When
        result = await self.command()
        # Then
        self.assertEqual(result.status, JobStatus.ERROR)
        self.assertEqual(self.google.marker, marker)
        self.assertEqual(self.google.snapshot().rows, saved.rows)
        await self.saved_schedule(FOLLOWING)

    # Тест-кейс: Смена срока под блокировкой
    # allureid: 033f8e63-0ff8-407c-8d59-8be7002e9d4d
    async def test_late(self):
        """Тест-кейс: Смена срока под блокировкой.
        Ожидается следующий результат. Даже при прежнем UUID устаревшая дозагрузка отменена
        """
        # Given
        await self.seed()
        saved = self.google.snapshot()
        self.now = FOLLOWING - timedelta(seconds=2)
        self.google.after_check = lambda: setattr(self, "now", FOLLOWING)
        # When
        result = await self.command()
        # Then
        self.assertEqual(result.status, JobStatus.ERROR)
        self.assertEqual(saved, self.google.snapshot())
        self.assertFalse(await async_locks.is_running(self.name, self.db))
        await self.saved_schedule(FOLLOWING)
        await self.step()
        self.assertEqual(self.google.marker["day"], str(NEXT.date()))

    # Тест-кейс: Флаг снят перед заменой
    # allureid: 408aec42-71c5-485b-9729-3b5353b9bdab
    async def test_late_disablement(self):
        """Тест-кейс: Флаг снят перед заменой.
        Ожидается следующий результат. Пакет не применён, блокировка освобождена
        """
        # Given
        await self.seed()
        saved = self.google.snapshot()
        stage = self.adapter._stage

        async def disable(*args, **kwargs):
            await stage(*args, **kwargs)
            await self.disable()

        # When
        with patch.object(self.adapter, "_stage", disable):
            result = await self.command()
        # Then
        self.assertEqual(result.status, JobStatus.ERROR)
        self.assertEqual(saved, self.google.snapshot())
        self.assertFalse(await async_locks.is_running(self.name, self.db))
        await self.saved_schedule(FOLLOWING)

    # Тест-кейс: Стабильный второй проход дополнения
    # allureid: 8c524c86-8f2e-474d-8f8e-c1802476b836
    async def test_single_reread(self):
        """Тест-кейс: Стабильный второй проход дополнения.
        Ожидается следующий результат. В одной попытке добавлена только G. Один `partial` и пауза 300 с
        """
        # Given
        self.source.load.side_effect = None
        self.source.load.return_value = (replace(self.target(DAY), storefront=None, card=None, dates=None),)
        due = await self.step()
        second = replace(self.target(DAY), storefront=None, card=Decimal(350), dates=None)
        self.source.load.side_effect = [ProcurementError(CONFLICT), (second,)]
        # When
        following = await self.step(due)
        # Then
        self.assertEqual(self.tris()[5:7], ["—", 350])
        self.assertEqual(following, due + timedelta(seconds=300))
        self.assertEqual(self.source.load.await_count, 3)
        self.assertEqual([r["status"] for r in await self.history()], ["partial", "partial"])
        await self.saved_schedule(following, 2)

    # Тест-кейс: Конфликты до первой публикации
    # allureid: c38b3220-d8d6-4666-90d7-8284ffb33fcb
    async def test_persistent_failure(self):
        """Тест-кейс: Конфликты до первой публикации.
        Ожидается следующий результат. Четыре ошибки, восемь полных чтений, ни одной отправки
        """
        # Given
        self.source.load.side_effect = self.unstable
        # When
        for attempt, seconds in enumerate((60, 300, 900, None), 1):
            start = self.now
            due = await self.step()
            self.assertEqual(self.now, start + timedelta(seconds=10))
            self.assertEqual(due, self.now + timedelta(seconds=seconds) if seconds else FOLLOWING)
            await self.step(due - timedelta(seconds=1))
            self.assertEqual(self.source.load.await_count, 2 * attempt)
            self.now = due
        # Then
        history = await self.history()
        self.assertEqual([r["status"] for r in history], ["error"] * 4)
        for entry in history:
            self.assertIn("source_revision_changed", entry["error"])
            self.assertIsNone(ProcurementFailure.from_history(entry["error"]))
        self.sheet.publish.assert_not_awaited()
        await self.saved_schedule(FOLLOWING)

    # Тест-кейс: Общий бюджет с переносом
    # allureid: dc506cae-28c7-432d-a08e-410404e585e8
    async def test_budget(self):
        """Тест-кейс: Общий бюджет с переносом.
        Ожидается следующий результат. Сохраняется V1. Один `partial` и четыре `error`, график исчерпан
        """
        # Given
        await self.seed(1)
        saved = self.google.snapshot()
        self.source.load.side_effect = self.unstable
        # When
        for seconds in (300, 900, 1800, None):
            if seconds is None:
                await self.restart()
            due = await self.step()
            self.assertEqual(due, self.now + timedelta(seconds=seconds) if seconds else FOLLOWING)
            self.now = due
        # Then
        self.assertEqual(self.google.snapshot(), saved)
        self.assertEqual(self.google.swaps, 1)
        self.assertEqual(self.source.load.await_count, 9)
        history = await self.history()
        self.assertEqual([r["status"] for r in history], ["partial"] + ["error"] * 4)
        for entry in history[1:]:
            self.assertEqual(ProcurementFailure.from_history(entry["error"]).published, JobStatus.PARTIAL)
        await self.saved_schedule(FOLLOWING)

    # Тест-кейс: Другая версия между проходами
    # allureid: 7a0da8a2-b0f7-4496-8806-3aa3b94035db
    async def test_competitor(self):
        """Тест-кейс: Другая версия между проходами.
        Ожидается следующий результат. Исходная V1 не заменена устаревшим пакетом, V2 сохранена
        """
        # Given
        await self.seed(1)
        original = self.google.snapshot()
        competing = await self.concurrent(DAY)
        self.google.install(original)
        self.sheet.reset_mock()

        async def retry(stores, day):
            if self.source.load.await_count == 3:
                self.google.install(competing)
                raise ProcurementError(CONFLICT)
            return self.items(stores, day)

        self.source.load.side_effect = retry
        # When
        await self.step()
        # Then
        self.assertEqual(self.google.snapshot(), competing)
        self.assertEqual(self.source.load.await_count, 4)
        self.assertLessEqual(self.sheet.publish.await_count, 1)
        self.assertEqual(self.google.swaps, 2)

    # Тест-кейс: Отключение между проходами
    # allureid: b5fd4dab-e7f9-4853-ae89-612a37f6bf42
    async def test_disabled_between_reads(self):
        """Тест-кейс: Отключение между проходами.
        Ожидается следующий результат. Нет новой публикации после обнаружения выключения
        """
        # Given
        await self.seed(1)
        saved = self.google.snapshot()

        async def retry(stores, day):
            if self.source.load.await_count == 2:
                raise ProcurementError(CONFLICT)
            await self.disable()
            return self.items(stores, day)

        self.source.load.side_effect = retry
        # When
        await self.step()
        # Then
        self.assertEqual(self.source.load.await_count, 3)
        self.assertEqual(self.google.snapshot(), saved)
        self.assertIsNone((await self.row(SCHEDULES))["active_run_id"])
        self.assertIsNone((await self.row(STATES))["last_success_at"])
        self.assertEqual((await self.history())[-1]["status"], "error")

    # Тест-кейс: Перечитывание на границе срока
    # allureid: ef72d483-e30f-417b-9eef-debff087ef94
    async def test_crossing(self):
        """Тест-кейс: Перечитывание на границе срока.
        Ожидается следующий результат. Оба прохода за 17.12. Версия за 18.12 защищена, новый срок доступен сразу
        """
        # Given
        await self.seed(1)
        original = self.google.snapshot()
        newer = await self.concurrent(NEXT.date())
        self.google.install(original)
        self.source.reset_mock()

        async def retry(stores, day):
            if self.source.load.await_count == 1:
                raise ProcurementError(CONFLICT)
            self.now = FOLLOWING + timedelta(seconds=2)
            self.google.install(newer)
            return self.items(stores, day)

        self.source.load.side_effect = retry
        # When
        due = await self.step(FOLLOWING - timedelta(seconds=2))
        # Then
        self.assertEqual(due, FOLLOWING + timedelta(seconds=2))
        await self.saved_schedule(due)
        await self.step()
        self.assertEqual(self.google.snapshot(), newer)
        self.assertEqual([c.args[1] for c in self.source.load.await_args_list], [DAY, DAY])
        self.assertEqual((await self.history())[-1]["status"], "success")

    # Тест-кейс: Сбой записи после перечитывания
    # allureid: 42ec4e0b-46fb-4844-9240-272d76754e5f
    async def test_single_commit(self):
        """Тест-кейс: Сбой записи после перечитывания.
        Ожидается следующий результат. Одна попытка отправки, один `error`. Повтор чтения не повторяет запись
        """
        # Given
        await self.seed(1)
        saved = self.google.snapshot()
        self.google.fault = "reject"
        self.source.load.side_effect = [ProcurementError(CONFLICT), (self.target(DAY),)]
        # When
        due = await self.step()
        # Then
        self.assertEqual(self.source.load.await_count, 3)
        self.assertEqual(self.google.snapshot(), saved)
        self.assertEqual(self.google.swaps, 2)
        last = (await self.history())[-1]
        self.assertEqual(last["status"], "error")
        self.assertEqual(ProcurementFailure.from_history(last["error"]).published, JobStatus.PARTIAL)
        await self.saved_schedule(self.now + timedelta(seconds=300), 2)
        self.assertEqual(due, self.now + timedelta(seconds=300))

    # Тест-кейс: Прерывание фиксации после перечитывания
    # allureid: f50f96ae-5ed7-4c95-ade3-754a09ce7f2c
    async def test_interrupted_reread(self):
        """Тест-кейс: Прерывание фиксации после перечитывания.
        Ожидается следующий результат. Все изменения состояния, истории и расписания видны вместе либо полностью откачены
        """
        # Given
        await self.seed(1)
        self.source.load.side_effect = [ProcurementError(CONFLICT), (self.target(DAY),)]
        published_at = self.now
        # When
        due = await self.interrupted()
        # Then
        await self.check_success_time(published_at)
        self.assertEqual([r["status"] for r in await self.history()], ["partial", "success"])
        self.assertEqual(self.google.swaps, 2)
        self.assertEqual(self.source.load.await_count, 3)
        self.assertEqual(due, FOLLOWING)
        await self.saved_schedule(FOLLOWING)
