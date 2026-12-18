from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

from sqlalchemy import select

from app.application.ozon_margin_service import OzonMarginService
from app.application.ozon_procurement import build_table
from app.core.constants import OZON_MARGIN, TIME, JobStatus
from app.dto.ozon_advertising import AdvertisingPeriod
from app.dto.ozon_cabinet import OzonBuyoutProduct, OzonBuyoutSnapshot, OzonCabinetValues
from app.dto.ozon_calendar import OzonCalendarJournal, OzonCalendarOverride
from app.dto.ozon_commissions import FboCommissionObservation, FboCommissionValue
from app.dto.ozon_logistics import LogisticsInputs, LogisticsPeriod, LogisticsSnapshot
from app.dto.ozon_margin import OzonMarginInputs, OzonMarginSnapshot
from app.dto.ozon_new_product_costs import OzonFboLocality
from app.dto.ozon_prices import PriceValue, PriceValues
from app.dto.ozon_storage import StoragePeriod, StorageSnapshot, StorageStoreSnapshot
from app.infrastructure.async_commissions_repository import AsyncCommissionsRepository
from app.infrastructure.async_database import table_for, upsert
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.async_storage_repository import AsyncStorageRepository
from app.infrastructure.orm import OrmBase, StockItemRecord, UnitEconomics1CSourceValueRecord
from app.infrastructure.ozon_cabinet_orm import OzonBuyoutDailyRecord, OzonCabinetRecord
from app.infrastructure.ozon_cabinet_repository import OzonCabinetRepository
from app.infrastructure.ozon_calendar_repository import records_table
from app.infrastructure.ozon_logistics_orm import OzonLogisticsDailyRecord, OzonLogisticsRunRecord
from app.infrastructure.ozon_margin_orm import OzonMarginDailyRecord
from app.infrastructure.ozon_margin_repository import OzonMarginRepository
from app.infrastructure.ozon_prices_orm import OzonPriceDailyRecord
from app.infrastructure.ozon_procurement_daily import BuyoutObservation
from app.infrastructure.ozon_procurement_orm import ProcurementDailyRecord
from tests.infrastructure import test_ozon_procurement_repository as fixtures

Y = date(2026, 12, 17)
D = Y + timedelta(days=1)
AT = datetime(2026, 12, 17, 12, tzinfo=TIME.moscow_timezone)
STORE = "tris"
ARTICLE = "0005"
PID = "7001"
REPORT = date(2026, 12, 14)


def buyout(
    day=Y,
    *,
    store=STORE,
    article=ARTICLE,
    received=8,
    returned=0,
    cancelled=2,
    unknown=0,
    fbo=10,
    cancelled_fbo=2,
    partial=False,
    version=3,
    shift=0,
):
    return OzonBuyoutSnapshot(
        store_slug=store,
        day=day,
        period_from=day - timedelta(days=30 - shift),
        period_to=day - timedelta(days=1 - shift),
        formula_version=version,
        observed_at=AT + (day - Y),
        state="partial" if partial else "available",
        missing_dates=(day - timedelta(days=14),) if partial else (),
        products=(
            OzonBuyoutProduct(
                article=article,
                received=received,
                returned=returned,
                cancelled=cancelled,
                unknown_cancelled=unknown,
                fbo_ordered=fbo,
                fbo_cancelled=cancelled_fbo,
                percent=100 * (received - returned) / (received + cancelled)
                if received + cancelled and not partial and not unknown
                else None,
            ),
        ),
    )


def snapshot(h=80, **changes):
    inputs = OzonMarginInputs(
        seller_price=1000,
        purchase=400,
        fulfillment=0,
        commission_amount=300,
        logistics_amount=0,
        storage_amount=0,
        acquiring_amount=0,
        team_amount=0,
        vat_amount=0,
        usn_amount=0,
    )
    return OzonMarginSnapshot(
        store_slug=STORE,
        article=ARTICLE,
        day=Y,
        observed_at=AT,
        buyout_percent=h,
        inputs=inputs.model_copy(update=changes),
    )


class DailyEconomicsTests(fixtures.ProcurementDatabaseCase):
    async def asyncSetUp(self):
        self.enterContext(
            patch.multiple(
                fixtures,
                DAY=Y,
                RUN=AT.replace(day=18, hour=5),
                OBSERVED=AT,
                WEEK=AdvertisingPeriod(start=Y - timedelta(days=6), end=Y),
            )
        )
        await super().asyncSetUp()
        async with self.db.transaction(write=True) as conn:
            tables = [
                t
                for name, t in OrmBase.metadata.tables.items()
                if name.startswith(
                    (
                        "ozon_storage_",
                        "ozon_logistics_",
                        "ozon_buyout_",
                        "ozon_fbo_commissions_",
                        "ozon_procurement_",
                    )
                )
                or name in ("ozon_cabinet_settings", "unit_economics_1c_source_values")
            ]
            await conn.run_sync(OrmBase.metadata.create_all, tables=tables)
        await self.product(store=STORE, article=ARTICLE, product_id=PID)
        await self.orders(Y - timedelta(days=7), store=STORE, article=ARTICLE)
        self.cabinet = OzonCabinetRepository(self.db)

    async def ordinary(self, data, *, original=None, overrides=()):
        await self.insert(
            table_for(OzonMarginDailyRecord),
            store_slug=STORE,
            article=ARTICLE,
            day=Y.isoformat(),
            observed_at=AT.isoformat(),
            payload=data.model_dump_json(),
        )
        if original or overrides:
            journal = OzonCalendarJournal(
                original=original or data, source=data, overrides=overrides, revision=3
            )
            await self.insert(
                records_table(),
                marketplace="OZON",
                store_slug=STORE,
                article=ARTICLE,
                day=Y.isoformat(),
                revision=3,
                payload_json=journal.model_dump_json(),
                updated_at=AT.isoformat(),
            )

    async def legacy(self, item):
        await self.insert(
            table_for(OzonBuyoutDailyRecord),
            store_slug=item.store_slug,
            day=item.day.isoformat(),
            payload=item.model_dump_json(),
        )

    async def settings(self, percent, day=Y):
        payload = OzonCabinetValues.model_validate(
            {
                "buyout": {"default_percent": percent},
                "expenses": {"acquiring_percent": 0, "vat_percent": 0, "usn_percent": 0},
            }
        )
        async with self.db.transaction(write=True) as db:
            await db.execute(
                upsert(
                    db,
                    table_for(OzonCabinetRecord),
                    dict(
                        store_slug=STORE,
                        revision=1,
                        payload=payload.model_dump_json(),
                        updated_at=(AT + (day - Y) - timedelta(hours=5)).isoformat(),
                        updated_by="test",
                    ),
                    ("store_slug",),
                )
            )

    async def closed_day(self, spend=0):
        await self.orders(Y, store=STORE, article=ARTICLE, fbo=5)
        if spend:
            await self.advertising(Y, spend, store=STORE, article=ARTICLE, at=AT + timedelta(days=1))
        value = PriceValue(amount=1000, received_at=AT.replace(hour=8), state="available", currency="RUB")
        prices = PriceValues(seller_price=value, black_price=value, green_price=value)
        await self.insert(
            table_for(OzonPriceDailyRecord),
            store_slug=STORE,
            offer_id=ARTICLE,
            product_id=PID,
            day=Y.isoformat(),
            first_payload=prices.model_dump_json(),
            last_payload=prices.model_dump_json(),
            complete=0,
            closed_at=None,
        )

    async def read_day(self):
        items = await self.repository().load((STORE,), Y)
        self.assertEqual(len(items), 1)
        return build_table(Y, items), items[0]

    async def report(self, day=REPORT, amount=120):
        period = StoragePeriod.for_day(day)
        observed = AT + (day - Y)
        product = StorageSnapshot(
            store_slug=STORE,
            article=ARTICLE,
            period=period,
            observed_at=observed,
            state="insufficient",
            expenses=amount,
            sold_units=10,
            returned_units=0,
            retained_units=10,
            per_unit=None,
            days=(),
            report_sha256="hash",
            report_days=(),
        )
        await AsyncStorageRepository(self.db).commit(
            StorageStoreSnapshot(store_slug=STORE, period=period, observed_at=observed, products=(product,))
        )

    async def missing_storage(self, **basis):
        await self.closed_day()
        await self.ordinary(snapshot(storage_amount=None, commission_amount=Decimal(280)))
        await self.report()
        await self.legacy(buyout(REPORT, **basis))

    # Тест-кейс: Комиссия FBO на паузе
    # allureid: 6aa26b14-d271-4e34-b204-3f6f698dbd72
    async def test_daily_commission(self):
        """Тест-кейс: ставка FBO в 09 неизвестна, в 10 равна нулю, в 11 меняется.
        Ожидается первая подтверждённая ставка 0%, независимая от ставок в D.
        """
        # Given
        await self.closed_day()
        await self.settings(None)
        await self.legacy(buyout().model_copy(update={"observed_at": AT.replace(hour=8)}))
        await self.report(amount=0)
        await self.legacy(buyout(REPORT))
        async with self.db.transaction() as conn:
            product_id = await conn.scalar(select(table_for(StockItemRecord).c.id))
        await self.insert(
            table_for(UnitEconomics1CSourceValueRecord),
            stock_item_id=product_id,
            purchase_price=400,
            fulfillment_cost=300,
            team_commission_percent=0,
            source_sheet_id=1,
            source_sheet_title="TRIS OZON",
            source_row=2,
            synced_at=AT.replace(hour=7).isoformat(),
        )
        repository = OzonMarginRepository(self.db)
        # When
        observed = []
        for hour, percent in [(9, None), (10, 0), (11, 12), (8, 15)]:
            now = AT.replace(hour=hour, day=18 if hour == 8 else 17)
            await AsyncCommissionsRepository(self.db).save(
                STORE,
                (
                    FboCommissionObservation(
                        offer_id=ARTICLE,
                        product_id=int(PID),
                        value=FboCommissionValue(
                            received_at=now,
                            percent=percent,
                            state="missing" if percent is None else "available",
                        ),
                    ),
                ),
            )
            if hour != 8:
                with patch("app.application.ozon_margin_service.datetime") as clock:
                    clock.now.return_value = now
                    await OzonMarginService(repository).capture(STORE)
                _, item = await self.read_day()
                observed.append(item.economics.inputs.commission_amount)
        await self.ordinary(snapshot(commission_amount=None, fulfillment=Decimal(300)))
        table, item = await self.read_day()
        # Then
        self.assertEqual(observed, [None, 0, 0])
        self.assertEqual(item.economics.inputs.commission_amount, 0)
        self.assertEqual(table.rows[0][8:11], (300, 75, 30))

    # Тест-кейс: Хранение за окно отчёта
    # allureid: 35ad67c8-9bce-47ec-8185-00cb513dbc4e
    async def test_storage_window(self):
        """Тест-кейс: 120 ₽ за десять FBO с двумя отменами, выкуп окна 75%.
        Ожидается 20 ₽ на единицу независимо от 80% за Y и нового отчёта D.
        """
        # Given
        await self.missing_storage(received=6)
        # When
        first = await self.read_day()
        await self.report(D, 594)
        second = await self.read_day()
        await self.settings(75, REPORT)
        await self.cabinet.save_buyout(buyout(REPORT, received=0, cancelled=0))
        await self.settings(90, D)
        third = await self.read_day()
        await self.cabinet.save_buyout(
            buyout(REPORT, partial=True, fbo=1, cancelled_fbo=1).model_copy(
                update={"observed_at": AT.replace(day=REPORT.day, hour=15)}
            )
        )
        fourth = await self.read_day()
        # Then
        for table, item in (first, second, third, fourth):
            self.assertEqual(item.economics.inputs.storage_amount, 20)
            self.assertEqual(table.rows[0][7:11], (80, 300, 75, 30))

    # Тест-кейс: Нулевая база хранения
    # allureid: c10497a0-8cca-4cc4-836b-8a2a8182c7fe
    async def test_zero_storage(self):
        """Тест-кейс: отменены все четыре FBO окна.
        Ожидается отдельная причина нулевой базы хранения.
        """
        # Given
        await self.missing_storage(received=6, fbo=4, cancelled_fbo=4)
        # When
        table, item = await self.read_day()
        # Then
        self.assertEqual(table.rows[0][7:11], (80, None, None, None))
        self.assertIsNotNone(item.economics_reason)
        self.assertEqual(item.economics_reason.name, "STORAGE_ZERO")
        self.assertEqual(table.status, JobStatus.PARTIAL)

    # Тест-кейс: Неизвестен выкуп для хранения
    # allureid: 9a0663c9-829b-41c9-a599-263792d16c63
    async def test_missing_storage_buyout(self):
        """Тест-кейс: недоступен выкуп за период хранения.
        Ожидается неизменное H и запрос процента именно для хранения.
        """
        # Given
        await self.missing_storage(received=0, cancelled=0)
        await self.settings(90, D)
        # When
        table, item = await self.read_day()
        # Then
        self.assertEqual(table.rows[0][7:11], (80, None, None, None))
        self.assertIsNotNone(item.economics_reason)
        self.assertEqual(item.economics_reason.name, "STORAGE_BUYOUT")
        self.assertEqual(table.status, JobStatus.PARTIAL)

    async def volume(self, article=ARTICLE, store=STORE, day=Y):
        observed = (AT + (day - Y) - timedelta(hours=1)).isoformat()
        period = LogisticsPeriod.for_day(day)
        await self.insert(
            table_for(OzonLogisticsDailyRecord),
            store_slug=store,
            day=day.isoformat(),
            article=article,
            period_from=period.start.isoformat(),
            period_to=period.end.isoformat(),
            observed_at=observed,
            payload=LogisticsSnapshot(
                store_slug=store,
                article=article,
                period=period,
                observed_at=observed,
                state="insufficient",
                inputs=LogisticsInputs(),
                actual_per_unit=None,
                modeled_per_unit=None,
                total_expenses=0,
                volume_l=1,
                ordered_units=0,
                paid_units=0,
                forward_units=0,
                reverse_units=0,
                handling_units=0,
                received_units=0,
                returned_units=0,
                retained_units=0,
                cancelled_units=0,
                pending_paid_units=0,
                unpaid_units=0,
                charges=(),
            ).model_dump_json(),
        )
        await self.insert(
            table_for(OzonLogisticsRunRecord),
            store_slug=store,
            day=day.isoformat(),
            attempted_at=observed,
            completed_at=observed,
        )

    def local(self):
        return patch.object(
            AsyncOrdersRepository,
            "fbo_localities",
            return_value={
                STORE: OzonFboLocality(period=LogisticsPeriod.for_day(Y), local=10, covered_days=30)
            },
        )

    # Тест-кейс: Тариф для паузы
    # allureid: 0b4807b4-210b-45a1-ae55-1e22a0096c9c
    async def test_paused_estimate(self):
        """Тест-кейс: при паузе известны литр и десять локальных отправлений.
        Ожидается логистика по тарифу, известная фактическая стоимость сохраняется.
        """
        # Given
        await self.closed_day()
        await self.ordinary(snapshot(logistics_amount=None, commission_amount=Decimal(200)))
        await self.volume()
        await self.product(store=STORE, article="control", product_id="42", stock=1)
        await self.margin(store=STORE, article="control", at=AT)
        # When
        with self.local():
            items = await self.repository().load((STORE,), Y)
        # Then
        self.assertEqual(items[0].economics.inputs.logistics_amount, Decimal("146.17"))
        self.assertIn(OZON_MARGIN.logistics_estimated, items[0].economics.issues)
        self.assertEqual(items[1].economics.inputs.logistics_amount, 0)
        self.assertEqual(build_table(Y, items).rows[0][8:11], (253.83, 63.46, 25.38))

    # Тест-кейс: Габариты чужого товара
    # allureid: 1954f947-81ee-45c1-b583-acf94c9858ec
    async def test_no_dimensions(self):
        """Тест-кейс: известны чужие или более поздние габариты.
        Ожидается пропуск логистики и всех трёх метрик.
        """
        # Given
        await self.closed_day()
        await self.ordinary(snapshot(logistics_amount=None))
        await self.volume("other")
        await self.volume(store="toyka")
        await self.volume(day=D)
        # When
        with self.local():
            table, item = await self.read_day()
        # Then
        self.assertEqual(table.rows[0][7:11], (80, None, None, None))
        self.assertIsNotNone(item.economics_reason)
        self.assertEqual(item.economics_reason.name, "LOGISTICS")
        self.assertEqual(table.status, JobStatus.PARTIAL)

    # Тест-кейс: Выкуп без снимка маржи
    # allureid: 1d40c8eb-8829-4732-bcc0-7b421759c258
    async def test_independent(self):
        """Тест-кейс: восемь доставлено, два возврата, две поздние отмены.
        Ожидается выкуп 60 без создания фиктивного снимка.
        """
        # Given
        await self.cabinet.save_buyout(buyout(returned=2))
        # When
        table, item = await self.read_day()
        # Then
        self.assertEqual(table.rows[0][4:], (None, None, None, 60, None, None, None, None))
        self.assertFalse(item.has_margin_snapshot)
        self.assertFalse(await OzonMarginRepository(self.db).read_history((STORE,), Y, Y))

    # Тест-кейс: Исключение соседних дней и артикулов
    # allureid: 3b58902b-c2dc-4d72-af80-9d710e526015
    async def test_identity(self):
        """Тест-кейс: на Y есть только другой магазин и артикул 5.
        Ожидается отсутствие выкупа 0005 и отдельные контрольные проценты.
        """
        # Given
        for data in (
            buyout(Y - timedelta(days=1), received=71, cancelled=29),
            buyout(D, received=72, cancelled=28),
            buyout(store="toyka", received=94, cancelled=6),
            buyout(article="5", received=83, cancelled=17),
        ):
            await self.legacy(data)
        await self.product(store="toyka", article=ARTICLE, stock=1)
        await self.product(store=STORE, article="5", stock=1)
        # When
        rows = build_table(Y, await self.repository().load((STORE, "toyka"), Y)).rows
        # Then
        self.assertEqual([(r.offer_id, r.buyout) for r in rows], [(ARTICLE, 94), (ARTICLE, None), ("5", 83)])

    async def reason(self, data, name):
        await self.legacy(data)
        table, item = await self.read_day()
        self.assertIsNone(table.rows[0].buyout)
        self.assertEqual(table.status, JobStatus.PARTIAL)
        self.assertIsNotNone(item.economics_reason)
        self.assertEqual(item.economics_reason.name, name)

    # Тест-кейс: Неактуальная версия выкупа
    # allureid: 349f769c-e877-49b2-963a-875c43f3a01d
    async def test_formula(self):
        """Тест-кейс: версия формулы 2.
        Ожидается причина отказа по версии.
        """
        # Given
        data = buyout(version=2)
        # When
        await self.reason(data, "FORMULA")
        # Then
        self.assertEqual((await self.cabinet.buyouts((STORE,), Y))[0].formula_version, 2)

    # Тест-кейс: Смещённое окно
    # allureid: 82550cf5-f884-43d3-b77c-71f47aaf82c6
    async def test_window(self):
        """Тест-кейс: 30 дней с включением Y.
        Ожидается отказ с указанием на смещение границ.
        """
        # Given
        data = buyout(shift=1)
        # When
        await self.reason(data, "WINDOW")
        # Then
        self.assertEqual((await self.cabinet.buyouts((STORE,), Y))[0].period_to, Y)

    # Тест-кейс: Неполное покрытие
    # allureid: 2f02bac0-a5e7-4f21-9582-c415fe386c3e
    async def test_coverage(self):
        """Тест-кейс: в окне выкупа пропущен один день.
        Ожидается пропуск H со ссылкой на неполное покрытие.
        """
        # Given
        data = buyout(partial=True)
        # When
        await self.reason(data, "COVERAGE")
        # Then
        self.assertEqual((await self.cabinet.buyouts((STORE,), Y))[0].missing_dates, data.missing_dates)

    # Тест-кейс: Неизвестная отмена без исходов
    # allureid: 5ccb40e1-94d5-4dc9-9be5-bec3af988cbd
    async def test_unknown(self):
        """Тест-кейс: неизвестная отмена при настройке 90%.
        Ожидается запрет подстановки H при отсутствии подтверждённых исходов.
        """
        # Given
        await self.settings(90)
        await self.closed_day()
        await self.ordinary(snapshot(h=None))
        await self.cabinet.save_buyout(buyout(received=0, cancelled=0, unknown=1))
        # When
        table, item = await self.read_day()
        # Then
        self.assertEqual(table.rows[0][7:11], (None,) * 4)
        self.assertIsNotNone(item.economics_reason)
        self.assertEqual(item.economics_reason.name, "UNKNOWN_CANCELLATION")

    # Тест-кейс: Неизвестная отмена и известные исходы
    # allureid: 1c5b839e-20e2-4c09-ac8b-4c9d834ac98d
    async def test_known(self):
        """Тест-кейс: одна неизвестная отмена и восемь подтверждённых исходов.
        Ожидается 62,5% без подстановки.
        """
        # Given
        await self.settings(90)
        await self.cabinet.save_buyout(buyout(received=6, returned=1, unknown=1))
        # When
        table, item = await self.read_day()
        # Then
        self.assertEqual(table.rows[0][7:11], (62.5, None, None, None))
        self.assertIsNotNone(item.economics_reason)
        self.assertEqual(item.economics_reason.name, "UNKNOWN_CANCELLATION")

    # Тест-кейс: Историческая настройка
    # allureid: f12dd4b1-88c1-4dec-8be4-28fffc4497ab
    async def test_default(self):
        """Тест-кейс: настройка Y изменилась в D.
        Ожидается 73% по зафиксированной дневной ставке.
        """
        # Given
        await self.settings(73)
        await self.cabinet.save_buyout(buyout(received=0, cancelled=0))
        await self.settings(90, D)
        # When
        table, _ = await self.read_day()
        # Then
        self.assertEqual(table.rows[0].buyout, 73)
        self.assertEqual((await self.cabinet.settings((STORE,)))[0].values.buyout.default_percent, 90)

    # Тест-кейс: Только текущая настройка
    # allureid: 02978f43-5546-45cd-8ab1-39ddd3871515
    async def test_no_default(self):
        """Тест-кейс: без исходов и сохранённой подстановки Y.
        Ожидается отказ от применения настройки D.
        """
        # Given
        await self.legacy(buyout(received=0, cancelled=0))
        for percent in (90, 75):
            await self.settings(percent, D)
            # When
            table, item = await self.read_day()
            # Then
            self.assertIsNone(table.rows[0].buyout)
            self.assertIsNotNone(item.economics_reason)
            self.assertEqual(item.economics_reason.name, "NO_SETTING")

    # Тест-кейс: Правка выкупа до нуля
    # allureid: 8d9174e9-38aa-442f-ab60-be80cdcd6e08
    async def test_override(self):
        """Тест-кейс: у снимка 75%, правка 0%, независимый выкуп 80%.
        Ожидается подтверждённый ноль, расходы рекламы не переносятся на единицу.
        """
        # Given
        await self.closed_day(150)
        await self.ordinary(
            snapshot(h=75), overrides=(OzonCalendarOverride(field="buyout_percent", value=0),)
        )
        await self.legacy(buyout())
        # When
        table, _ = await self.read_day()
        # Then
        self.assertEqual(table.rows[0][7:11], (0, None, None, None))
        self.assertEqual(table.status, JobStatus.SUCCESS)
        self.assertEqual(
            (await OzonMarginRepository(self.db).read_history((STORE,), Y, Y))[0].buyout_percent, 75
        )

    # Тест-кейс: Подтверждённый ноль выше независимого процента
    # allureid: a7183595-5125-4704-b01c-9cff01e12181
    async def test_snapshot(self):
        """Тест-кейс: в снимке ноль и независимо подтверждено 80%.
        Ожидается число 0 без замены.
        """
        # Given
        await self.closed_day()
        await self.ordinary(snapshot(h=0))
        await self.settings(90)
        await self.legacy(buyout())
        # When
        table, _ = await self.read_day()
        # Then
        self.assertEqual(table.rows[0][7:11], (0, None, None, None))
        self.assertEqual(table.status, JobStatus.SUCCESS)

    # Тест-кейс: Ошибка обновления выкупа
    # allureid: 69037796-b304-45fe-87b4-2a912ac49b2c
    async def test_timeout(self):
        """Тест-кейс: неудачная попытка после дневного расчёта.
        Ожидается прежний процент и прежнее время получения.
        """
        # Given
        await self.cabinet.save_buyout(buyout())
        await self.cabinet.fail_buyout(STORE, "TimeoutError")
        # When
        table, _ = await self.read_day()
        saved = (await self.cabinet.buyouts((STORE,), Y))[0]
        # Then
        self.assertEqual(table.rows[0].buyout, 80)
        self.assertEqual((saved.observed_at, saved.error), (AT, "TimeoutError"))
        # When
        await self.settings(90)
        await self.cabinet.save_buyout(
            buyout(partial=True, received=1).model_copy(update={"observed_at": AT.replace(hour=16)})
        )
        after, _ = await self.read_day()
        record = table_for(ProcurementDailyRecord).c
        async with self.db.transaction() as conn:
            payload = await conn.scalar(
                select(record.buyout_payload).where(
                    record.store_slug == STORE, record.article == ARTICLE, record.day == Y.isoformat()
                )
            )
        proof = BuyoutObservation.model_validate_json(payload)
        # Then
        self.assertEqual(after.rows[0].buyout, 80)
        self.assertEqual(
            (proof.observed_at, proof.applied.percent, proof.applied.received, proof.applied.cancelled),
            (AT, 80, 8, 2),
        )
        self.assertFalse(proof.applied.default_applied)

    # Тест-кейс: Независимый выкуп завершает расчёт
    # allureid: 9d6fe66a-450f-4613-8f99-769de999f7a6
    async def test_completion(self):
        """Тест-кейс: к пяти заказам и рекламе 200 получен выкуп 80%.
        Ожидается пересчёт с четырьмя выкупами и сохранением прежних чисел.
        """
        # Given
        from app.dto.ozon_procurement import ProcurementVersion

        await self.closed_day(200)
        await self.ordinary(snapshot(h=None))
        before, _ = await self.read_day()
        version = ProcurementVersion(
            day=Y, token="test", published_at=AT + timedelta(days=1), rows=before.rows, status=before.status
        )
        await self.legacy(buyout())
        # When
        after = build_table(Y, await self.repository().load((STORE,), Y), version)
        # Then
        self.assertEqual(after.rows[0][7:11], (80, 250, 62.5, 25))
        self.assertEqual(before.rows[0][:7], after.rows[0][:7])
        self.assertEqual(before.rows[0][-1], after.rows[0][-1])
        self.assertEqual(after.status, JobStatus.SUCCESS)

    # Тест-кейс: Корректировка закупки имеет приоритет
    # allureid: bd70ea75-8572-4f26-a34f-2db2d1c11f12
    async def test_purchase(self):
        """Тест-кейс: последняя закупка 410, исходная 400, правка 420.
        Ожидается 230 ₽ маржи при ROI 54,76 без изменения исходных данных.
        """
        # Given
        await self.closed_day(200)
        data = snapshot(purchase=Decimal(410))
        await self.ordinary(
            data, original=snapshot(), overrides=(OzonCalendarOverride(field="purchase", value=420),)
        )
        # When
        table, _ = await self.read_day()
        # Then
        self.assertEqual(table.rows[0][8:11], (230, 54.76, 23))
        self.assertEqual((await OzonMarginRepository(self.db).read_history((STORE,), Y, Y))[0], data)

    # Тест-кейс: Несовместимые затраты
    # allureid: 664f0a6d-40b7-4344-9531-d877e4a3aea1
    async def test_incompatible(self):
        """Тест-кейс: налог для цены 900, в последнем наблюдении цена 1000 без налога.
        Ожидается отказ смешивать зависимости.
        """
        # Given
        await self.closed_day()
        await self.ordinary(
            snapshot(vat_amount=None), original=snapshot(seller_price=Decimal(900), vat_amount=Decimal(90))
        )
        # When
        table, item = await self.read_day()
        # Then
        self.assertEqual(table.rows[0].seller, 1000)
        self.assertEqual(table.rows[0][7:11], (80, None, None, None))
        self.assertIsNotNone(item.economics_reason)
        self.assertEqual(item.economics_reason.name, "CONFLICT")
