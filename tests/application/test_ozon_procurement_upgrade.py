from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from app.application.ozon_procurement import ProcurementService
from app.core.constants import ProcurementIssue, ProcurementPriceIssue
from app.dto.ozon_procurement import ProcurementError, ProcurementItem, ProcurementVersion
from tests.application.test_ozon_procurement import DAY, economics, product
from tests.application.test_ozon_procurement_views import ProcurementApiCase

PREV = DAY - timedelta(days=1)


class ProcurementUpgradeTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.sheet = AsyncMock()
        self.source = AsyncMock()
        self.sheet.read.return_value = None
        self.sheet.publish.side_effect = self.commit
        self.service = ProcurementService(self.source, self.sheet)

    def commit(self, table):
        version = ProcurementVersion(
            day=DAY,
            rows=table.rows,
            status=table.status,
            token=str(self.sheet.publish.await_count),
            published_at=None,
            dates=table.dates,
        )
        self.sheet.read.return_value = version
        return version

    def item(self, values=(500, 400, 380), ages=(0, 0, 0), pid="2233", **kwargs):
        from app.dto.ozon_procurement import ProcurementDates

        return ProcurementItem(
            product=product("tris", "0005", product_id=pid),
            seller=Decimal(values[0]),
            storefront=Decimal(values[1]) if values[1] is not None else None,
            card=Decimal(values[2]),
            dates=ProcurementDates(
                *(
                    None if value is None else PREV if age else DAY
                    for age, value in zip(ages, values, strict=True)
                )
            ),
            economics=economics(purchase=400, expenses=20, orders=0, buyout=None),
            buyout=Decimal(80),
            **kwargs,
        )

    async def run_export(self, *items, status="partial"):
        self.source.load.return_value = items
        result = await self.service.run(DAY)
        self.assertEqual(result.status, status, result.error)
        return self.sheet.read.return_value

    # Тест-кейс: Новая E и прежняя F
    # allureid: 41e20ae4-8720-40a2-b890-dc2c8665e312
    async def test_seller(self):
        """Тест-кейс: Новая E и прежняя F.
        Ожидается следующий результат. E = 640, L = 37,5, одна полная версия
        """
        # Given
        old = await self.run_export(self.item((500, 400, 380), (1, 0, 0)))
        current = self.item((640, 400, 380), (0, 0, 0), pid="2233")
        # When
        new = await self.run_export(current, status="success")
        # Then
        (row,) = new.rows
        self.assertEqual((*row[4:7], row.coinvest), (640, 400, 380, 37.5))
        self.assertEqual(row[7:11], (80, None, None, None))
        self.assertEqual(new.dates[0], self.item(ages=(0, 0, 0)).dates)
        self.assertEqual(new.token == old.token, False)

    # Тест-кейс: Обновление F до Y
    # allureid: 85f69fc1-299b-4502-bcf8-b3390224bff7
    async def test_storefront(self):
        """Тест-кейс: Обновление F до Y.
        Ожидается следующий результат. F = 510, L = −2, статус `success`
        """
        # Given
        old = await self.run_export(self.item((500, 400, 380), (0, 1, 0)))
        current = self.item((500, 510, 380), (0, 0, 0), pid="2233")
        # When
        new = await self.run_export(current, status="success")
        # Then
        (row,) = new.rows
        self.assertEqual((*row[4:7], row.coinvest), (500, 510, 380, -2))
        self.assertEqual(row[7:11], (80, None, None, None))
        self.assertEqual(new.dates[0], self.item(ages=(0, 0, 0)).dates)
        self.assertEqual(new.token == old.token, False)

    # Тест-кейс: Нулевая E вместо временной
    # allureid: 5c500c7b-f3ac-4599-9367-8d85dc10726e
    async def test_zero(self):
        """Тест-кейс: Нулевая E вместо временной.
        Ожидается следующий результат. E числом 0, прежняя L заменена одним текстовым `—`
        """
        # Given
        old = await self.run_export(self.item((500, 400, 380), (1, 0, 0)))
        current = self.item((0, 400, 380), (0, 0, 0), pid="2233")
        # When
        new = await self.run_export(current, status="success")
        # Then
        (row,) = new.rows
        self.assertEqual((*row[4:7], row.coinvest), (0, 400, 380, None))
        self.assertEqual(row[7:11], (80, None, None, None))
        self.assertEqual(new.dates[0], self.item(ages=(0, 0, 0)).dates)
        self.assertEqual(new.token == old.token, False)

    # Тест-кейс: Обновление только G
    # allureid: 84c180a1-77c1-47de-8917-dec53cb58fa1
    async def test_card(self):
        """Тест-кейс: Обновление только G.
        Ожидается следующий результат. Единственная замена значения G, L = 20
        """
        # Given
        old = await self.run_export(self.item((500, 400, 380), (0, 0, 1)))
        current = self.item((500, 400, 350), (0, 0, 0), pid="2233")
        # When
        new = await self.run_export(current, status="success")
        # Then
        (row,) = new.rows
        self.assertEqual((*row[4:7], row.coinvest), (500, 400, 350, 20))
        self.assertEqual(row[7:11], (80, None, None, None))
        self.assertEqual(new.dates[0], self.item(ages=(0, 0, 0)).dates)
        self.assertEqual(new.token == old.token, False)

    # Тест-кейс: Оба входа СПП временные
    # allureid: 2fc0d0ba-4fc4-46fd-b45b-34e94c275072
    async def test_pair(self):
        """Тест-кейс: Оба входа СПП временные.
        Ожидается следующий результат. Обе суммы заменены за одну публикацию, L = 20
        """
        # Given
        old = await self.run_export(self.item((500, 400, 380), (1, 1, 0)))
        current = self.item((600, 480, 380), (0, 0, 0), pid="2233")
        # When
        new = await self.run_export(current, status="success")
        # Then
        (row,) = new.rows
        self.assertEqual((*row[4:7], row.coinvest), (600, 480, 380, 20))
        self.assertEqual(row[7:11], (80, None, None, None))
        self.assertEqual(new.dates[0], self.item(ages=(0, 0, 0)).dates)
        self.assertEqual(new.token == old.token, False)

    # Тест-кейс: Равная сумма при сохранении ожидания
    # allureid: 77e19fa6-79e0-485b-ae43-0045c2dd9c9d
    async def test_equal_partial(self):
        """Тест-кейс: Равная сумма при сохранении ожидания.
        Ожидается следующий результат. Новая версия при прежней контрольной сумме и `partial`, ожидание только G
        """
        # Given
        old = await self.run_export(self.item((500, 400, 380), (0, 1, 1)))
        current = self.item((500, 400, 380), (0, 0, 1), pid="2233")
        # When
        new = await self.run_export(current, status="partial")
        # Then
        (row,) = new.rows
        self.assertEqual((*row[4:7], row.coinvest), (500, 400, 380, 20))
        self.assertEqual(row[7:11], (80, None, None, None))
        self.assertEqual(new.dates[0], self.item(ages=(0, 0, 1)).dates)
        self.assertEqual(new.token == old.token, False)

    # Тест-кейс: Равная сумма закрывает дату
    # allureid: a6f83c49-bd1f-464c-95aa-a07209c207c8
    async def test_equal_success(self):
        """Тест-кейс: Равная сумма закрывает дату.
        Ожидается следующий результат. Новая подтверждённая версия `success` с датой G = Y
        """
        # Given
        old = await self.run_export(self.item((500, 400, 380), (0, 0, 1)))
        current = self.item((500, 400, 380), (0, 0, 0), pid="2233")
        # When
        new = await self.run_export(current, status="success")
        # Then
        (row,) = new.rows
        self.assertEqual((*row[4:7], row.coinvest), (500, 400, 380, 20))
        self.assertEqual(row[7:11], (80, None, None, None))
        self.assertEqual(new.dates[0], self.item(ages=(0, 0, 0)).dates)
        self.assertEqual(new.token == old.token, False)

    # Тест-кейс: Повтор без улучшения
    # allureid: 9eb36083-9204-4145-975d-ef10c2cc1bd7
    async def test_stale(self):
        """Тест-кейс: Повтор без улучшения.
        Ожидается следующий результат. Сохранены 500 от Y−1, L = 20 и исходный UUID, итог `partial`
        """
        # Given
        old = await self.run_export(self.item((500, 400, 380), (1, 0, 0)))
        current = self.item((520, 400, 380), (1, 0, 0), pid="2233")
        # When
        new = await self.run_export(current, status="partial")
        # Then
        (row,) = new.rows
        self.assertEqual((*row[4:7], row.coinvest), (500, 400, 380, 20))
        self.assertEqual(row[7:11], (80, None, None, None))
        self.assertEqual(new.dates[0], self.item(ages=(1, 0, 0)).dates)
        self.assertEqual(new.token == old.token, True)

    # Тест-кейс: Защищённая пара и временная цена с картой
    # allureid: 8e31fe9f-5ca5-4bf6-a04f-7f83372d3891
    async def test_protected(self):
        """Тест-кейс: Защищённая пара и временная цена с картой.
        Ожидается следующий результат. Обновлена только цена G до 360. E/F/L = 500/400/20
        """
        # Given
        old = await self.run_export(self.item((500, 400, 380), (0, 0, 1)))
        current = self.item((600, 450, 360), (0, 0, 0), pid="2233")
        # When
        new = await self.run_export(current, status="success")
        # Then
        (row,) = new.rows
        self.assertEqual((*row[4:7], row.coinvest), (500, 400, 360, 20))
        self.assertEqual(row[7:11], (80, None, None, None))
        self.assertEqual(new.dates[0], self.item(ages=(0, 0, 0)).dates)
        self.assertEqual(new.token == old.token, False)

    # Тест-кейс: Смена карточки при переносе
    # allureid: 5aa2cdc5-8101-4c6f-be63-3c02dc941fce
    async def test_identity(self):
        """Тест-кейс: Смена карточки при переносе.
        Ожидается следующий результат. У исходного товара C = 2233, F = 400 и L = 20, ожидание сохраняется
        """
        # Given
        old = await self.run_export(self.item((500, 400, 380), (0, 1, 0)))
        current = self.item((500, 420, 380), (0, 0, 0), pid="7999")
        # When
        new = await self.run_export(current, status="partial")
        # Then
        (row,) = new.rows
        self.assertEqual((*row[4:7], row.coinvest), (500, 400, 380, 20))
        self.assertEqual(row[7:11], (80, None, None, None))
        self.assertEqual(new.dates[0], self.item(ages=(0, 1, 0)).dates)
        self.assertEqual(new.token == old.token, True)

    # Тест-кейс: Переход от нулевой временной E
    # allureid: 833ef7d9-2cb0-4e38-b12e-04477139b331
    async def test_from_zero(self):
        """Тест-кейс: Переход от нулевой временной E.
        Ожидается следующий результат. В одной версии E = 500 и L = 20, F защищена
        """
        # Given
        old = await self.run_export(self.item((0, 400, 380), (1, 0, 0)))
        current = self.item((500, 400, 380), (0, 0, 0), pid="2233")
        # When
        new = await self.run_export(current, status="success")
        # Then
        (row,) = new.rows
        self.assertEqual((*row[4:7], row.coinvest), (500, 400, 380, 20))
        self.assertEqual(row[7:11], (80, None, None, None))
        self.assertEqual(new.dates[0], self.item(ages=(0, 0, 0)).dates)
        self.assertEqual(new.token == old.token, False)

    # Тест-кейс: Прочерк до временной цены
    # allureid: b1566d17-a7b3-42bb-b3c3-5b89f5e01179
    async def test_from_gap(self):
        """Тест-кейс: Прочерк до временной цены.
        Ожидается следующий результат. Сначала F/L = 410/18 и `partial`, затем 450/10 и `success`
        """
        # Given
        await self.run_export(self.item((500, None, 380)))
        # When
        temporary = await self.run_export(self.item((500, 410, 380), (0, 1, 0)))
        final = await self.run_export(self.item((500, 450, 380)), status="success")
        # Then
        self.assertEqual((temporary.rows[0].storefront, temporary.rows[0].coinvest), (410, 18))
        self.assertEqual((final.rows[0].storefront, final.rows[0].coinvest), (450, 10))

    # Тест-кейс: Поздний конфликт по временной цене
    # allureid: c1635ea0-4eab-47ef-928f-8a596dc8073c
    async def test_late_conflict(self):
        """Тест-кейс: Поздний конфликт по временной цене.
        Ожидается следующий результат. Пока нет надёжного Y, V1 сохраняется с причиной конфликта. Затем F/L = 450/10
        """
        # Given
        old = await self.run_export(self.item(ages=(0, 1, 0)))
        # When
        self.source.load.return_value = (
            self.item((500, None, 380), storefront_issue=ProcurementPriceIssue.CONFLICT),
        )
        result = await self.service.run(DAY)
        held = self.sheet.read.return_value
        final = await self.run_export(self.item((500, 450, 380)), status="success")
        # Then
        self.assertIn("conflict", result.error)
        self.assertEqual(held, old)
        self.assertEqual((final.rows[0].storefront, final.rows[0].coinvest), (450, 10))

    # Тест-кейс: Дозагрузка при нуле заказов
    # allureid: a8b7f4ee-abdb-4e65-8f04-210bf665df0c
    async def test_zero_orders(self):
        """Тест-кейс: Дозагрузка при нуле заказов.
        Ожидается следующий результат. Добавлены F, H и L, в I–K по одному текстовому `—`, итог `success` без повтора
        """
        # Given
        await self.run_export(replace(self.item((500, None, 380)), buyout=None))
        # When
        final = await self.run_export(self.item(), status="success")
        # Then
        self.assertEqual(final.rows[0][5:], (400, 380, 80, None, None, None, 20, None))

    # Тест-кейс: Другая ошибка второго чтения
    # allureid: 871f59e2-7f6b-4b54-894c-ccafd17b2045
    async def test_other_error(self):
        """Тест-кейс: Другая ошибка второго чтения.
        Ожидается следующий результат. Один `error`, третьего прохода и записи нет
        """
        # Given
        self.source.load.side_effect = [ProcurementError(ProcurementIssue.REVISION), OSError("secret")]
        # When
        result = await self.service.run(DAY)
        # Then
        self.assertEqual(self.source.load.await_count, 2)
        self.assertIn("OSError", result.error)
        self.assertNotIn("secret", result.error)
        self.sheet.publish.assert_not_awaited()


class ProcurementSummaryTests(ProcurementApiCase):
    # Тест-кейс: Безопасная сводка новых причин
    # allureid: 779a580b-3941-4c2d-9e02-5ca1be12edff
    async def test_summary(self):
        """Тест-кейс: Безопасная сводка новых причин.
        Ожидается следующий результат. Два ожидающих товара, перенос двух полей, одно восстановление и одно перечитывание
        """
        # Given
        from app.dto.ozon_procurement import ProcurementDates

        a = replace(
            self.item,
            card=Decimal(380),
            dates=ProcurementDates(DAY, PREV, PREV),
            drr_issue=ProcurementIssue.PENDING,
        )
        b = replace(
            self.item,
            product=product("tris", "SECRET-EMAIL"),
            recovered=1,
            card=Decimal(380),
            economics=economics(purchase=400, expenses=20, orders=0, buyout=None),
            drr_issue=ProcurementIssue.ORDERS,
        )
        control = replace(self.item, product=product("tris", "CONTROL"), card=Decimal(380), drr=Decimal(0))
        self.load.side_effect = [ProcurementError(ProcurementIssue.REVISION), (a, b, control)]
        # When
        with patch("app.infrastructure.async_job_repository.diagnostic") as logs:
            await self.flow.step()
        # Then
        state, runs = await self.check_api("partial")
        self.assertEqual(self.load.await_count, 2)
        for part in (
            "products=2",
            "carried=2",
            "restored=1",
            "rereads=1",
            "tris F",
            "tris G",
            "tris H",
            "advertising_pending 2026-12-15 tris M count=1",
            "orders_incomplete 2026-12-15 tris M count=1",
        ):
            self.assertIn(part, state["error"])
        for part in ("SECRET", "CONTROL", "4000123456", "2000123456", "380.0"):
            self.assertNotIn(
                part, str((state["error"], runs[0]["error"], self.flow.google.markers, logs.call_args_list))
            )
