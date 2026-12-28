from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock
from uuid import uuid4

from app.application.ozon_cache_revision import ReportRevision
from app.core.constants import ProcurementIssue
from app.dto.ozon_economics import OzonCatalogProduct
from app.dto.ozon_margin import OzonMarginInputs, OzonMarginSnapshot
from app.ozon.margin_normalizer import day_margin
from tests.integrations import test_ozon_procurement_sheet as sheet_tests

DAY = date(2026, 12, 15)


def product(store="trusthome", article="001-07", sku="4000123456", product_id="2000123456"):
    return OzonCatalogProduct(
        id=f"ozon:{store}:{article}",
        store_slug=store,
        store_name=store.upper(),
        article=article,
        barcode=None,
        name="Тест",
        image_url=None,
        mp_sku=sku,
        mp_product_id=product_id,
    )


def economics(*, purchase, expenses, orders=1, advertising=0, buyout=100, price=500):
    inputs = OzonMarginInputs(
        seller_price=price,
        purchase=purchase,
        fulfillment=expenses,
        commission_amount=0,
        logistics_amount=0,
        storage_amount=0,
        acquiring_amount=0,
        team_amount=0,
        vat_amount=0,
        usn_amount=0,
    )
    snapshot = OzonMarginSnapshot(
        store_slug="trusthome",
        article="001-07",
        day=DAY,
        observed_at="2026-12-15T21:00:00+03:00",
        inputs=inputs,
        buyout_percent=buyout,
    )
    return day_margin(DAY, snapshot, orders, Decimal(advertising))


class ProcurementTests(IsolatedAsyncioTestCase):
    def setUp(self):
        from app.application.ozon_procurement import ProcurementService
        from app.dto.ozon_procurement import ProcurementItem

        self.item = ProcurementItem
        self.source = AsyncMock()

        self.google = sheet_tests.SheetsEmulator()
        from app.core.constants import OZON_PROCUREMENT

        self.google.cells[sheet_tests.TARGET][0] = list(OZON_PROCUREMENT.header)
        destination = sheet_tests.ProcurementDestination(
            document_id=sheet_tests.DOC, sheet_id=sheet_tests.TARGET
        )
        self.sheet = sheet_tests.OzonProcurementSheet(self.google, destination, self.google.publications)
        self.service = ProcurementService(self.source, self.sheet)

    async def export(self, *items, status="success"):
        return await self.publish(status, *items)

    # Тест-кейс: Заголовки и типы
    # allureid: 39e6f735-024f-4171-8d04-33c1c32f3fd2
    async def test_columns(self):
        """Тест-кейс: Заголовки и типы.
        Ожидается 13 значений в порядке образца и сохранение типов.
        """
        # Given
        item = self.item(
            has_margin_snapshot=True, product=product(), seller=Decimal("100.01"), drr=Decimal("12.34")
        )
        # When
        rows = await self.export(item, status="partial")
        # Then
        self.assertEqual(self.source.load.await_args.args[1], DAY)
        self.assertEqual(
            tuple(self.google.cells[sheet_tests.TARGET][0]),
            (
                "УчетнаяЗапись",
                "SKU",
                "product_id",
                "offer_id",
                "ЦенаСУчетомАкций",
                "ЦенаВитрины",
                "ЦенаСКартой",
                "ПроцентВыкупа",
                "Маржа",
                "ROI",
                "Маржинальность",
                "ПроцентСоинвеста",
                "ДРР",
            ),
        )
        self.assertEqual(
            tuple(rows[0]),
            (
                "ByTrustHome",
                4000123456,
                2000123456,
                "001-07",
                100.01,
                "—",
                "—",
                "—",
                "—",
                "—",
                "—",
                "—",
                12.34,
            ),
        )
        self.assertIn("missing_buyout", self.result.error)
        self.assertIn("trusthome F,L count=1", self.result.error)
        self.assertIn("trusthome G count=1", self.result.error)

    # Тест-кейс: Все кабинеты
    # allureid: 13d34642-8c33-4ead-a2ed-b09936182fae
    async def test_all_accounts(self):
        """Тест-кейс: Все кабинеты.
        Ожидается отдельная строка каждого из семи кабинетов.
        """
        # Given
        stores = [entry[0] for entry in sheet_tests.ACCOUNTS]
        items = tuple(
            self.item(
                has_margin_snapshot=True,
                product=product(store, "A-1", sku=str(8000 + i), product_id="7001"),
                drr=Decimal(i),
                seller=Decimal(price),
                economics=economics(purchase=100, expenses=20, orders=0, buyout=buyout),
            )
            for i, (store, _, price, buyout) in enumerate(sheet_tests.ACCOUNTS, 1)
        )
        # When
        rows = await self.export(*items, status="partial")
        # Then
        self.assertEqual(set(self.source.load.await_args.args[0]), set(stores))
        self.assertEqual(
            [(r[0], r[1], r[2], r[3], r[4], r[7], r[12]) for r in rows],
            [
                (name, 8001 + stores.index(store), 7001, "A-1", price, buyout, 1 + stores.index(store))
                for store, name, price, buyout in sorted(sheet_tests.ACCOUNTS)
            ],
        )

    # Тест-кейс: Неполные идентификаторы
    # allureid: 8005f529-a1ce-4d05-b51d-831f3eb1897a
    async def test_missing_sku(self):
        """Тест-кейс: Неполные идентификаторы.
        Ожидается прочерк вместо SKU с сохранением артикула и позиции цены.
        """
        # Given
        item = self.item(
            has_margin_snapshot=True,
            product=product(article="0005", sku=None, product_id="2233"),
            seller=Decimal(600),
            storefront=Decimal(500),
            card=Decimal(480),
            economics=economics(purchase=100, expenses=20),
        )
        # When
        rows = await self.export(item)
        # Then
        self.assertEqual(tuple(rows[0])[:5], ("ByTrustHome", "—", 2233, "0005", 600))

    # Тест-кейс: Нет ожидаемых выкупов
    # allureid: 41498eff-3bcc-4eb7-9f96-3de74de24517
    async def test_no_buyouts(self):
        """Тест-кейс: Нет ожидаемых выкупов.
        Ожидается сохранение процента выкупа при неопределённых показателях на штуку.
        """
        # Given
        daily = economics(purchase=100, expenses=20, orders=0, advertising=150, buyout=70)
        control = self.item(
            has_margin_snapshot=True,
            product=product(),
            seller=Decimal(500),
            storefront=Decimal(500),
            card=Decimal(480),
            economics=daily,
        )
        second = self.pending(economics=economics(purchase=100, expenses=20, orders=0))
        await self.publish("partial", control, replace(second, card=None))
        # When
        recovered = await self.service.recover(DAY, self.result.published_at)
        self.assertEqual(recovered.status, "partial")
        self.assertNotIn("products=2", recovered.error)
        rows = await self.export(control, second)
        # Then
        rows.sort(key=lambda row: row[0])
        self.assertEqual(daily.profit, -150)
        self.assertEqual(tuple(rows[0])[7:11], (70, "—", "—", "—"))
        self.assertIn("CPC", self.result.diagnostic)

    # Тест-кейс: Отрицательная маржа и нулевой СПП
    # allureid: ae0c936a-cd2f-4a5c-9993-f18186d9e7e7
    async def test_negative_margin(self):
        """Тест-кейс: Отрицательная маржа и нулевой СПП.
        Ожидается отрицательная экономика и числовой ноль без скидки.
        """
        # Given
        item = self.item(
            has_margin_snapshot=True,
            product=product(),
            seller=Decimal(500),
            storefront=Decimal(500),
            card=Decimal(480),
            economics=economics(purchase=200, expenses=350),
        )
        # When
        rows = await self.export(item)
        # Then
        self.assertEqual(tuple(rows[0])[8:12], (-50, -25, -10, 0))

    # Тест-кейс: Нулевая закупка
    # allureid: 0826046f-a531-49db-8cd1-0acc2eaa6c8d
    async def test_zero_purchase(self):
        """Тест-кейс: Нулевая закупка.
        Ожидается маржа и маржинальность без неопределённого ROI.
        """
        # Given
        daily = economics(purchase=0, expenses=400)
        # When
        rows = await self.export(
            self.item(
                has_margin_snapshot=True,
                product=product(),
                seller=Decimal(500),
                storefront=Decimal(500),
                card=Decimal(480),
                economics=daily,
            )
        )
        # Then
        self.assertEqual(tuple(rows[0])[8:11], (100, "—", 20))

    def complete(self, *, store="tris", article="0005", sku="7001", pid="2233", **updates):
        row = self.item(
            product=product(store, article, sku, pid),
            seller=Decimal(60),
            storefront=Decimal(40),
            card=Decimal(36),
            has_margin_snapshot=True,
            economics=economics(purchase=400, expenses=320, buyout=80, orders=5, price=800),
        )
        return replace(row, **updates)

    def pending(self, **updates):
        from app.core.constants import ProcurementAdReason
        from app.dto.ozon_procurement import ProcurementAd

        return self.complete(
            advertising=(ProcurementAd(store="tris", source="CPC", reason=ProcurementAdReason.PRELIMINARY),),
            **updates,
        )

    async def publish(self, status, *items):
        self.source.load.side_effect = None
        self.source.load.return_value = items
        self.result = await self.service.run(DAY)
        self.assertEqual(self.result.status, status, self.result.error)
        return self.google.read_rows("'ОзонRBM'")[1:]

    # Тест-кейс: ТРИС, 99 готовых из 100
    # allureid: 10ff8eef-a3d0-4246-b103-6b67c4866bbf
    async def test_hundredth_product(self):
        """Тест-кейс: ТРИС, 99 готовых из 100.
        Ожидается последовательное дополнение последней строки без изменений первых 99.
        """
        # Given
        controls = [self.complete(article=f"A{i:03}") for i in range(99)]
        last = self.complete(article="A099")
        # When
        first = await self.publish(
            "partial", *controls, replace(last, economics=None, has_margin_snapshot=False)
        )
        second = await self.publish("success", last, *reversed(controls))
        # Then
        self.assertEqual(len(first), 100)
        self.assertEqual(first[:-1], second[:-1])
        self.assertEqual(first[-1][4:12], [60, 40, 36, "—", "—", "—", "—", 33.3333])
        self.assertEqual(second[-1][4:12], [60, 40, 36, 80, 80, 20, 10, 33.3333])

    # Тест-кейс: Только ключи во всех семи магазинах
    # allureid: b2ef95ed-53f4-4e61-938f-92f618b19346
    async def test_only_keys(self):
        """Тест-кейс: Только ключи во всех семи магазинах.
        Ожидается семь точных ключей и 77 текстовых прочерков.
        """
        # Given
        await self.sheet.publish(sheet_tests.ProcurementSheetTests.table(10, day=sheet_tests.PREVIOUS))
        items = [
            self.item(product=product(store, "0005", None, None), drr_issue=ProcurementIssue.ORDERS)
            for store, *_ in sheet_tests.ACCOUNTS
        ]
        # When
        rows = await self.publish("partial", *items)
        # Then
        self.assertEqual(
            rows, [[name, "—", "—", "0005"] + ["—"] * 9 for _, name, *_ in sorted(sheet_tests.ACCOUNTS)]
        )
        self.assertIn("products=7", self.result.error)
        self.assertEqual(self.result.error.count(" M count=1"), 7)
        self.assertTrue(all(not any(row[:13]) for row in self.google.cells[sheet_tests.TARGET][8:11]))

    # Тест-кейс: Нет E при готовой экономике
    # allureid: d950ad0c-2a2f-4b0e-8339-6d433cb43d5f
    async def test_independent_economics(self):
        """Тест-кейс: Нет E при готовой экономике.
        Ожидается сохранение расчёта на исторической базе.
        """
        # Given
        item = self.complete(seller=None)
        # When
        rows = await self.publish("partial", item)
        # Then
        self.assertEqual(rows[0][4:12], ["—", 40, 36, 80, 80, 20, 10, "—"])

    # Тест-кейс: Неположительная E
    # allureid: ca1958ca-87a0-4b11-a46c-d6c1f5851892
    async def test_zero_seller(self):
        """Тест-кейс: Неположительная E.
        Ожидается нулевая цена и завершение с допустимыми пропусками.
        """
        # Given
        item = self.complete(seller=Decimal(0), economics=economics(purchase=100, expenses=20, orders=0))
        # When
        rows = await self.publish("success", item)
        # Then
        self.assertEqual(rows[0][4:12], [0, 40, 36, 100, "—", "—", "—", "—"])

    # Тест-кейс: Неопределённая причина
    # allureid: f39d6a80-a15d-4f9a-a609-0714f4a13e28
    async def test_unexplained_roi(self):
        """Тест-кейс: Неопределённая причина.
        Ожидается безопасная диагностика неизвестной причины и пропуск только ROI.
        """
        # Given
        item = self.complete()
        daily = item.economics.model_copy(update={"roi": None})
        # When
        rows = await self.publish("partial", replace(item, economics=daily))
        # Then
        self.assertEqual(rows[0][8:11], [80, "—", 10])
        self.assertIn("unknown", self.result.error)
        self.assertIn("J", self.result.error)

    # Тест-кейс: Нарушение даты расчёта
    # allureid: 4d9f13f8-42ae-4a3f-b5ae-082d8beeaef4
    async def test_wrong_day(self):
        """Тест-кейс: Нарушение даты расчёта.
        Ожидается отказ до публикации выборки с другой датой.
        """
        # Given
        item = self.complete()
        daily = item.economics.model_copy(update={"day": DAY + timedelta(days=1)})
        # When
        await self.publish("error", item, self.complete(article="another", economics=daily))
        # Then
        self.assertEqual(self.google.writes, 0)
        self.assertIn("content_mismatch", self.result.error)

    # Тест-кейс: Отсутствует обязательный артикул
    # allureid: 00496706-785f-4c39-a6c5-5fd3f2b726cf
    async def test_blank_key(self):
        """Тест-кейс: Отсутствует обязательный артикул.
        Ожидается отказ от замены при пустом артикуле.
        """
        # Given
        item = self.complete(article="  ")
        # When
        await self.publish("error", self.complete(), item)
        # Then
        self.assertEqual(self.google.writes, 0)
        self.assertIn("invalid_identity", self.result.error)

    # Тест-кейс: Приход полей в разное время
    # allureid: 932acaf5-4de5-44ef-a319-186269d7014a
    async def test_gradual_recovery(self):
        """Тест-кейс: Приход полей в разное время.
        Ожидается четыре последовательные версии и защита готовых данных.
        """
        # Given
        last = self.complete(
            seller=Decimal(1000),
            storefront=Decimal(800),
            card=Decimal(750),
            economics=economics(price=1000, purchase=400, expenses=300, orders=5, buyout=80, advertising=200),
        )
        first = self.pending(
            seller=None, storefront=None, card=None, has_margin_snapshot=False, economics=None
        )
        second = replace(first, seller=last.seller, storefront=last.storefront)
        control = self.complete(store="toyka")
        # When
        a, b, c = [
            await self.publish("partial", item, control)
            for item in (first, second, replace(second, has_margin_snapshot=True, economics=last.economics))
        ]
        d = await self.publish("success", last, control)
        snapshot = self.google.snapshot()
        await self.publish("success", first)
        # Then
        self.assertTrue(all(rows[0] == a[0] for rows in (b, c, d)))
        self.assertEqual(a[1][4:12], ["—"] * 8)
        self.assertEqual(b[1][4:12], [1000, 800, *["—"] * 5, 20])
        self.assertEqual(c[1][4:12], [1000, 800, "—", 80, "—", "—", "—", 20])
        self.assertEqual(d[1][4:12], [1000, 800, 750, 80, 250, 62.5, 25, 20])
        self.assertEqual(self.google.snapshot(), snapshot)
        self.assertEqual(self.google.swaps, 4)

    # Тест-кейс: Восстановление SKU
    # allureid: 6f2414c0-80d7-4ced-9689-b102918ba496
    async def test_recover_sku(self):
        """Тест-кейс: Восстановление SKU.
        Ожидается дополнение SKU по точному ключу.
        """
        # Given
        control = self.complete(store="toyka", sku="8001")
        first = await self.publish("partial", self.complete(sku=None, card=None), control)
        # When
        rows = await self.publish("success", control, self.complete())
        # Then
        self.assertEqual(rows[0], first[0])
        self.assertEqual(rows[1][:7], ["ТРИС", 7001, 2233, "0005", 60, 40, 36])
        self.assertIsInstance(rows[1][1], int)

    # Тест-кейс: Восстановление product_id
    # allureid: 1372a89f-020f-4a36-876f-58c6b7b655ef
    async def test_recover_product_id(self):
        """Тест-кейс: Восстановление product_id.
        Ожидается дополнение product_id и цен.
        """
        # Given
        control = self.complete(store="toyka", sku="8001")
        first = await self.publish(
            "partial", control, self.complete(pid=None, seller=None, storefront=None, card=None)
        )
        # When
        rows = await self.publish("success", self.complete(), control)
        # Then
        self.assertEqual(rows[0], first[0])
        self.assertEqual(rows[1][1:7], [7001, 2233, "0005", 60, 40, 36])
        self.assertEqual(rows[1][11], 33.3333)

    # Тест-кейс: Конфликт известного C
    # allureid: cedc93b0-94fc-43cd-8ac1-0074fa3a6ab6
    async def test_changed_product_id(self):
        """Тест-кейс: Конфликт известного C.
        Ожидается блокировка переноса при изменении известного product_id.
        """
        # Given
        control = self.complete(store="toyka", sku="8001", card=None)
        first = await self.publish("partial", self.complete(sku=None, card=None), control)
        # When
        rows = await self.publish(
            "partial",
            replace(control, card=Decimal(72), drr=Decimal(12)),
            self.complete(pid="9999", drr=Decimal(8)),
        )
        # Then
        self.assertEqual((rows[0][6], rows[0][12]), (72, 12))
        self.assertEqual(rows[1], first[1])
        self.assertRegex(self.result.error, r"identity_conflict [^;]*M count=1")

    # Тест-кейс: Конфликт известного B
    # allureid: 50c10686-ed0f-468d-b803-ce50374bf2ac
    async def test_changed_sku(self):
        """Тест-кейс: Конфликт известного B.
        Ожидается защита строки без записи при несовпадении SKU.
        """
        # Given
        first = await self.publish(
            "partial", self.complete(pid=None, seller=None, storefront=None, card=None)
        )
        writes = self.google.writes
        # When
        rows = await self.publish("partial", self.complete(sku="7002", drr=Decimal(11)))
        # Then
        self.assertEqual(rows, first)
        self.assertEqual(self.google.writes, writes)
        self.assertRegex(self.result.error, r"identity_conflict [^;]*M count=1")

    # Тест-кейс: Временное исчезновение
    # allureid: ddf90c34-d5a6-4cd8-8fb8-a7d8df18c451
    async def test_temporarily_missing(self):
        """Тест-кейс: Временное исчезновение.
        Ожидается сохранение исходного состава до возврата точного ключа.
        """
        # Given
        first = await self.publish("partial", self.complete(card=None))
        writes = self.google.writes
        # When
        rows = await self.publish("partial", self.complete(article="5", drr=Decimal(18)))
        # Then
        self.assertEqual(rows, first)
        self.assertEqual(self.google.writes, writes)
        self.assertIn("product_missing 2026-12-15 tris G,M count=1", self.result.error)

        async def late_confirmation(stores, day):
            from app.application.ozon_procurement import build_table

            table = build_table(day, (self.complete(drr=Decimal(9)),), await self.sheet.read(day))
            await self.sheet.publish(table)
            return (self.complete(article="5"),)

        self.source.load.side_effect = late_confirmation
        result = await self.service.run(DAY)
        self.assertEqual(result.status, "success")
        self.assertEqual(self.google.swaps, 2)
        self.assertEqual(
            await self.publish("success", self.complete()), [first[0][:6] + [36] + first[0][7:12] + [9]]
        )

    # Тест-кейс: Защита нулевого ДРР при дополнении цены
    # allureid: aa7cf8c1-0247-414c-a914-cbf8102ef0b7
    async def test_preserve_zero_drr(self):
        """Тест-кейс: Защита нулевого ДРР при дополнении цены.
        Ожидается обновление только G без замены известного M.
        """
        # Given
        initial = self.complete(
            seller=Decimal(500),
            storefront=Decimal(400),
            card=None,
            drr=Decimal(0),
            economics=economics(purchase=200, expenses=200, buyout=80, orders=5),
        )
        first = await self.publish("partial", initial)
        self.assertEqual(first[0][12], 0)
        self.assertNotIn(" M count", self.result.error)
        candidate = replace(initial, card=Decimal(380), drr=Decimal(9))
        # When
        rows = await self.publish("success", candidate)
        current = await self.sheet.read(DAY)
        await self.publish("success", candidate)
        # Then
        self.assertEqual(rows[0], first[0][:6] + [380] + first[0][7:])
        destination, checksum, published = self.google.publications.versions[current.token]
        self.assertEqual(destination, self.sheet.destination)
        self.assertEqual(checksum, current.checksum)
        self.assertEqual(published.dates[0].card, DAY)
        self.assertEqual(current, await self.sheet.read(DAY))
        self.assertEqual(self.google.swaps, 2)

    # Тест-кейс: Регрессия готовых полей
    # allureid: b072bb28-e3ce-4a56-872b-53dea21d90b8
    async def test_keep_regressed(self):
        """Тест-кейс: Регрессия готовых полей.
        Ожидается сохранение всех выданных чисел при ухудшении источников.
        """
        # Given
        first = await self.publish(
            "partial",
            self.complete(
                seller=Decimal(500),
                storefront=Decimal(500),
                card=None,
                economics=economics(purchase=200, expenses=350),
            ),
            self.complete(article="0006", card=None, economics=economics(purchase=0, expenses=400)),
        )
        # When
        rows = await self.publish(
            "success",
            self.complete(seller=None, card=Decimal(380)),
            self.complete(article="0006", economics=economics(purchase=0, expenses=450)),
        )
        # Then
        self.assertEqual(rows[0][4:12], [500, 500, 380, 100, -50, -25, -10, 0])
        self.assertEqual(first[0][7:], rows[0][7:])
        self.assertEqual(rows[1][8:11], [100, "—", 20])

    # Тест-кейс: Несогласованный СПП
    # allureid: d5cc0106-95c2-4057-aff2-981cf581883c
    async def test_conflicting_discount(self):
        """Тест-кейс: Несогласованный СПП.
        Ожидается согласование СПП с уже известной ценой.
        """
        # Given
        await self.publish("partial", self.complete(storefront=None, card=None))
        # When
        rows = await self.publish("partial", self.complete(seller=Decimal(80)))
        # Then
        self.assertEqual(rows[0][4:7], [60, 40, 36])
        self.assertEqual(rows[0][11], "—")
        self.assertIn("price_conflict", self.result.error)
        self.assertEqual((await self.publish("success", self.complete()))[0][11], 33.3333)

    # Тест-кейс: Несогласованный выкуп
    # allureid: 4560ab9f-3c92-4da7-8b8b-65d8e526dc8a
    async def test_conflicting_buyout(self):
        """Тест-кейс: Несогласованный выкуп.
        Ожидается согласование группы расчёта с выкупом и исторической базой.
        """
        # Given
        item = self.complete(
            seller=Decimal(1100),
            storefront=Decimal(800),
            card=Decimal(750),
            economics=economics(price=1000, purchase=400, expenses=300, orders=5, buyout=80, advertising=200),
        )
        await self.publish("partial", replace(item, card=None, advertising=self.pending().advertising))
        # When
        rows = await self.publish(
            "partial", replace(item, economics=economics(purchase=400, expenses=300, buyout=60))
        )
        # Then
        self.assertEqual(rows[0][6:11], [750, 80, "—", "—", "—"])
        self.assertIn("economics_conflict", self.result.error)
        self.assertEqual((await self.publish("success", item))[0][6:11], [750, 80, 250, 62.5, 25])

    # Тест-кейс: Ревизия сменилась на повторе
    # allureid: 968fac37-2089-4657-965b-61d7db464413
    async def test_revision_failure(self):
        """Тест-кейс: Ревизия сменилась на повторе.
        Ожидается защита версии от данных отклонённой попытки.
        """
        # Given
        from app.core.constants import ProcurementIssue
        from app.dto.ozon_procurement import ProcurementError

        await self.publish("partial", self.complete(storefront=None, card=None))
        saved = self.google.snapshot()
        self.source.load.reset_mock()
        self.source.load.side_effect = ProcurementError(ProcurementIssue.REVISION)
        # When
        result = await self.service.run(DAY)
        # Then
        self.assertEqual(result.status, "error")
        self.assertTrue(result.has_partial)
        self.assertEqual(self.source.load.await_count, 2)
        self.assertEqual(self.google.snapshot(), saved)
        rows = await self.publish("partial", self.complete(storefront=None))
        self.assertEqual(rows[0][4:7], [60, "—", 36])
        self.assertEqual(rows[0][11], "—")

    # Тест-кейс: Независимость отчётов
    # allureid: cbe372c4-9444-4e71-aa26-f0d309e545a2
    async def test_independent_reports(self):
        """Тест-кейс: Независимость отчётов.
        Ожидается неизменность истории, расчёта, отчёта и исходных листов.
        """
        # Given
        from copy import deepcopy

        from app.dto.ozon_prices import PriceValue
        from app.economics.ozon_price_calculator import discount_percent
        from app.economics.ozon_reports import daily
        from app.ozon.history_normalizer import observed_price
        from tests.infrastructure.test_ozon_procurement_repository import OBSERVED

        source = deepcopy([self.google.cells[key] for key in (0, 982581636)])
        for card, status in ((None, "partial"), (Decimal(36), "success")):
            price = PriceValue(
                amount=card, currency="RUB", received_at=OBSERVED, state="available" if card else "conflict"
            )
            item = self.complete(card=observed_price(price, DAY))
            before = daily(item.economics, 5).model_dump_json()
            # When
            rows = await self.publish(status, item)
            # Then
            self.assertEqual(observed_price(price, DAY), card)
            self.assertEqual(rows[0][6], card if card else "—")
            self.assertEqual(rows[0][11], round(float(discount_percent(item.seller, item.storefront)), 4))
            self.assertEqual(before, daily(item.economics, 5).model_dump_json())
            self.assertNotIn("—", before)
            self.assertEqual(source, [self.google.cells[key] for key in (0, 982581636)])


class ProcurementCompletenessTests(sheet_tests.ScheduledSheetCase):
    # Тест-кейс: Ошибка источника
    # allureid: 3498cf47-ab6a-48f0-ba8d-f6dd42e7bb46
    async def test_failure(self):
        """Тест-кейс: Ошибка источника.
        Ожидается отказ без записи, сохранение даты и безопасной причины.
        """
        # Given
        self.flow.service.source.load = AsyncMock(side_effect=RuntimeError("sensitive source data"))
        # When
        await self.flow.step()
        # Then
        await self.flow.assert_blocked("source_unavailable 2026-12-15 RuntimeError")

    # Тест-кейс: Пустая выборка
    # allureid: 6184b6c0-31c8-45ca-8b3e-f4ad331c0379
    async def test_empty(self):
        """Тест-кейс: Пустая выборка.
        Ожидается отказ без очистки опубликованной таблицы.
        """
        # Given
        self.flow.service.source.load = AsyncMock(return_value=())
        # When
        await self.flow.step()
        # Then
        await self.flow.assert_blocked("empty_catalog 2026-12-15")

    # Тест-кейс: Дубликат
    # allureid: 28c188ad-d387-4122-83b2-f2bd9db7a459
    async def test_duplicate(self):
        """Тест-кейс: Дубликат.
        Ожидается отказ от публикации при повторе ключа.
        """
        # Given
        await self.product(store="tris", article="A-1", product_id="7001", stock=1)
        await self.daily_price(store="tris", article="A-1", product_id="7001", seller=500)
        await self.margin(store="tris", article="A-1")
        (item,) = await self.repository().load(("tris",), DAY)
        self.flow.service.source.load = AsyncMock(return_value=(item, item))
        # When
        await self.flow.step()
        # Then
        await self.flow.assert_blocked("duplicate_product 2026-12-15")

    # Тест-кейс: Несколько причин в разных кабинетах
    # allureid: f727376e-9191-433a-b98a-6d00c17bc5e5
    async def test_multiple_failures(self):
        """Тест-кейс: три кабинета потеряли четыре источника.
        Ожидается точная диагностика всех пропусков без утечки данных строк и ключей.
        """
        # Given
        await self.seed_accounts(no_price={"tris", "gogol"}, no_margin={"toyka", "gogol"}, secret=True)
        self.flow.google.tokens = {False: ("SECRET-KEY", float("inf"))}
        # When
        await self.flow.step()
        # Then

        await self.flow.assert_partial(
            7,
            "missing_prices 2026-12-15 gogol",
            "missing_economics 2026-12-15 gogol",
            "missing_economics 2026-12-15 toyka",
            "missing_prices 2026-12-15 tris",
            "products=3",
        )
        state = await self.flow.state()
        for value in ("SECRET", "4567", "998877"):
            self.assertNotIn(value, state.error)

    # Тест-кейс: Недопустимый идентификатор при полных источниках
    # allureid: fbcf73db-7b36-414f-b722-68ed9d8d0a7a
    async def test_invalid_sku(self):
        """Тест-кейс: у товара с ценой и снимком указан SKU 12X.
        Ожидается отказ из-за идентификатора с сохранением прежней версии.
        """
        # Given
        await self.seed_accounts(invalid_sku="tris")
        # When
        await self.flow.step()
        # Then
        await self.flow.assert_blocked("invalid_identity 2026-12-15")


def account_test(store, missing):
    # Тест-кейс: восстановление одного кабинета при исправных остальных шести
    async def test(self):
        """Тест-кейс: за Y отсутствует один из источников кабинета или оба.
        Ожидается частичная запись всех семи кабинетов, затем полная версия.
        """
        # Given
        no_price = missing in ("prices", "both")
        no_margin = missing in ("economics", "both")
        await self.seed_accounts(no_price={store} if no_price else (), no_margin={store} if no_margin else ())
        errors = []
        if no_price:
            errors.append(f"missing_prices {DAY} {store}")
        if no_margin:
            errors.append(f"missing_economics {DAY} {store}")
        flow = self.flow
        # When
        retry = await flow.step()
        # Then
        await flow.assert_partial(7, *errors)
        initial = flow.google.cells[sheet_tests.TARGET][1:8]
        for row, (slug, name, price, buyout) in zip(initial, sorted(sheet_tests.ACCOUNTS), strict=True):
            no_e = slug == store and no_price
            no_h = slug == store and no_margin
            self.assertEqual(
                row,
                [
                    name,
                    4455,
                    7001,
                    "A-1",
                    *(["—"] * 3 if no_e else [price, price, price - 20]),
                    "—" if no_h else buyout,
                    "—",
                    "—",
                    "—",
                    "—" if no_e else 0,
                    "—",
                ],
            )
        self.assertEqual(retry, flow.now + timedelta(seconds=60))
        self.revision.return_value = ReportRevision((), uuid4())
        flow.now += timedelta(seconds=60)
        _, _, price, buyout = next(a for a in sheet_tests.ACCOUNTS if a[0] == store)
        if no_price:
            await self.full_price(
                store=store, article="A-1", product_id="7001", seller=price, storefront=price, card=price - 20
            )
        if no_margin:
            await self.margin(store=store, article="A-1", buyout=buyout)
        await flow.step()
        await flow.assert_published(7, swaps=2)
        self.assertEqual(
            [row[:13] for row in flow.google.cells[sheet_tests.TARGET][1:8]],
            [
                [name, 4455, 7001, "A-1", price, price, price - 20, buyout, "—", "—", "—", 0, "—"]
                for _, name, price, buyout in sorted(sheet_tests.ACCOUNTS)
            ],
        )
        self.assertEqual(
            [r.status for r in await flow.history()],
            ["success", "partial", "success"],
        )

    return test


for slug, failure in (
    # Тест-кейс: К4 · ByTrustHome · нет цен
    # allureid: a03a9ca1-cac2-4738-8c02-72dae2d4cd8f
    ("trusthome", "prices"),
    # Тест-кейс: К4 · ByTrustHome · нет снимка маржи
    # allureid: f6b5389b-7e93-4da9-a25c-5985cb51c318
    ("trusthome", "economics"),
    # Тест-кейс: К4 · ByTrustHome · нет обоих источников
    # allureid: e7f543be-13ec-4493-9f9d-774d2f1bb1b5
    ("trusthome", "both"),
    # Тест-кейс: К4 · Роккидо · нет цен
    # allureid: 76d1019c-e7a8-4365-92eb-c9a7efd806cb
    ("rockkiddo", "prices"),
    # Тест-кейс: К4 · Роккидо · нет снимка маржи
    # allureid: 7fcfc194-d4ff-41ff-a58d-f8f893bceaf8
    ("rockkiddo", "economics"),
    # Тест-кейс: К4 · Роккидо · нет обоих источников
    # allureid: 9f2c400a-4191-4010-9757-d3ec067b0107
    ("rockkiddo", "both"),
    # Тест-кейс: К4 · ХочуШар · нет цен
    # allureid: a4a6cd0f-0a2b-440c-b934-84debb73b90e
    ("rimili", "prices"),
    # Тест-кейс: К4 · ХочуШар · нет снимка маржи
    # allureid: 83df6aa0-ac80-4e0d-a8dd-59235228ba8f
    ("rimili", "economics"),
    # Тест-кейс: К4 · ХочуШар · нет обоих источников
    # allureid: 31ca61c5-a7af-452b-9b2f-3fee2abdbf17
    ("rimili", "both"),
    # Тест-кейс: К4 · ТРИС · нет цен
    # allureid: 0d824584-24b6-42e6-a9c6-34e205e0d1d9
    ("tris", "prices"),
    # Тест-кейс: К4 · ТРИС · нет снимка маржи
    # allureid: d6c48ea5-9e70-4fd0-9601-f211a33ee7ec
    ("tris", "economics"),
    # Тест-кейс: К4 · ТРИС · нет обоих источников
    # allureid: f7ef36ce-6b41-40a9-9e25-eeabc7d583e6
    ("tris", "both"),
    # Тест-кейс: К4 · Гоголь · нет цен
    # allureid: 2db38a03-42e4-4862-bc53-7c1e7e054873
    ("gogol", "prices"),
    # Тест-кейс: К4 · Гоголь · нет снимка маржи
    # allureid: 35bb35f2-699c-4672-abbd-6f40bf33e67a
    ("gogol", "economics"),
    # Тест-кейс: К4 · Гоголь · нет обоих источников
    # allureid: 44ce20cc-57b5-4cb1-8e5d-f22610c6c58c
    ("gogol", "both"),
    # Тест-кейс: К4 · Соколофф · нет цен
    # allureid: 462f8ce9-a131-4468-a5bd-f14ffbf4ca78
    ("sokoloff", "prices"),
    # Тест-кейс: К4 · Соколофф · нет снимка маржи
    # allureid: c74ca190-983b-4802-8c25-0754f0001117
    ("sokoloff", "economics"),
    # Тест-кейс: К4 · Соколофф · нет обоих источников
    # allureid: b93672a9-ce8a-4a21-aca9-bc644ea36aed
    ("sokoloff", "both"),
    # Тест-кейс: К4 · TOYKA · нет цен
    # allureid: 17e000eb-957e-4b71-bd13-a055f0d4ecf2
    ("toyka", "prices"),
    # Тест-кейс: К4 · TOYKA · нет снимка маржи
    # allureid: 0a0586db-5489-4ce4-9eb7-5e227ece318b
    ("toyka", "economics"),
    # Тест-кейс: К4 · TOYKA · нет обоих источников
    # allureid: 09a5f5f0-487c-42de-822a-29ac1de9409d
    ("toyka", "both"),
):
    setattr(ProcurementCompletenessTests, f"test_{slug}_missing_{failure}", account_test(slug, failure))
