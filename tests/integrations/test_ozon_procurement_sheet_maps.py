import asyncio
import json
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from sqlalchemy import event, select

from app.application.ozon_procurement import ProcurementService, build_table
from app.core.constants import TIME, JobStatus, ProcurementIssue
from app.dto.ozon_procurement import (
    ProcurementDates,
    ProcurementDestination,
    ProcurementError,
    ProcurementItem,
)
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.ozon_procurement_orm import ProcurementPublicationRecord, ProcurementRecoveryRecord
from app.infrastructure.ozon_procurement_publications import OzonProcurementPublications
from app.integrations.ozon_procurement_sheet import OzonProcurementSheet
from tests.application.test_ozon_procurement import economics, product
from tests.integrations import test_ozon_procurement_sheet as sheet_tests
from tests.integrations.test_ozon_procurement_sheet import (
    DOC,
    NO_CARD,
    PRICES,
    PRODUCT,
    REPORT,
    TARGET,
    ScheduledSheet,
    SheetsEmulator,
    install_release,
    signature,
)

Y = date(2026, 12, 17)
PREVIOUS = Y - timedelta(days=1)
ALL = ProcurementDates(Y, Y, Y)
CARRY = ProcurementDates(Y, PREVIOUS, Y)
DESTINATION = ProcurementDestination(document_id=DOC, sheet_id=TARGET)
PUBLICATIONS = table_for(ProcurementPublicationRecord)
OPERATIONS = table_for(ProcurementRecoveryRecord)


def items(*, dates=ALL, seller=500, storefront=450, card=380, drr=None):
    def row(store, sku, pid, e, f, g, origins, expenses):
        return ProcurementItem(
            product=product(store, "0005", sku, pid),
            seller=Decimal(e),
            storefront=Decimal(f),
            card=Decimal(g) if g is not None else None,
            dates=origins,
            drr=Decimal(drr if store == "tris" else 0) if drr is not None else None,
            has_margin_snapshot=True,
            economics=economics(purchase=400, expenses=expenses, orders=4, buyout=80).model_copy(
                update={"day": Y}
            ),
        )

    return (
        row("tris", "7001", "2233", seller, storefront, card, dates, 50),
        row("toyka", "7022", "2255", 500, 400, 0, ALL, 150),
    )


class WidthMapTests(sheet_tests.PublicationWidthCase):
    # Тест-кейс: число в последней строке отличается от старой метки.
    # allureid: 52ac1041-bd19-41d1-a863-8c6b69704ff8
    async def test_incorrect_legacy_amount(self):
        """Тест-кейс: число в последней строке отличается от старой метки.
        Ожидается блокировка до расширения и сохранение фактической маржи.
        """
        # Given
        await self.seed()
        self.google.cells[TARGET][1][8] = 101
        # When
        await self.assert_blocked(reason=ProcurementIssue.CONTENT)
        # Then
        self.assertNotEqual(signature([self.google.cells[TARGET][1][:12]]), self.google.marker["checksum"])
        self.assertEqual(self.google.cells[TARGET][1][8], 101)

    # Тест-кейс: прежние A–L и даты остались без изменений при неполной неделе.
    # allureid: 64a1105d-06cb-48c3-9799-0a82081dda39
    async def test_widen_still_partial(self):
        """Тест-кейс: прежние A–L и даты остались без изменений при неполной неделе.
        Ожидается одна физическая замена и ожидание по двум полям одного товара.
        """
        # Given
        await self.seed()
        self.source.load.return_value = (self.item(card=None, drr=None, issue=ProcurementIssue.ORDERS),)
        # When
        await self.flow.step()
        # Then
        await self.assert_published([*PRODUCT, "—"], status=JobStatus.PARTIAL, dates=NO_CARD)
        error = (await self.flow.state()).error
        self.assertIn("products=1", error)
        self.assertIn("tris G", error)
        self.assertIn("tris M", error)

    # Тест-кейс: подтверждены ноль заказов за Y и отсутствие оборота за неделю.
    # allureid: 497f164a-cdb7-4fab-8e7c-5ac83b58cf5d
    async def test_widen_to_success(self):
        """Тест-кейс: подтверждены ноль заказов за Y и отсутствие оборота за неделю.
        Ожидается физическая замена старой выдачи даже без новых чисел.
        """
        # Given
        row = [*PRODUCT[:6], 380, 80, "—", "—", "—", 20]
        await self.seed(row=row, dates=PRICES)
        self.source.load.return_value = (self.item(orders=0, drr=None),)
        # When
        await self.flow.step()
        # Then
        await self.assert_published([*row, "—"])
        self.assertIsNone((await self.flow.state()).error)

    # Тест-кейс: при расширении подтверждена новая витринная цена.
    # allureid: 3980c450-caf2-49f1-9031-afe20ea3061e
    async def test_widen_and_upgrade_f(self):
        """Тест-кейс: при расширении подтверждена новая витринная цена.
        Ожидается совместная замена F, L и M с сохранением прежних дат в V1.
        """
        # Given
        row = [*PRODUCT[:6], 380, *PRODUCT[7:]]
        dates = PRICES._replace(storefront=REPORT - timedelta(days=1))
        await self.seed(row=row, dates=dates)
        self.source.load.return_value = (self.item(storefront=450),)
        self.assertEqual((await self.sheet.read(REPORT)).dates, (dates,))
        # When
        await self.flow.step()
        # Then
        await self.assert_published([*row[:5], 450, *row[6:11], 10, 12.5])
        old = (await self.maps())[self.token]
        self.assertEqual(json.loads(old.payload)["origins"][0]["storefront"], str(dates.storefront))

    # Тест-кейс: после потери ответа в M2 появилось чужое число.
    # allureid: 840229f1-dfb1-4555-aec5-bfc8a11f2247
    async def test_lost_response_with_changed_drr(self):
        """Тест-кейс: после потери ответа в M2 появилось чужое число.
        Ожидается ошибка без подтверждения V2 и повторной записи после перезапуска.
        """
        # Given
        row = [*PRODUCT[:6], 380, *PRODUCT[7:], "—"]
        await self.seed(row=row, dates=PRICES)
        self.google.fault = "lost_drr"
        # When
        await self.flow.step()
        self.restart()
        repeated = await self.flow.service.run(REPORT)
        # Then
        state = await self.flow.state()
        self.assertEqual((state.status, state.last_success_at), ("error", self.flow.previous_success))
        self.assertIn(ProcurementIssue.UNKNOWN, state.error)
        self.assertEqual(repeated.status, JobStatus.ERROR)
        marker = self.google.marker
        self.assertEqual((marker["status"], marker["row_count"], marker["day"]), ("success", 1, str(REPORT)))
        self.assertEqual(marker["checksum"], signature([[*row[:12], 12.5]]))
        self.assertEqual(self.google.cells[TARGET][1], [*row[:12], 12.6, "контроль"])
        maps = await self.maps()
        self.assertEqual(maps[self.token], self.initial_maps[self.token])
        self.assertFalse(maps[marker["version"]].confirmed)
        self.assertEqual(self.google.swaps, 1)


class PublicationTests(IsolatedAsyncioTestCase):
    database_url = ""

    async def asyncSetUp(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "sheet.sqlite"
        self.db = AsyncDatabase(url=self.database_url, path=path)
        self.addAsyncCleanup(self.db.close)
        async with self.db.transaction(write=True) as conn:
            await conn.run_sync(PUBLICATIONS.create)
            await conn.run_sync(OPERATIONS.create)
        self.google = SheetsEmulator()
        self.source = AsyncMock()
        self.source.load.return_value = items()
        self.restart()

    def restart(self):
        self.sheet = OzonProcurementSheet(self.google, DESTINATION, OzonProcurementPublications(self.db))
        self.service = ProcurementService(self.source, self.sheet)

    async def publish_initial(self, dates=CARRY, card=380, *, legacy=False, mapped_legacy=False):
        table = build_table(Y, items(dates=dates, storefront=400, card=card))
        if legacy or mapped_legacy:
            self.google.tabs[TARGET]["gridProperties"].update(rowCount=3, columnCount=13)
            self.google.cells[TARGET] = [[None] * 13 for _ in range(3)]
            await install_release(self.google, self.sheet, table, mapped=mapped_legacy)
        else:
            await self.sheet.publish(table)
        self.first = await self.sheet.read(Y)
        self.saved = self.google.snapshot()
        self.google.writes = self.google.swaps = self.google.marker_updates = 0
        self.google.chunks.clear()

    async def maps(self):
        async with self.db.transaction() as conn:
            return {row.token: row for row in await conn.execute(select(PUBLICATIONS))}

    async def check_v2(self, *, f=450, coinvest=10, previous=()):
        self.restart()
        current = await self.sheet.read(Y)
        self.assertNotEqual(current.token, self.first.token)
        self.assertEqual(current.token, self.google.marker["version"])
        records = await self.maps()
        self.assertEqual(set(records), {*previous, self.first.token, current.token})
        row = records[current.token]
        self.assertEqual(
            (row.confirmed, row.day, row.document_id, row.sheet_id, row.checksum),
            (1, Y.isoformat(), DOC, TARGET, self.google.marker["checksum"]),
        )
        self.assertEqual(json.loads(row.payload)["origins"][1]["storefront"], Y.isoformat())
        self.assertEqual(self.google.cells[TARGET][1], self.saved.rows[1])
        self.assertEqual(self.google.cells[TARGET][2][5], f)
        self.assertEqual(self.google.cells[TARGET][2][11], coinvest)
        self.assertEqual(self.google.swaps, 1)

    @contextmanager
    def interrupt(self, action):
        def stop(conn, cursor, statement, parameters, context, many):
            if PUBLICATIONS.name in statement and statement.startswith(action):
                raise asyncio.CancelledError

        engine = self.db.engine.sync_engine
        event.listen(engine, "after_cursor_execute", stop)
        try:
            yield
        finally:
            event.remove(engine, "after_cursor_execute", stop)

    async def blocked(self, *, field=None):
        self.restart()
        result = await self.service.run(Y)
        self.assertEqual(result.status, JobStatus.ERROR)
        self.assertIn(ProcurementIssue.PROVENANCE, result.error)
        if field:
            self.assertIn(field, result.error)
        with self.assertRaises(ProcurementError) as caught:
            await self.sheet.publish(build_table(Y, self.source.load.return_value, self.first))
        self.assertEqual(caught.exception.code, ProcurementIssue.PROVENANCE)
        self.assertEqual(self.google.writes, 0)
        self.assertEqual(self.google.snapshot(), self.saved)
        self.assertFalse(any(row.confirmed for row in (await self.maps()).values()))

    async def corrupt(self, **changes):
        async with self.db.transaction(write=True) as conn:
            await conn.execute(PUBLICATIONS.update().values(confirmed=0, **changes))

    # Тест-кейс: Защита зависимости в адаптере
    # allureid: a6cbe1c9-5e25-4c7a-a20f-eec4ce7f3600
    async def test_discount(self):
        """Тест-кейс: Защита зависимости в адаптере.
        Ожидается следующий результат. Сервис даёт 37,5, адаптер отвергает несогласованную версию
        """
        # Given
        await self.publish_initial(ProcurementDates(PREVIOUS, Y, Y))
        self.source.load.return_value = items(seller=640, storefront=400)
        valid = build_table(Y, self.source.load.return_value, self.first)
        control, updated = valid.rows
        # When
        with self.assertRaises(ProcurementError):
            await self.sheet.publish(replace(valid, dates=()))
        with self.assertRaises(ProcurementError):
            await self.sheet.publish(replace(valid, rows=(control, updated._replace(coinvest=20))))
        # Then
        self.assertEqual(updated.coinvest, 37.5)
        self.assertEqual(self.google.snapshot(), self.saved)
        self.assertEqual(set(await self.maps()), {self.first.token})
        self.assertEqual((await self.service.run(Y)).status, JobStatus.SUCCESS)
        await self.check_v2(f=400, coinvest=37.5)

    # Тест-кейс: Отказ подготовки в БД
    # allureid: c38fd7bc-dbf3-49d1-a3d1-378c5e179aa6
    async def test_prepare_rollback(self):
        """Тест-кейс: Отказ подготовки в БД.
        Ожидается следующий результат. Ни одной замены рабочего диапазона, V1 и время успеха сохранены
        """
        # Given
        await self.publish_initial()
        # When
        with self.interrupt("INSERT"), self.assertRaises(asyncio.CancelledError):
            await self.service.run(Y)
        self.restart()
        # Then
        self.assertEqual(await self.sheet.read(Y), self.first)
        self.assertEqual(self.google.swaps, 0)
        self.assertEqual(self.google.snapshot(), self.saved)
        self.assertEqual(set(await self.maps()), {self.first.token})

    # Тест-кейс: Разрыв до отправки
    # allureid: 918e78d6-a1e1-44eb-ae7b-759586095fac
    async def test_prepared_only(self):
        """Тест-кейс: Разрыв до отправки.
        Ожидается следующий результат. После рестарта подтверждена только V1, подготовка не доказывает применение
        """
        # Given
        await self.publish_initial()
        table = build_table(Y, items(), self.first)
        # When
        send = self.google.request

        async def request(method, path, **options):
            if method == "POST" and any("copyPaste" in part for part in options["body"].get("requests", ())):
                raise asyncio.CancelledError
            return await send(method, path, **options)

        with (
            patch.object(self.google, "request", side_effect=request),
            self.assertRaises(asyncio.CancelledError),
        ):
            await self.sheet.publish(table)
        self.restart()
        self.source.load.return_value = items(dates=CARRY, storefront=400)
        result = await self.service.run(Y)
        # Then
        self.assertEqual(result.status, JobStatus.PARTIAL)
        self.assertEqual(self.google.swaps, 0)
        self.assertEqual(await self.sheet.read(Y), self.first)
        self.assertCountEqual([row.confirmed for row in (await self.maps()).values()], [0, 1])

        prepare = self.sheet.publications.prepare

        async def change_stage(*args):
            await prepare(*args)
            stage = next(i for i, tab in self.google.tabs.items() if tab.get("hidden"))
            self.google.cells[stage][1][6] = 999

        with patch.object(self.sheet.publications, "prepare", side_effect=change_stage):
            with self.assertRaises(ProcurementError):
                await self.sheet.publish(table)
        self.assertEqual(self.google.snapshot(), self.saved)
        self.assertEqual(self.google.swaps, 0)

    # Тест-кейс: Отказ финальной записи
    # allureid: b66ba165-54db-4523-9a1b-8a4fbffa9128
    async def test_rejected(self):
        """Тест-кейс: Отказ финальной записи.
        Ожидается следующий результат. Ошибка при прежнем `partial`, V2 не даёт разрешения менять цены
        """
        # Given
        await self.publish_initial()
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                OPERATIONS.insert().values(
                    operation="restored", day=PREVIOUS.isoformat(), created_at="2026-12-18", payload="[]"
                )
            )
        tris, control = self.source.load.return_value
        self.source.load.return_value = (replace(tris, operations=("restored",)), control)
        self.google.fault = "reject"
        # When
        result = await self.service.run(Y)
        self.restart()
        # Then
        self.assertEqual(result.status, JobStatus.ERROR)
        self.assertIn(ProcurementIssue.PUBLISH, result.error)
        self.assertEqual(self.google.swaps, 1)
        self.assertTrue(all(not row.operations for row in (await self.maps()).values()))
        self.assertTrue(result.has_partial)
        self.assertEqual(await self.sheet.read(Y), self.first)
        self.assertEqual(self.google.snapshot(), self.saved)
        self.assertCountEqual([row.confirmed for row in (await self.maps()).values()], [1, 0])

    # Тест-кейс: Потеря ответа после применения
    # allureid: 9bab23d0-5bc1-4ad7-b119-79635743771a
    async def test_lost(self):
        """Тест-кейс: Потеря ответа после применения.
        Ожидается следующий результат. Ровно одна замена, в CheckStock подтверждена F за Y для фактической V2
        """
        # Given
        await self.publish_initial()
        self.google.fault = "lost"
        # When
        first = await self.service.run(Y)
        self.restart()
        second = await self.service.run(Y)
        # Then
        self.assertEqual(first.status, JobStatus.SUCCESS)
        self.assertEqual(first.published_at, second.published_at)
        self.assertEqual(first.published_at, datetime.fromisoformat(self.google.marker["published_at"]))
        await self.check_v2()

    # Тест-кейс: Неопределённый исход и рестарт
    # allureid: 49aca258-1e0f-4d08-bfb2-000e38884e09
    async def test_unknown(self):
        """Тест-кейс: Неопределённый исход и рестарт.
        Ожидается следующий результат. До сверки нет успеха или повтора записи. После рестарта восстановлена та же V2
        """
        # Given
        await self.publish_initial()
        self.google.fault = "lost_offline"
        # When
        unconfirmed = await self.service.run(Y)
        token = self.google.marker["version"]
        prepared = (await self.maps())[token]
        self.restart()
        self.google.fault = ""
        current = await self.service.run(Y)
        # Then
        self.assertIn(ProcurementIssue.UNKNOWN, unconfirmed.error)
        self.assertIsNone(unconfirmed.published_at)
        self.assertFalse(prepared.confirmed)
        self.assertEqual(current.status, JobStatus.SUCCESS)
        self.assertEqual(self.google.marker["version"], token)
        await self.check_v2()

    # Тест-кейс: Авария после ответа
    # allureid: 36199947-ec3b-4152-a159-535be6f6531a
    async def test_before_readback(self):
        """Тест-кейс: Авария после ответа.
        Ожидается следующий результат. При старте подтверждена V2 только после повторного чтения
        """
        # Given
        await self.publish_initial()
        send = self.google.request

        async def request(method, path, **options):
            if method == "GET" and self.google.swaps:
                raise asyncio.CancelledError
            return await send(method, path, **options)

        # When
        with (
            patch.object(self.google, "request", side_effect=request),
            self.assertRaises(asyncio.CancelledError),
        ):
            await self.service.run(Y)
        # Then
        self.assertFalse((await self.maps())[self.google.marker["version"]].confirmed)
        await self.check_v2()

    # Тест-кейс: Откат подтверждения карты
    # allureid: 50581904-fd11-44ec-a299-15cbd1e9222b
    async def test_confirm_rollback(self):
        """Тест-кейс: Откат подтверждения карты.
        Ожидается следующий результат. Нет частично подтверждённых ключей, повторная сверка завершает V2
        """
        # Given
        await self.publish_initial()
        # When
        with self.interrupt("UPDATE"), self.assertRaises(asyncio.CancelledError):
            await self.service.run(Y)
        # Then
        prepared = (await self.maps())[self.google.marker["version"]]
        self.assertEqual((prepared.confirmed, len(json.loads(prepared.payload)["origins"])), (0, 2))
        await self.check_v2()

    # Тест-кейс: Разрыв перед завершением запуска
    # allureid: aa102d29-c53b-4f65-8b3b-6c743e9376ea
    async def test_before_finish(self):
        """Тест-кейс: Разрыв перед завершением запуска.
        Ожидается следующий результат. После рестарта один результат и согласованное расписание
        """
        # Given
        flow = ScheduledSheet(self, self.db, self.source)
        flow.sheet.publications = OzonProcurementPublications(self.db)
        await flow.setup()
        previous = flow.google.marker["version"]
        flow.now = datetime(2026, 12, 18, 5, tzinfo=TIME.moscow_timezone)
        self.google = flow.google
        self.restart()
        flow.service.sheet = self.sheet
        self.source.load.return_value = items(dates=CARRY, storefront=400)
        retry = await flow.step()
        self.first = await self.sheet.read(Y)
        self.saved = self.google.snapshot()
        self.google.swaps = 0
        flow.now = retry.astimezone(TIME.moscow_timezone)
        self.source.load.return_value = items()
        # When
        with (
            patch.object(flow.resources.jobs, "finish", side_effect=asyncio.CancelledError),
            self.assertRaises(asyncio.CancelledError),
        ):
            await flow.step()
        self.assertTrue((await self.maps())[self.google.marker["version"]].confirmed)
        self.restart()
        flow.service.sheet = self.sheet
        due = await flow.step()
        again = await flow.step()
        # Then
        self.assertEqual(due, datetime(2026, 12, 19, 5, tzinfo=TIME.moscow_timezone))
        self.assertEqual(again, due)
        self.assertEqual([row.status for row in await flow.history()], ["success", "partial", "success"])
        self.assertEqual(
            (await flow.state()).last_success_at,
            datetime.fromisoformat(self.google.marker["published_at"]).isoformat(),
        )
        await self.check_v2(previous=(previous,))
        self.assertTrue((await self.maps())[previous].confirmed)

    # Тест-кейс: Потерян ответ на смену одной метки
    # allureid: 01176860-3d5e-41a6-97a5-c883d622f40b
    async def test_same_price(self):
        """Тест-кейс: Потерян ответ на смену одной метки.
        Ожидается следующий результат. Смена даты F подтверждена по новому UUID, G остаётся временной
        """
        # Given
        await self.publish_initial(ProcurementDates(Y, PREVIOUS, PREVIOUS))
        before = self.google.marker
        self.google.fault = "lost_offline"
        self.source.load.return_value = items(dates=ProcurementDates(Y, Y, PREVIOUS), storefront=400)
        # When
        first = await self.service.run(Y)
        token = self.google.marker["version"]
        self.google.fault = ""
        self.restart()
        self.source.load.return_value = items(dates=ProcurementDates(Y, Y, PREVIOUS), storefront=450)
        second = await self.service.run(Y)
        # Then
        self.assertEqual((first.status, second.status), (JobStatus.ERROR, JobStatus.PARTIAL))
        self.assertNotEqual(token, before["version"])
        self.assertEqual(
            (token, before["checksum"]), (self.google.marker["version"], self.google.marker["checksum"])
        )
        self.assertEqual(self.google.cells[TARGET], self.saved.rows)
        self.assertEqual((self.google.swaps, self.google.marker_updates, self.google.writes), (0, 1, 1))
        self.assertEqual((await self.sheet.read(Y)).dates[1], ProcurementDates(Y, Y, PREVIOUS))
        self.assertTrue((await self.maps())[token].confirmed)

    # Тест-кейс: Утраченная карта новой версии
    # allureid: a3128853-72be-4581-8da7-ce97df5a577f
    async def test_missing(self):
        """Тест-кейс: Утраченная карта новой версии.
        Ожидается следующий результат. Улучшение блокируется с объяснением отсутствия происхождения
        """
        # Given
        await self.publish_initial(mapped_legacy=True)
        self.assertEqual(self.first.width, 12)
        self.source.load.return_value = items(drr=10)
        # When
        async with self.db.transaction(write=True) as conn:
            await conn.execute(PUBLICATIONS.delete())
        # Then
        await self.blocked()

    # Тест-кейс: Карта другого назначения
    # allureid: 0872a7d3-6dbf-493e-88b2-d918f348f463
    async def test_document(self):
        """Тест-кейс: Карта другого назначения.
        Ожидается следующий результат. Чужая карта отвергнута, перезаписи нет
        """
        # Given
        await self.publish_initial()
        # When
        await self.corrupt(document_id="other")
        # Then
        await self.blocked()

    # Тест-кейс: Карта чужого листа
    # allureid: 20461ce8-ed14-4793-ae76-fcac5120c27e
    async def test_sheet(self):
        """Тест-кейс: Карта чужого листа.
        Ожидается следующий результат. Привязка отклонена, исходная F защищена
        """
        # Given
        await self.publish_initial()
        # When
        await self.corrupt(sheet_id=TARGET + 1)
        # Then
        await self.blocked()

    # Тест-кейс: Карта другого дня
    # allureid: ccfec778-8f63-4b1e-8c4d-b29b1a9e44f2
    async def test_day(self):
        """Тест-кейс: Карта другого дня.
        Ожидается следующий результат. Чужой Y не принят, публикации нет
        """
        # Given
        await self.publish_initial()
        # When
        await self.corrupt(day=PREVIOUS.isoformat())
        # Then
        await self.blocked()

    # Тест-кейс: Карта с чужим UUID
    # allureid: 0e5f9c6f-3db4-4244-af77-f3b5a2d9fa9a
    async def test_token(self):
        """Тест-кейс: Карта с чужим UUID.
        Ожидается следующий результат. Не подтверждена дата ни по сумме, ни по времени подготовки
        """
        # Given
        await self.publish_initial()
        # When
        await self.corrupt(token=str(uuid4()))
        # Then
        await self.blocked()

    # Тест-кейс: Карта с другой контрольной суммой
    # allureid: cd9d1c85-8945-4bfb-96c8-381931729e57
    async def test_checksum(self):
        """Тест-кейс: Карта с другой контрольной суммой.
        Ожидается следующий результат. Отказ до замены, причина доступна в CheckStock
        """
        # Given
        await self.publish_initial()
        # When
        await self.corrupt()
        self.google.set_marker(**(self.google.marker | {"status": "success"}))
        with self.assertRaises(ProcurementError):
            await self.sheet.read(Y)
        self.google.install(self.saved)
        await self.corrupt(checksum="0" * 64)
        # Then
        await self.blocked()

    # Тест-кейс: Нарушение ключей карты
    # allureid: cda2041c-4920-4e6e-9f6c-a2709ab036fd
    async def test_key(self):
        """Тест-кейс: Нарушение ключей карты.
        Ожидается следующий результат. Карта не доказывает происхождение для `0005`
        """
        # Given
        await self.publish_initial()
        data = json.loads((await self.maps())[self.first.token].payload)
        # When
        data["origins"][1].update(offer_id="5")
        await self.corrupt(payload=json.dumps(data))
        # Then
        await self.blocked()

    # Тест-кейс: Пропущена дата одного поля
    # allureid: 4a997b82-a27c-4303-8ad0-3f6cd46253c1
    async def test_gap(self):
        """Тест-кейс: Пропущена дата одного поля.
        Ожидается следующий результат. Замена 400 на 450 запрещена, в причине выделена F
        """
        # Given
        await self.publish_initial()
        data = json.loads((await self.maps())[self.first.token].payload)
        # When
        del data["origins"][1]["storefront"]
        await self.corrupt(payload=json.dumps(data))
        # Then
        await self.blocked(field="F")

    # Тест-кейс: Недопустимая дата поля
    # allureid: 5e33e2c0-03e1-4f20-81f2-cb9cff088dda
    async def test_age(self):
        """Тест-кейс: Недопустимая дата поля.
        Ожидается следующий результат. Y−2 не даёт права на переход, лист не изменён
        """
        # Given
        await self.publish_initial()
        data = json.loads((await self.maps())[self.first.token].payload)
        # When
        data["origins"][1].update(storefront=Y.isoformat())
        await self.corrupt(payload=json.dumps(data))
        await self.blocked()
        data["origins"][1].update(storefront="2026-12-15")
        await self.corrupt(payload=json.dumps(data))
        # Then
        await self.blocked(field="F")

    # Тест-кейс: Частичная метка v0.1.62
    # allureid: 291998c7-801c-43a8-b688-6057b05f9f8c
    async def test_legacy_partial(self):
        """Тест-кейс: Частичная метка v0.1.62.
        Ожидается защита прежних чисел, заполнение G и добавление M с новой картой.
        """
        # Given
        await self.publish_initial(ProcurementDates(Y, Y, None), card=None, legacy=True)
        self.assertEqual(self.first.width, 12)
        self.assertFalse(await self.maps())
        self.source.load.return_value = items(card=350, drr=10)
        # When
        result = await self.service.run(Y)
        # Then
        self.assertEqual(result.status, JobStatus.SUCCESS)
        self.assertEqual(self.google.cells[TARGET][2][4:7], [500, 400, 350])
        self.assertEqual(self.google.cells[TARGET][2][11], 20)
        self.assertEqual([row[12] for row in self.google.cells[TARGET]], ["ДРР", 0, 10])
        self.assertEqual(self.google.cells[TARGET][1][:12], self.saved.rows[1][:12])
        self.assertEqual(self.google.marker["checksum"], signature(self.google.cells[TARGET][1:]))
        self.restart()
        self.assertTrue(await self.sheet.published(Y))
        self.assertEqual((await self.sheet.read(Y)).width, 13)
        self.assertEqual(await self.service.run(Y), result)
        self.assertEqual(self.google.swaps, 1)
        row = json.loads((await self.maps())[self.google.marker["version"]].payload)["origins"][1]
        self.assertEqual((row["storefront"], row["card"]), ("legacy", Y.isoformat()))

    # Тест-кейс: Полная метка v0.1.62
    # allureid: d3b28b88-53a6-4cc0-92ed-aba7af1bcea8
    async def test_legacy_success(self):
        """Тест-кейс: Полная метка v0.1.62.
        Ожидается следующий результат. Закрытый день распознан, 400 и 20 защищены
        """
        # Given
        await self.publish_initial(ALL, legacy=True)
        self.source.load.return_value = items(drr=10)
        self.assertEqual(self.first.width, 12)
        # When
        first = await self.service.run(Y)
        self.restart()
        second = await self.service.run(Y)
        # Then
        self.assertEqual(first.status, JobStatus.SUCCESS)
        self.assertEqual(first, second)
        self.assertEqual(first.published_at, self.first.published_at)
        self.source.load.assert_not_awaited()
        self.assertEqual(self.google.snapshot(), self.saved)
        self.assertEqual(self.google.writes, 0)
        self.assertFalse(await self.maps())
        tomorrow = Y + timedelta(days=1)
        item = items(drr=15)[0]
        self.source.load.return_value = (
            replace(
                item,
                product=product("tris", "0006", "7002", "2234"),
                dates=ProcurementDates(tomorrow, tomorrow, tomorrow),
                economics=item.economics.model_copy(update={"day": tomorrow}),
            ),
        )
        published = await self.service.run(tomorrow)
        self.restart()
        self.assertEqual(published.status, JobStatus.SUCCESS)
        self.assertEqual(await self.service.run(tomorrow), published)
        self.assertEqual(self.google.swaps, 1)
        self.assertEqual(self.google.cells[TARGET][1][3], "0006")
        self.assertEqual(self.google.cells[TARGET][1][12], 15)
        self.assertEqual(self.google.cells[TARGET][2], [None] * 13)
        version = await self.sheet.read(tomorrow)
        self.assertEqual((version.width, version.checksum), (13, signature([self.google.cells[TARGET][1]])))
        self.assertNotEqual(version.token, self.first.token)
        record = (await self.maps())[version.token]
        self.assertEqual(
            (record.day, record.confirmed, record.checksum), (str(tomorrow), 1, version.checksum)
        )
        self.assertEqual(json.loads(record.payload)["origins"][0]["storefront"], str(tomorrow))
