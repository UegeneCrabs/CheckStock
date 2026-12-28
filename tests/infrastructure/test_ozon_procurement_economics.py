import asyncio
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

from sqlalchemy import select

from app.application.ozon_margin_service import OzonMarginService
from app.application.ozon_procurement import build_table
from app.core.constants import OZON_MARGIN, TIME, JobStatus
from app.dto.orders import OzonOrderDayState
from app.dto.ozon_advertising import AdvertisingPeriod
from app.dto.ozon_cabinet import (
    OzonBuyoutProduct,
    OzonBuyoutSnapshot,
    OzonCabinetExpenses,
    OzonCabinetValues,
    OzonEffectiveBuyout,
    OzonEffectiveParameters,
    OzonFboCostBasis,
)
from app.dto.ozon_calendar import OzonCalendarJournal, OzonCalendarOverride
from app.dto.ozon_commissions import FboCommissionObservation, FboCommissionValue
from app.dto.ozon_history import OzonHistoryQuery
from app.dto.ozon_logistics import LogisticsData, LogisticsInputs, LogisticsPeriod, LogisticsSnapshot
from app.dto.ozon_margin import OzonMarginInputs, OzonMarginSnapshot, OzonMarginSource
from app.dto.ozon_new_product_costs import OzonFboLocality
from app.dto.ozon_prices import PriceValue, PriceValues
from app.dto.ozon_procurement import ProcurementEvidence, ProcurementRow, ProcurementTable, RecoveryReport
from app.dto.ozon_storage import StorageData, StorageDay, StoragePeriod, StorageSnapshot, StorageStoreSnapshot
from app.economics import ozon_commissions, ozon_margin
from app.infrastructure.async_commissions_repository import AsyncCommissionsRepository
from app.infrastructure.async_database import table_for, upsert
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.async_storage_repository import AsyncStorageRepository
from app.infrastructure.economics_coverage_orm import ozon_order_days
from app.infrastructure.orm import (
    MarketplaceStockDailyHistoryRecord,
    OrmBase,
    SalesOrderLineRecord,
    StockItemRecord,
    UnitEconomics1CSourceValueRecord,
)
from app.infrastructure.ozon_cabinet_orm import OzonBuyoutDailyRecord, OzonCabinetRecord
from app.infrastructure.ozon_cabinet_repository import OzonCabinetRepository
from app.infrastructure.ozon_calendar_repository import records_table
from app.infrastructure.ozon_history_repository import OzonHistoryRepository
from app.infrastructure.ozon_logistics_orm import OzonLogisticsDailyRecord, OzonLogisticsRunRecord
from app.infrastructure.ozon_margin_orm import OzonMarginDailyRecord
from app.infrastructure.ozon_margin_repository import OzonMarginRepository
from app.infrastructure.ozon_prices_orm import OzonPriceDailyRecord
from app.infrastructure.ozon_procurement_daily import BuyoutObservation, MarginObservation
from app.infrastructure.ozon_procurement_orm import ProcurementDailyRecord, ProcurementRecoveryRecord
from app.infrastructure.ozon_storage_orm import OzonStorageDailyRecord
from app.ozon.history_normalizer import history_days
from app.ozon.price_normalizer import price_freshness
from tests.infrastructure import test_ozon_procurement_repository as fixtures
from tests.integrations import test_ozon_procurement_sheet as sheets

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
        self.assertEqual(table.rows[0][4:12], (None, None, None, 60, None, None, None, None))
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
        self.assertEqual(before.rows[0].coinvest, after.rows[0].coinvest)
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


class ProcurementStorageTests(fixtures.ProcurementDatabaseCase):
    day = date(2026, 12, 27)
    previous = day - timedelta(days=1)
    report = date(2026, 12, 21)
    observed = datetime(2026, 12, 27, 15, tzinfo=TIME.moscow_timezone)
    slot = datetime(2026, 12, 28, 5, tzinfo=TIME.moscow_timezone)

    async def asyncSetUp(self):
        asyncio.get_running_loop().set_debug(False)
        self.enterContext(
            patch.multiple(
                fixtures,
                DAY=self.day,
                RUN=self.slot,
                OBSERVED=self.observed,
                WEEK=AdvertisingPeriod(start=self.report, end=self.day),
            )
        )
        self.enterContext(patch.multiple(sheets, PREVIOUS=self.previous, YESTERDAY=self.day))
        await super().asyncSetUp()
        async with self.db.transaction(write=True) as db:
            await db.run_sync(
                OrmBase.metadata.create_all,
                tables=[
                    OrmBase.metadata.tables[name]
                    for name in (
                        "fulfillment_stock_daily_history",
                        "ozon_analytics_funnel_daily",
                    )
                ],
            )
        await self.product(store=STORE, article=ARTICLE, product_id="2233", sku="7001")
        self.flow = sheets.ScheduledSheet(self, self.db, self.repository())
        self.flow.now = self.slot - timedelta(days=1)
        self.flow.previous_success = self.flow.now.astimezone(UTC).isoformat()
        prior = ProcurementRow("ТРИС", 7001, 2233, "0005", 500, 400, 370, 90, 100, 50, 20, 20, 7)
        previous = ProcurementTable(day=self.previous, rows=(prior,))
        with patch.object(sheets.ProcurementSheetTests, "table", return_value=previous):
            await self.flow.setup()

    async def orders_window(self, *, fbs=False, age=40, gap=False, carried=False):
        first = self.day - timedelta(days=age)
        await self.insert(
            table_for(MarketplaceStockDailyHistoryRecord),
            store_slug=STORE,
            article=ARTICLE,
            marketplace="OZON",
            day=first.isoformat(),
            scheme="fbs" if fbs else "fbo",
            quantity=1,
            captured_at=(self.observed - timedelta(days=age)).isoformat(),
        )
        states = [
            OzonOrderDayState(
                store_slug=STORE,
                scheme=scheme,
                day=self.day - timedelta(days=n),
                listed=True,
                finalized=True,
                ok=True,
                attempted_at=self.slot,
            )
            for n in range(22, 30)
            for scheme in ("fbo", "fbs")
            if not (gap and n == 29 and scheme == "fbo")
        ]
        async with self.batch():
            for state in states:
                await self.insert(
                    ozon_order_days,
                    store_slug=STORE,
                    day=state.day.isoformat(),
                    scheme=state.scheme,
                    payload=state.model_dump_json(),
                )
            await self.orders(
                self.day,
                store=STORE,
                article=ARTICLE,
                fbo=0 if fbs else 4,
                fbs=(2 if carried else 4) if fbs else 0,
                amount=500 if carried else 1000,
            )
            await self.buyout_snapshot(STORE, ARTICLE, received=4 if carried else 1, partial=gap)
            if gap:
                await self.cabinet_defaults(STORE, 50)
        await self.advertising(self.day, 80 if carried else 40, store=STORE, article=ARTICLE, at=self.slot)

    async def margin_day(self, *, storage=None, overrides=(), carried=False):
        for day in (self.previous, self.day) if carried else (self.day,):
            at = self.observed + (day - self.day)

            def value(price, at=at):
                return PriceValue(amount=price, state="available", currency="RUB", received_at=at)

            if day == self.previous:
                prices = PriceValues(seller_price=value(500), black_price=value(400))
            elif carried:
                prices = PriceValues(green_price=value(370))
            else:
                prices = PriceValues(
                    seller_price=value(1000), black_price=value(1000), green_price=value(1000)
                )
            await self.insert(
                table_for(OzonPriceDailyRecord),
                store_slug=STORE,
                offer_id=ARTICLE,
                product_id="2233",
                day=day.isoformat(),
                first_payload=prices.model_dump_json(),
                last_payload=prices.model_dump_json(),
                complete=0,
                closed_at=self.slot.isoformat(),
            )
        data = OzonMarginSnapshot(
            store_slug=STORE,
            article=ARTICLE,
            day=self.day,
            observed_at=self.observed,
            buyout_percent=80 if carried else 50,
            inputs=OzonMarginInputs(
                seller_price=None if carried else 1000,
                purchase=400,
                fulfillment=50,
                commission_amount=None if carried else 100,
                logistics_amount=100,
                storage_amount=storage,
                acquiring_amount=0,
                team_amount=0,
                vat_amount=0,
                usn_amount=0,
            ),
        )
        await self.insert(
            table_for(OzonMarginDailyRecord),
            store_slug=STORE,
            article=ARTICLE,
            day=self.day.isoformat(),
            observed_at=self.observed.isoformat(),
            payload=data.model_dump_json(),
        )
        if overrides:
            journal = OzonCalendarJournal(original=data, source=data, overrides=overrides, revision=1)
            await self.insert(
                records_table(),
                marketplace="OZON",
                store_slug=STORE,
                article=ARTICLE,
                day=self.day.isoformat(),
                revision=1,
                payload_json=journal.model_dump_json(),
                updated_at=self.observed.isoformat(),
            )
        return data

    async def storage_report(
        self,
        *,
        day=report,
        other=0,
        partial=False,
        unknown=False,
        movements=False,
        cancelled=False,
        own=False,
    ):
        period = StoragePeriod.for_day(day)
        observed = self.slot.replace(hour=4) + (day - self.slot.date())

        def product(article, expenses, ordered, percent, *, missing=False, reversal=False, cancellations=0):
            dates = tuple(period.start + timedelta(days=n) for n in range(29 if missing else 30))
            charges = {dates[0]: expenses}
            if reversal:
                charges = {date(2026, 12, 3): 10, date(2026, 12, 4): -10}
            return StorageSnapshot(
                store_slug=STORE,
                article=article,
                period=period,
                observed_at=observed,
                state="partial" if missing else "insufficient",
                expenses=expenses,
                sold_units=0,
                returned_units=0,
                retained_units=0,
                per_unit=None,
                days=tuple(
                    StorageDay(
                        day=d, expenses=charges.get(d, 0), sold_units=0, returned_units=0, report_rows=1
                    )
                    for d in dates
                ),
                report_sha256="hash",
                report_days=dates,
            ).with_cost_basis(
                OzonFboCostBasis(ordered=ordered, cancelled=cancellations, buyout_percent=percent)
            )

        products = [
            product(
                ARTICLE,
                40 if own else 0,
                4 if own else int(cancelled),
                50,
                reversal=movements,
                cancellations=int(cancelled),
            )
        ]
        if other:
            products.extend(
                [
                    product("second", other - 20, 8, 75),
                    product("third", 20, 2 if unknown else 0, None, missing=partial),
                ]
            )
        await AsyncStorageRepository(self.db).commit(
            StorageStoreSnapshot(
                store_slug=STORE, period=period, observed_at=observed, products=tuple(products)
            )
        )

    async def history_point(self):
        query = OzonHistoryQuery(store=STORE, article=ARTICLE)
        evidence = await OzonHistoryRepository(self.db).load(query, self.day, self.slot.date())
        return history_days(query, AdvertisingPeriod(start=self.day, end=self.day), evidence)[0]

    async def publish(self, control=None):
        point = control or await self.history_point()
        (item,) = await self.repository().load(fixtures.STORES_OZON, self.day)
        await self.flow.step()
        self.assertEqual(self.flow.google.swaps, 1, (await self.flow.state()).error)
        row = self.flow.google.read_rows("'ОзонRBM'")[1]
        self.assertEqual(row[:4], ["ТРИС", 7001, 2233, "0005"])
        return point, item, row

    async def check_storage(self, result, storage=None, metrics=None, *, estimated=False):
        point, item, row = result
        daily = item.economics
        self.assertEqual(daily.inputs.storage_amount, storage)
        self.assertEqual(
            (daily.inputs.fulfillment, daily.inputs.advertising_amount, daily.expected_buyouts), (50, 20, 2)
        )
        self.assertEqual(point.storage_estimated, estimated)
        self.assertEqual(point.margin_rub, daily.profit)
        self.assertEqual(row[4:8], [1000, 1000, 1000, 50])
        self.assertEqual(row[11], 0)
        if metrics is not None:
            self.assertIsNone(item.economics_reason)
            self.assertEqual(point.margin_rub, metrics[0] * 2)
            self.assertEqual(row[8:11], metrics)
            if item.restorations:
                state = await self.flow.state()
                self.assertEqual(state.status, "success")
                self.assertEqual(state.last_success_at, self.slot.astimezone(UTC).isoformat())
                self.assertEqual(state.error, f"{self.day} products=0 carried=0 restored=1")
                self.assertTrue(await self.flow.sheet.published(self.day))
            else:
                await self.flow.assert_published(1)
        else:
            self.assertEqual(daily.missing, ("storage_amount",))
            self.assertIsNone(point.margin_rub)
            self.assertEqual(row[8:11], ["—"] * 3)
            await self.flow.assert_partial(1, "products=1", "missing_inputs", "I,J,K")
            error = (await self.flow.state()).error
            for reason in ("orders_incomplete", "advertising_pending", "missing_buyout"):
                self.assertNotIn(reason, error)
        self.assertEqual(row[12:], [2])

    # Тест-кейс: Ноль FBS при полном окне и нулевых днях хранения
    # allureid: 41b167d5-5984-46ab-8aaa-d7b4067cd768
    async def test_fbs_storage_zero(self):
        """Тест-кейс: за 30 подтверждённых дней есть только заказы FBS.
        Ожидается нулевое хранение без замены исходной ставки, ФФ вычтено один раз.
        """
        # Given
        await self.orders_window(fbs=True)
        await self.margin_day()
        await self.storage_report()
        # When
        result = await self.publish()
        # Then
        async with self.db.transaction() as db:
            raw = await db.scalar(select(table_for(OzonStorageDailyRecord).c.payload))
        self.assertIsNone(StorageSnapshot.model_validate_json(raw).per_unit)
        await self.check_storage(result, 0, [330, 82.5, 33])

    # Тест-кейс: Нет подтверждения FBO за левую границу окна
    # allureid: e16aa4e0-a720-4b37-8dc4-dcb66786cafa
    async def test_fbs_storage_gap(self):
        """Тест-кейс: FBO подтверждён только за последние 29 дней.
        Ожидается ожидание хранения при полной последней неделе.
        """
        # Given
        await self.orders_window(fbs=True, gap=True)
        await self.margin_day()
        await self.storage_report()
        # When
        result = await self.publish()
        # Then
        await self.check_storage(result)

    # Тест-кейс: Одна отменённая единица FBO за окно
    # allureid: 9b228150-d1e9-413e-8296-67bc5554f501
    async def test_cancelled_fbo_blocks_free_storage(self):
        """Тест-кейс: первый день окна содержит полностью отменённый FBO.
        Ожидается проверка количества до отмен, бесплатное хранение недоступно.
        """
        # Given
        await self.orders_window(fbs=True)
        await self.insert(
            table_for(SalesOrderLineRecord),
            store_slug=STORE,
            article=ARTICLE,
            marketplace="OZON",
            order_key="old",
            line_key="7001",
            scheme="fbo",
            quantity=1,
            cancelled_quantity=1,
            ordered_at="2026-11-28T00:00:00+03:00",
            synced_at=self.slot.isoformat(),
        )
        await self.margin_day()
        await self.storage_report(cancelled=True)
        # When
        result = await self.publish()
        # Then
        await self.check_storage(result)

    # Тест-кейс: Два ненулевых дня дают нулевую сумму
    # allureid: 997af2ac-d241-4ed1-a404-bace70c38a5e
    async def test_compensating_charges(self):
        """Тест-кейс: начисление и возврат по 10 ₽ в разные дни.
        Ожидается запрет бесплатного хранения, обе суммы остаются в отчёте.
        """
        # Given
        await self.orders_window(fbs=True)
        await self.margin_day()
        await self.storage_report(movements=True)
        # When
        result = await self.publish()
        # Then
        async with self.db.transaction() as db:
            raw = await db.scalar(select(table_for(OzonStorageDailyRecord).c.payload))
        report = StorageSnapshot.model_validate_json(raw)
        self.assertEqual([d.expenses for d in report.days if d.expenses], [10, -10])
        self.assertEqual(report.expenses, 0)
        await self.check_storage(result)

    # Тест-кейс: Средняя магазина на 21-й день
    # allureid: d15ccb8c-254a-41ad-a176-60dd215fbf6b
    async def test_recent_product_cutoff(self):
        """Тест-кейс: товару 21 день за Y и 22 на дату публикации.
        Ожидается оценка 120 / 6 = 20 ₽ с учётом строки без заказов.
        """
        # Given
        await self.orders_window(age=21)
        original = await self.margin_day()
        await self.storage_report(other=120)
        # When
        result = await self.publish()
        # Then
        self.assertEqual(
            (await OzonMarginRepository(self.db).read_history((STORE,), self.day, self.day))[0], original
        )
        await self.check_storage(result, 20, [310, 77.5, 31], estimated=True)

    # Тест-кейс: Средняя недоступна на 22-й день
    # allureid: f14eb02f-1361-4a6b-9b1e-7fb797b3e422
    async def test_old_product(self):
        """Тест-кейс: первому остатку 22 дня, расходы и знаменатель магазина известны.
        Ожидается пропуск I–K без пометки оценки.
        """
        # Given
        await self.orders_window(age=22)
        await self.margin_day()
        await self.storage_report(other=120)
        # When
        result = await self.publish()
        # Then
        await self.check_storage(result)

    # Тест-кейс: Последний отчёт загружен, но неполон
    # allureid: 57c596d8-57e9-47e3-8169-0ab9befab066
    async def test_incomplete_latest_report(self):
        """Тест-кейс: в актуальном отчёте у другой позиции 29 дат, прежняя средняя 15 ₽.
        Ожидается отказ от обеих оценок.
        """
        # Given
        await self.orders_window(age=12)
        await self.margin_day()
        await self.storage_report(day=date(2026, 12, 14), other=90)
        await self.storage_report(other=120, partial=True)
        # When
        result = await self.publish()
        # Then
        await self.check_storage(result)

    # Тест-кейс: Неизвестен выкуп третьей позиции отчёта
    # allureid: 1def8550-2bb1-4ba1-8877-e53c61cbbe10
    async def test_incomplete_denominator(self):
        """Тест-кейс: из 120 ₽ только для 100 ₽ известна база из шести выкупов.
        Ожидается отсутствие оценки при неполном знаменателе.
        """
        # Given
        await self.orders_window(age=12)
        await self.margin_day()
        await self.storage_report(other=120, unknown=True)
        # When
        result = await self.publish()
        # Then
        await self.check_storage(result)

    # Тест-кейс: Нулевое хранение из календаря
    # allureid: 3775661b-eec1-4783-9274-e2a1a2edaa08
    async def test_manual_zero_beats_current_report(self):
        """Тест-кейс: в журнале хранение 0 ₽ и закупка 410 ₽, в отчёте ставка 20 ₽.
        Ожидается применение обеих поправок с сохранением исходных сумм.
        """
        # Given
        await self.orders_window()
        await self.orders(date(2026, 12, 10), store=STORE, article=ARTICLE, fbo=4)
        overrides = (
            OzonCalendarOverride(field="storage_amount", value=0),
            OzonCalendarOverride(field="purchase", value=410),
        )
        original = await self.margin_day(storage=7, overrides=overrides)
        await self.storage_report(own=True)
        # When
        result = await self.publish()
        # Then
        async with self.db.transaction() as db:
            journal = OzonCalendarJournal.model_validate_json(
                await db.scalar(select(records_table().c.payload_json))
            )
        self.assertEqual((journal.original, journal.overrides), (original, overrides))
        self.assertEqual(result[1].economics.inputs.purchase, 410)
        await self.check_storage(result, 0, [320, 78.05, 32])

    async def save_margin_inputs(self, original, **fields):
        amended = original.model_copy(update={"inputs": original.inputs.model_copy(update=fields)})
        async with self.db.transaction(write=True) as db:
            await db.execute(
                table_for(OzonMarginDailyRecord).update().values(payload=amended.model_dump_json())
            )
        return amended

    async def additional_margin(self):
        staged = MarginObservation(
            observed_at=self.observed,
            source=OzonMarginSource(
                store_slug=STORE,
                article=ARTICLE,
                mp_product_id="2233",
                purchase_price=400,
                fulfillment_cost=50,
                team_commission_percent=0,
            ),
            expenses=OzonCabinetExpenses(acquiring_percent=0, vat_percent=0, usn_percent=0),
            synced_at=self.observed,
            default_percent=None,
        )
        await self.insert(
            table_for(ProcurementDailyRecord),
            store_slug=STORE,
            article=ARTICLE,
            product_id="2233",
            day=self.day.isoformat(),
            margin_payload=staged.model_dump_json(),
        )
        return staged

    # Тест-кейс: Совместимые снимки одной секунды
    # allureid: 35d1d786-bcec-4d9c-8248-468fc100b896
    async def test_simultaneous_inputs(self):
        """Тест-кейс: обычный снимок без комиссии и дополнительный без хранения и логистики.
        Ожидается объединение до полного расчёта без изменения обоих источников.
        """
        # Given
        await self.orders_window()
        await self.buyout_snapshot(STORE, ARTICLE, day=self.day, received=1, cancelled=1)
        full = await self.margin_day(storage=7)
        control = await self.history_point()
        stale = full.model_copy(update={"issues": (OZON_MARGIN.sources_stale,)})
        await self.save_margin_inputs(stale)
        (confirmed,) = await self.repository().load(fixtures.STORES_OZON, self.day)
        original = await self.save_margin_inputs(stale, commission_amount=None)
        staged = await self.additional_margin()
        await AsyncCommissionsRepository(self.db).save(
            STORE,
            (
                FboCommissionObservation(
                    offer_id=ARTICLE,
                    product_id=2233,
                    value=FboCommissionValue(received_at=self.observed, percent=10, state="available"),
                ),
            ),
        )
        # When
        result = await self.publish(control)
        # Then
        self.assertEqual(confirmed.economics.inputs.seller_price, 1000)
        self.assertEqual(confirmed.economics.inputs.commission_amount, 100)
        self.assertEqual(confirmed.economics.margin, 323)
        async with self.db.transaction() as db:
            self.assertEqual(
                await db.scalar(select(table_for(ProcurementDailyRecord).c.margin_payload)),
                staged.model_dump_json(),
            )
        self.assertEqual(
            (await OzonMarginRepository(self.db).read_history((STORE,), self.day, self.day))[0], original
        )
        inputs = result[1].economics.inputs
        self.assertEqual((inputs.commission_amount, inputs.logistics_amount), (100, 100))
        await self.check_storage(result, 7, [323, 80.75, 32.3])

        cached = self.cached_margin(staged, self.observed - timedelta(days=2), buyout=50)
        with self.subTest(logistics="actual"):
            await self.save_margin_inputs(cached, logistics_amount=Decimal(100), storage_amount=Decimal(7))
            (refreshed,) = await self.repository().load(fixtures.STORES_OZON, self.day)
            self.assertEqual(refreshed.economics.inputs.seller_price, 1000)
            self.assertEqual(refreshed.economics.inputs.commission_amount, 100)
            self.assertEqual(refreshed.economics.margin, 323)
        with self.subTest(logistics="estimated"):
            estimate = cached.model_copy(update={"issues": (*cached.issues, OZON_MARGIN.logistics_estimated)})
            await self.save_margin_inputs(estimate, logistics_amount=Decimal(125), storage_amount=Decimal(7))
            (pending,) = await self.repository().load(fixtures.STORES_OZON, self.day)
            self.assertIsNone(pending.economics.inputs.logistics_amount)
            self.assertNotIn(OZON_MARGIN.logistics_estimated, pending.economics.issues)
            self.assertIsNone(pending.economics.margin)

    # Тест-кейс: Подтверждённое архивом хранение
    # allureid: 2d265cfd-b988-41df-81c5-1052af172f83
    async def test_restored_storage_beats_estimate(self):
        """Тест-кейс: известно восстановленное хранение 7 ₽ при средней магазина 20 ₽.
        Ожидается сохранение подтверждения с одним восстановлением в сводке.
        """
        # Given
        await self.orders_window(age=12)
        full = await self.margin_day(storage=7)
        await self.storage_report(other=120)
        control = await self.history_point()
        original = await self.save_margin_inputs(full, storage_amount=None)
        op = RecoveryReport(
            day=self.day,
            stores=(STORE,),
            version="storage",
            request_hash="hash",
            additions=(
                ProcurementEvidence(
                    store_slug=STORE,
                    article=ARTICLE,
                    product_id="2233",
                    day=self.day,
                    field="storage_amount",
                    amount=7,
                    received_at=self.observed,
                    source="archive",
                ),
            ),
            rejected=(),
            rows=(),
        )
        await self.insert(
            table_for(ProcurementRecoveryRecord),
            operation=op.version,
            day=self.day.isoformat(),
            created_at=self.observed.isoformat(),
            payload=op.model_dump_json(),
        )
        # When
        result = await self.publish(control)
        # Then
        async with self.db.transaction() as db:
            self.assertEqual(
                await db.scalar(select(table_for(ProcurementRecoveryRecord).c.payload)), op.model_dump_json()
            )
        self.assertEqual(
            (await OzonMarginRepository(self.db).read_history((STORE,), self.day, self.day))[0], original
        )
        table = self.flow.publish.await_args.args[0]
        self.assertEqual(table.operations, ("storage",))
        self.assertIn("restored=1", table.summary)
        await self.check_storage(result, 7, [323, 80.75, 32.3])

    # Тест-кейс: Отчёт появился в D
    # allureid: e197fc92-c289-478a-b03b-5421033fc2b6
    async def test_future_report(self):
        """Тест-кейс: ни одного завершённого отчёта за Y и ранее, только FBS.
        Ожидается запрет применения нуля и средней из отчёта следующего дня.
        """
        # Given
        await self.orders_window(fbs=True, age=12)
        await self.margin_day()
        before = await self.history_point()
        await self.storage_report(day=self.slot.date(), other=120)
        # When
        result = await self.publish()
        # Then
        self.assertEqual(before, result[0])
        await self.check_storage(result)

    async def older_seller_price(self, received):
        table = table_for(OzonPriceDailyRecord)
        seller = PriceValue(amount=500, currency="RUB", state="available", received_at=received)
        previous = self.observed - timedelta(days=1)
        black = PriceValue(amount=400, currency="RUB", state="available", received_at=previous)
        payload = PriceValues(black_price=black).model_dump_json()
        async with self.db.transaction(write=True) as db:
            await db.execute(
                table.update()
                .where(table.c.day == self.previous.isoformat())
                .values(first_payload=payload, last_payload=payload)
            )
        older = PriceValues(seller_price=seller).model_dump_json()
        await self.insert(
            table,
            store_slug=STORE,
            offer_id=ARTICLE,
            product_id="2233",
            day=received.date().isoformat(),
            first_payload=older,
            last_payload=older,
            complete=0,
            closed_at=self.slot.isoformat(),
        )

    def cached_margin(self, staged, received, *, state="error", buyout=80):
        seller = PriceValue(
            amount=500,
            currency="RUB",
            state=state,
            received_at=received,
            attempted_at=self.observed,
        )
        prices = price_freshness(
            PriceValues(
                seller_price=seller,
                black_price=PriceValue(
                    amount=400,
                    currency="RUB",
                    state="error",
                    received_at=self.observed - timedelta(days=1),
                    attempted_at=self.observed,
                ),
                green_price=PriceValue(
                    amount=370, currency="RUB", state="available", received_at=self.observed
                ),
            ),
            self.observed,
        )
        rate = FboCommissionValue(received_at=self.observed, percent=10, state="available")
        data = ozon_margin.snapshot(
            staged.source,
            prices,
            ozon_commissions.snapshot(rate, prices.seller_price, self.observed),
            LogisticsData(),
            StorageData(),
            OzonEffectiveParameters(
                target_drr_percent=0,
                target_roi_percent=0,
                expenses=staged.expenses,
                buyout=OzonEffectiveBuyout(percent=buyout),
            ),
            self.observed,
        )
        self.assertEqual(data.seller_price_day, received.astimezone(TIME.moscow_timezone).date())
        self.assertEqual(data.issues, (OZON_MARGIN.sources_stale,))
        self.assertEqual((data.inputs.seller_price, data.inputs.commission_amount), (500, 50))
        return data

    async def check_without_published_seller(self, metrics=None):
        flow = sheets.ScheduledSheet(self, self.db, self.repository())
        flow.google.cells[sheets.TARGET][0] = sheets.HEADER[:12]
        result = await flow.service.run(self.day)
        self.assertEqual(result.status, JobStatus.PARTIAL, result.error)
        row = flow.google.read_rows("'ОзонRBM'")[1]
        self.assertEqual(row[4:], ["—", 400, 370, 80, *(metrics or ["—"] * 3), "—", 10], result.error)
        version = await flow.sheet.read(self.day)
        self.assertEqual(version.dates, ((None, self.previous, self.day),))
        self.assertIn("products=1 carried=1", result.error)
        self.assertIn(f"missing_prices {self.day} tris E,L count=1", result.error)
        self.assertIn(f"carried_price {self.day} tris F count=1", result.error)
        self.assertNotIn(" M count=", result.error)
        if metrics is None:
            self.assertIn(f"missing_inputs {self.day} tris I,J,K count=1", result.error)
        else:
            self.assertNotIn("missing_inputs", result.error)
        self.assertEqual(await flow.service.run(self.day), result)
        self.assertEqual(await flow.sheet.read(self.day), version)
        self.assertEqual(flow.google.swaps, 1)

    # Тест-кейс: Временные цены вне расчёта затрат
    # allureid: 6ddc5ba6-0f60-4ed7-a0d8-1ec7ffed8045
    async def test_carried_price_not_charged(self):
        """Тест-кейс: два заказа FBS, за Y есть G, последняя E в Y−1 или Y−2.
        Ожидается расчёт I–K только с подтверждённой ценой за Y, перенос только из Y−1 и независимый ДРР.
        """
        # Given
        await self.orders_window(fbs=True, carried=True)
        full = await self.margin_day(storage=0, carried=True)
        control = await self.history_point()
        (initial,) = await self.repository().load(fixtures.STORES_OZON, self.day)
        undated = await self.save_margin_inputs(
            full.model_copy(update={"issues": (OZON_MARGIN.sources_stale,)}),
            seller_price=Decimal(500),
            commission_amount=Decimal(50),
        )
        staged = await self.additional_margin()
        # When
        point, item, row = await self.publish(control)
        previous = await self.flow.sheet.read(self.day)
        await self.flow.service.run(self.day)
        # Then
        self.assertEqual(await self.flow.sheet.read(self.day), previous)
        self.assertEqual(previous.dates, ((self.previous, self.previous, self.day),))
        self.assertEqual(row[4:], [500, 400, 370, 80, "—", "—", "—", 20, 10])
        self.assertIsNone(point.margin_rub)
        self.assertIsNone(item.economics.inputs.team_amount)
        self.assertIsNone(item.economics.inputs.unallocated_amount)
        for daily in (initial.economics, item.economics):
            self.assertIsNone(daily.inputs.seller_price)
            self.assertIsNone(daily.inputs.commission_amount)
            self.assertIsNone(daily.margin)
            self.assertEqual((daily.inputs.storage_amount, daily.inputs.logistics_amount), (0, 100))
        await self.flow.assert_partial(
            1, "products=1 carried=2", f"missing_inputs {self.day} tris I,J,K count=1"
        )
        self.assertNotIn(" M count=", (await self.flow.state()).error)

        older = self.observed - timedelta(days=2)
        await self.older_seller_price(older)
        with self.subTest(source="no cache"):
            await self.save_margin_inputs(full)
            await self.check_without_published_seller()
        with self.subTest(source="cached Y-2"):
            cached = self.cached_margin(staged, older)
            await self.save_margin_inputs(cached, logistics_amount=Decimal(100), storage_amount=Decimal(0))
            await self.check_without_published_seller()
        for issues in ((), undated.issues):
            with self.subTest(source="legacy", issues=issues):
                legacy = undated.model_copy(update={"issues": issues})
                payload = legacy.model_dump_json(exclude={"seller_price_day"})
                async with self.db.transaction(write=True) as db:
                    await db.execute(table_for(OzonMarginDailyRecord).update().values(payload=payload))
                await self.check_without_published_seller()
        with self.subTest(source="confirmed Y"):
            midnight = self.observed.replace(hour=0).astimezone(UTC)
            fresh = self.cached_margin(staged, midnight, state="available")
            saved = await self.save_margin_inputs(
                fresh, logistics_amount=Decimal(100), storage_amount=Decimal(0)
            )
            await self.check_without_published_seller([-150, -37.5, -30])
            await self.save_margin_inputs(saved, acquiring_amount=None)
            await self.check_without_published_seller([-150, -37.5, -30])
            journal = OzonCalendarJournal(
                original=saved,
                source=saved,
                overrides=(OzonCalendarOverride(field="purchase", value=410),),
                revision=1,
            )
            await self.insert(
                records_table(),
                marketplace="OZON",
                store_slug=STORE,
                article=ARTICLE,
                day=self.day.isoformat(),
                revision=1,
                payload_json=journal.model_dump_json(),
                updated_at=self.observed.isoformat(),
            )
            await self.check_without_published_seller([-160, -39.02, -32])
