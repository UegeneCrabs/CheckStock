import asyncio
import tempfile
import unittest
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import select

from app.application.ozon_history import OzonHistoryService
from app.core.constants import OZON_CABINET
from app.dto.ozon_cabinet import OzonBuyoutProduct, OzonBuyoutSnapshot, OzonCabinetValues
from app.dto.ozon_calendar import OzonCalendarJournal, OzonCalendarOverride
from app.dto.ozon_commissions import FboCommissionValue
from app.dto.ozon_economics import OzonProductsQuery
from app.dto.ozon_history import OzonHistoryQuery
from app.dto.ozon_logistics import LogisticsPeriod, LogisticsSnapshot, LogisticsStoreSnapshot
from app.dto.ozon_prices import PriceValues
from app.economics.ozon_calculator import recalculate
from app.economics.ozon_target_prices import calculator_values
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_logistics_repository import AsyncLogisticsRepository
from app.infrastructure.async_storage_repository import AsyncStorageRepository
from app.infrastructure.economics_coverage_orm import ozon_order_days
from app.infrastructure.orm import OrmBase, SalesOrderLineRecord, UnitEconomics1CSourceValueRecord
from app.infrastructure.ozon_cabinet_orm import OzonBuyoutDailyRecord, OzonCabinetRecord
from app.infrastructure.ozon_calendar_repository import records_table
from app.infrastructure.ozon_commissions_orm import OzonFboCommissionCurrentRecord
from app.infrastructure.ozon_economics_repository import OzonEconomicsRepository
from app.infrastructure.ozon_history_repository import OzonHistoryRepository
from app.infrastructure.ozon_margin_orm import OzonMarginDailyRecord
from app.infrastructure.ozon_prices_orm import OzonPriceCurrentRecord
from tests.infrastructure.ozon_storage_fixture import StorageFixture, stamp
from tests.web.ozon_stock_fixture import temporary_postgres

D = date(2026, 12, 20)
R = date(2026, 12, 14)
DAY = timedelta(days=1)
AVG = Decimal("12.35")
TRUSTHOME = "2504770014"


class AfterMidnight(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 19, 21, 15, tzinfo=UTC).astimezone(tz)


class StorageMarginTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        asyncio.get_running_loop().set_debug(False)
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "storage.sqlite"
        self.db = AsyncDatabase(path=path, url=self.enterContext(temporary_postgres()))
        self.addAsyncCleanup(self.db.close)
        async with self.db.transaction(write=True) as conn:
            await conn.run_sync(OrmBase.metadata.create_all)
        self.enterContext(patch("app.ozon.tokens.has_performance_credentials", return_value=True))
        self.economics = OzonEconomicsRepository(self.db)
        self.addAsyncCleanup(self.economics.inbound.close)
        self.history = OzonHistoryService(OzonHistoryRepository(self.db))
        self.fx = StorageFixture(self.db)

    async def settings(self, default):
        values = OzonCabinetValues.model_validate(
            dict(
                buyout=dict(default_percent=default),
                expenses=dict(acquiring_percent=0, vat_percent=0, usn_percent=0),
            )
        )
        table = table_for(OzonCabinetRecord)
        async with self.db.transaction(write=True) as conn:
            await conn.execute(table.delete().where(table.c.store_slug == self.fx.store))
            await conn.execute(
                table.insert().values(
                    store_slug=self.fx.store,
                    revision=1,
                    payload=values.model_dump_json(),
                    updated_at=stamp(D).isoformat(),
                    updated_by="test",
                )
            )

    async def buyout(self, day, article, received, ordered=0, cancelled=0):
        snapshot = OzonBuyoutSnapshot(
            formula_version=OZON_CABINET.buyout_formula_version,
            store_slug=self.fx.store,
            day=day,
            period_from=day - 30 * DAY,
            period_to=day - DAY,
            state="available",
            observed_at=stamp(day),
            products=(
                OzonBuyoutProduct(
                    article=article,
                    fbo_ordered=ordered,
                    fbo_cancelled=cancelled,
                    received=received,
                    cancelled=received,
                    percent=50 if received >= 10 else None,
                ),
            ),
        )
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                table_for(OzonBuyoutDailyRecord)
                .insert()
                .values(store_slug=self.fx.store, day=day.isoformat(), payload=snapshot.model_dump_json())
            )

    async def current_sources(self, item, deliveries, fulfillment, buyout):
        await self.settings(buyout or None)
        if deliveries:
            await self.fx.order(D - 3 * DAY, quantity=deliveries, sold=deliveries)
            await self.buyout(D, self.fx.article, deliveries)
        now = stamp(D)
        source = dict(store_slug=self.fx.store, offer_id=self.fx.article, product_id="123")
        prices = PriceValues.model_validate(
            {
                key: dict(amount=1000, state="available", received_at=now)
                for key in ("seller_price", "black_price", "green_price")
            }
        )
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                table_for(UnitEconomics1CSourceValueRecord)
                .insert()
                .values(
                    stock_item_id=item,
                    purchase_price=400,
                    fulfillment_cost=fulfillment,
                    team_commission_percent=0,
                    source_sheet_id=1,
                    source_sheet_title="test",
                    source_row=1,
                    synced_at=now.isoformat(),
                )
            )
            await conn.execute(
                table_for(OzonPriceCurrentRecord).insert().values(**source, payload=prices.model_dump_json())
            )
            await conn.execute(
                table_for(OzonFboCommissionCurrentRecord)
                .insert()
                .values(
                    **source,
                    payload=FboCommissionValue(
                        percent=10, state="available", received_at=now
                    ).model_dump_json(),
                )
            )
        period = LogisticsPeriod.for_day(D)
        log = LogisticsSnapshot(
            store_slug=self.fx.store,
            article=self.fx.article,
            period=period,
            observed_at=now,
            state="available",
            inputs={},
            actual_per_unit=100,
            modeled_per_unit=100,
            total_expenses=100,
            cohorts=dict(
                completed_expenses=100,
                completed_units=1,
                retained_units=1,
                early_expenses=0,
                early_units=0,
                early_cancelled_units=0,
                pending_delivery_expenses=0,
                quantities_known=True,
            ),
            ordered_units=1,
            paid_units=1,
            forward_units=1,
            reverse_units=0,
            handling_units=1,
            received_units=1,
            returned_units=0,
            retained_units=1,
            confirmed_units=1,
            cancelled_units=0,
            pending_paid_units=0,
            unpaid_units=0,
            charges=(),
        )
        await AsyncLogisticsRepository(self.db).commit(
            LogisticsStoreSnapshot(store_slug=self.fx.store, period=period, observed_at=now, products=(log,))
        )

    async def seed(
        self,
        *,
        age=40,
        deliveries=0,
        fbs=4,
        fbo=0,
        cancelled=0,
        clock="12:00",
        coverage=None,
        report=None,
        report_day=R,
        storage=None,
        buyout=50,
        fulfillment=50,
        issues=(),
        ads=None,
        saved=True,
    ):
        item = await self.fx.product()
        if age is not None:
            await self.fx.stock(D - age * DAY)
        await self.fx.coverage(D - 29 * DAY, D + DAY, **(coverage or {}))
        if fbs:
            await self.fx.order(D, quantity=fbs, cancelled=cancelled if not fbo else 0, clock=clock)
        if fbo:
            await self.fx.order(D, "fbo", fbo, cancelled=cancelled, clock=clock)
        await self.fx.report(report_day, **(report or {}))
        await self.current_sources(item, deliveries, fulfillment, buyout)
        await self.fx.advertising(D, **(ads or {}))
        if saved:
            self.saved = await self.fx.snapshot(
                D, storage=storage, buyout=buyout, fulfillment=fulfillment, issues=issues
            )

    async def new_fbo(self, **kwargs):
        await self.seed(**(dict(age=7, fbs=0, fbo=4) | kwargs))

    async def card(self, today=D):
        q = OzonProductsQuery(
            stores=(self.fx.store,),
            article=self.fx.article,
            period_from=today - 14 * DAY,
            period_to=today - DAY,
        )
        [product] = (await self.economics.products(q, q.period_to, False, today=today)).products
        return product

    async def points(self, today=D + DAY):
        query = OzonHistoryQuery(store=self.fx.store, article=self.fx.article, days=14)
        return {p.date: p for p in (await self.history.history(query, today)).days}

    async def daily(self, today=D + DAY):
        product = await self.card(today)
        points = await self.points(today)
        return {d.day: (d, points[d.day]) for d in product.economics_7d.daily}

    async def read_both(self):
        card = await self.card()
        unit = recalculate(
            calculator_values(card).model_copy(
                update={"advertising_manual": True, "advertising_amount": Decimal(20)}
            )
        )
        return card, unit, (await self.daily())[D]

    def check_daily(self, pair, storage, profit, percent, *, estimated=False):
        day, point = pair
        self.assertEqual(day.inputs.storage_amount, storage)
        self.assertEqual((day.profit, day.margin_percent), (profit, percent))
        self.assertEqual((point.margin_rub, point.margin_percent), (profit, percent))
        self.assertEqual("storage_estimated" in day.issues, estimated)
        self.assertEqual(point.model_dump().get("storage_estimated"), estimated)
        if day.expected_buyouts:
            self.assertEqual("storage_amount" in day.missing, storage is None)

    def check(self, read, storage, profit, percent, *, fbs=False, estimated=False):
        card, unit, pair = read
        current = card.current_economics.calculation
        self.assertEqual(unit.storage_amount, storage)
        self.assertFalse(unit.storage_manual)
        self.assertEqual(current.inputs.storage_amount, storage)
        self.assertEqual(card.current_economics.day_profit, profit)
        self.assertEqual(current.margin_percent, percent)
        self.assertEqual(card.storage.model_dump().get("fbs_only_zero"), fbs)
        self.assertEqual(unit.model_dump().get("storage_fbs_only_zero"), fbs)
        self.assertEqual("storage_estimated" in current.issues, estimated)
        if fbs:
            self.assertIsNone(card.storage.snapshot.per_unit)
        estimate = card.new_product_costs.storage if card.new_product_costs else None
        self.assertEqual(estimate is not None, estimated)
        if storage is None:
            self.assertIn("storage_amount", unit.result.missing)
        if profit is not None:
            self.assertEqual(current.inputs.fulfillment, 50)
            self.assertEqual(current.margin, Decimal(330) - storage)
            self.assertEqual(unit.result.margin, current.margin)
        self.check_daily(pair, storage, profit, percent, estimated=estimated)

    def check_average(self, read):
        self.check(read, AVG, Decimal("635.30"), Decimal("31.77"), estimated=True)
        estimate = read[0].new_product_costs.storage
        self.assertEqual(
            (estimate.period.day, estimate.expenses, estimate.expected_units),
            (R, Decimal("30.868"), Decimal("2.5")),
        )

    async def override(self, **changes):
        journal = OzonCalendarJournal(
            original=self.saved,
            source=self.saved,
            overrides=tuple(OzonCalendarOverride(field=k, value=v) for k, v in changes.items()),
        )
        table = records_table()
        async with self.db.transaction(write=True) as conn:
            await conn.execute(table.delete().where(table.c.article == self.fx.article))
            await conn.execute(
                table.insert().values(
                    marketplace="OZON",
                    store_slug=self.fx.store,
                    article=self.fx.article,
                    day=D.isoformat(),
                    revision=1,
                    payload_json=journal.model_dump_json(),
                    updated_at=stamp(D).isoformat(),
                )
            )
        return journal.model_dump_json()

    async def inputs(self):
        async with self.db.transaction() as conn:
            return [
                tuple(await conn.execute(select(table)))
                for table in (
                    table_for(OzonMarginDailyRecord),
                    table_for(SalesOrderLineRecord),
                    records_table(),
                    OrmBase.metadata.tables["ozon_advertising_source_windows"],
                )
            ]

    # Тест-кейс: К1 · Новинка, 9 доставок FBS.
    # allureid: e26e44c2-2535-4a6b-8c05-cd7563352a72
    async def test_fbs_age_7_delivered_9(self):
        """Тест-кейс: К1 · Новинка, 9 доставок FBS.
        Ожидается следующий результат. 0 ₽ во всех расчётах, ФФ один раз, 660 ₽ за день и 33%.
        """
        # Given
        await self.seed(age=7, deliveries=9)
        # When
        read = await self.read_both()
        # Then
        self.check(read, 0, 660, 33, fbs=True)
        self.assertEqual(read[0].is_new, True)
        self.assertEqual(read[0].cabinet.buyout.default_applied, True)

    # Тест-кейс: К1 · Новинка, 10 доставок FBS.
    # allureid: 3f13540e-c693-402b-90ea-ea67c5f4a269
    async def test_fbs_age_7_delivered_10(self):
        """Тест-кейс: К1 · Новинка, 10 доставок FBS.
        Ожидается следующий результат. 0 ₽ во всех расчётах, ФФ один раз, 660 ₽ за день и 33%.
        """
        # Given
        await self.seed(age=7, deliveries=10)
        # When
        read = await self.read_both()
        # Then
        self.check(read, 0, 660, 33, fbs=True)
        self.assertEqual(read[0].is_new, True)
        self.assertEqual(read[0].cabinet.buyout.default_applied, False)

    # Тест-кейс: К1 · Новинка, 11 доставок FBS.
    # allureid: 3b3b176e-92f5-45bb-826b-1ba23af3a005
    async def test_fbs_age_7_delivered_11(self):
        """Тест-кейс: К1 · Новинка, 11 доставок FBS.
        Ожидается следующий результат. 0 ₽ во всех расчётах, ФФ один раз, 660 ₽ за день и 33%.
        """
        # Given
        await self.seed(age=7, deliveries=11)
        # When
        read = await self.read_both()
        # Then
        self.check(read, 0, 660, 33, fbs=True)
        self.assertEqual(read[0].is_new, True)
        self.assertEqual(read[0].cabinet.buyout.default_applied, False)

    # Тест-кейс: К1 · Обычный товар, 9 доставок FBS.
    # allureid: 1fbe03c2-b698-43a7-924a-6e0c9369e676
    async def test_fbs_age_40_delivered_9(self):
        """Тест-кейс: К1 · Обычный товар, 9 доставок FBS.
        Ожидается следующий результат. 0 ₽ во всех расчётах, ФФ один раз, 660 ₽ за день и 33%.
        """
        # Given
        await self.seed(age=40, deliveries=9)
        # When
        read = await self.read_both()
        # Then
        self.check(read, 0, 660, 33, fbs=True)
        self.assertEqual(read[0].is_new, False)
        self.assertEqual(read[0].cabinet.buyout.default_applied, True)

    # Тест-кейс: К1 · Обычный товар, 10 доставок FBS.
    # allureid: b4101e37-8f63-4da9-8290-3fe79b210374
    async def test_fbs_age_40_delivered_10(self):
        """Тест-кейс: К1 · Обычный товар, 10 доставок FBS.
        Ожидается следующий результат. 0 ₽ во всех расчётах, ФФ один раз, 660 ₽ за день и 33%.
        """
        # Given
        await self.seed(age=40, deliveries=10)
        # When
        read = await self.read_both()
        # Then
        self.check(read, 0, 660, 33, fbs=True)
        self.assertEqual(read[0].is_new, False)
        self.assertEqual(read[0].cabinet.buyout.default_applied, False)

    # Тест-кейс: К1 · Обычный товар, 11 доставок FBS.
    # allureid: 296dbee2-1817-438f-81a1-a552da9272f7
    async def test_fbs_age_40_delivered_11(self):
        """Тест-кейс: К1 · Обычный товар, 11 доставок FBS.
        Ожидается следующий результат. 0 ₽ во всех расчётах, ФФ один раз, 660 ₽ за день и 33%.
        """
        # Given
        await self.seed(age=40, deliveries=11)
        # When
        read = await self.read_both()
        # Then
        self.check(read, 0, 660, 33, fbs=True)
        self.assertEqual(read[0].is_new, False)
        self.assertEqual(read[0].cabinet.buyout.default_applied, False)

    # Тест-кейс: К1 · Заказ FBS полностью отменён.
    # allureid: fc72adfc-0541-4619-a329-cbc41c691888
    async def test_cancelled_fbs(self):
        """Тест-кейс: К1 · Заказ FBS полностью отменён.
        Ожидается следующий результат. Применяется ноль FBS, для прибыли остаются 4 заказа до отмен.
        """
        # Given
        await self.seed(cancelled=4)
        # When
        read = await self.read_both()
        # Then
        self.check(read, 0, 660, 33, fbs=True)
        self.assertEqual(read[2][0].orders, 4)

    # Тест-кейс: К1, К3 · Открытый день по Москве.
    # allureid: ffa22236-27cc-4ec2-aa6c-edb4b37e2481
    async def test_moscow_midnight(self):
        """Тест-кейс: К1, К3 · Открытый день по Москве.
        Ожидается следующий результат. Предварительный ноль и 660 ₽ относятся к новой московской дате.
        """
        # Given
        await self.seed(clock="00:01", coverage=dict(today=D))
        self.enterContext(patch("app.infrastructure.ozon_economics_repository.datetime", AfterMidnight))
        self.enterContext(patch("app.infrastructure.ozon_storage_costs_repository.datetime", AfterMidnight))
        # When
        card = await self.card()
        points = await self.points(D)
        # Then
        self.assertEqual(card.current_economics.day_profit, 660)
        self.assertTrue(card.storage.fbs_only_zero)
        self.assertEqual(points[D].orders_count, 4)
        self.assertEqual(points[D - DAY].orders_count, 0)
        self.assertIn("margin", points[D].partial_fields)
        self.check_daily((card.current_economics.calculation, points[D]), 0, 660, 33)

    # Тест-кейс: К1, К3 · Неизвестны затраты на ФФ.
    # allureid: 112d7336-4dd5-4c94-b216-a2b21dec7726
    async def test_unknown_fulfillment(self):
        """Тест-кейс: К1, К3 · Неизвестны затраты на ФФ.
        Ожидается следующий результат. Хранение 0 ₽, прибыль и процент пусты.
        """
        # Given
        await self.seed(fulfillment=None)
        # When
        read = await self.read_both()
        # Then
        self.check(read, 0, None, None, fbs=True)
        self.assertIn("fulfillment", read[2][0].missing)

    # Тест-кейс: К2 · Отменённый FBO выходит за левую границу.
    # allureid: d2a47213-465f-4e1c-9e41-3a4048aef6ae
    async def test_first_day_cancelled_fbo(self):
        """Тест-кейс: К2 · Отменённый FBO выходит за левую границу.
        Ожидается следующий результат. В D пропуск, на следующий день 0 ₽ и 660 ₽.
        """
        # Given
        await self.seed()
        await self.fx.order(D - 29 * DAY, "fbo", 1, cancelled=1, clock="00:00")
        await self.fx.order(D + DAY, quantity=4)
        await self.fx.advertising(D + DAY)
        await self.fx.snapshot(D + DAY)
        # When
        days = await self.daily(D + 2 * DAY)
        # Then
        self.check_daily(days[D], None, None, None)
        self.check_daily(days[D + DAY], 0, 660, 33)

    # Тест-кейс: К2, К7 · Будущий FBO не попадает в прошлое.
    # allureid: 9e9d6395-242e-4492-9219-fd9e58761e96
    async def test_future_fbo(self):
        """Тест-кейс: К2, К7 · Будущий FBO не попадает в прошлое.
        Ожидается следующий результат. В D ноль FBS, в D+1 он уже недоступен.
        """
        # Given
        await self.seed()
        await self.fx.order(D + DAY, "fbo", 1, cancelled=1, clock="00:00")
        await self.fx.order(D + DAY, quantity=3)
        await self.fx.advertising(D + DAY)
        await self.fx.snapshot(D + DAY)
        # When
        days = await self.daily(D + 2 * DAY)
        # Then
        self.check_daily(days[D], 0, 660, 33)
        self.check_daily(days[D + DAY], None, None, None)

    # Тест-кейс: К2 · FBO в конце дня расчёта.
    # allureid: e9c0c29b-a25e-4ea9-b893-998dacfd27d0
    async def test_end_of_day_fbo(self):
        """Тест-кейс: К2 · FBO в конце дня расчёта.
        Ожидается следующий результат. Ноль отключён уже в D при наличии FBS.
        """
        # Given
        await self.seed()
        await self.fx.order(D, "fbo", 1, clock="23:59")
        # When
        read = await self.read_both()
        # Then
        self.check(read, None, None, None)

    # Тест-кейс: К3, К4 · Окно без заказов у старого товара.
    # allureid: 736f3c5b-4274-49ce-837f-ce80af1dd63c
    async def test_no_orders_old_product(self):
        """Тест-кейс: К3, К4 · Окно без заказов у старого товара.
        Ожидается следующий результат. Хранение неизвестно, прибыль −40 ₽, процент пуст.
        """
        # Given
        await self.seed(fbs=0)
        # When
        card, unit, pair = await self.read_both()
        # Then
        self.assertFalse(card.storage.fbs_only_zero)
        self.assertIsNone(unit.storage_amount)
        self.check_daily(pair, None, -40, None)

    # Тест-кейс: К3 · Нет подтверждения FBO в первый день.
    # allureid: f74d99d7-a3dc-45f7-9853-d4658f3bc86f
    async def test_missing_first_fbo(self):
        """Тест-кейс: К3 · Нет подтверждения FBO в первый день.
        Ожидается следующий результат. Нет нуля FBS и расчётной прибыли при положительном выкупе.
        """
        # Given
        await self.seed(coverage=dict(missing=((D - 29 * DAY, "fbo"),)))
        # When
        read = await self.read_both()
        # Then
        self.check(read, None, None, None)

    # Тест-кейс: К3 · Разрыв покрытия FBS внутри окна.
    # allureid: 62801efa-1937-422f-b35b-4799c08eef55
    async def test_missing_inner_fbs(self):
        """Тест-кейс: К3 · Разрыв покрытия FBS внутри окна.
        Ожидается следующий результат. Нет нуля FBS и расчётной прибыли при положительном выкупе.
        """
        # Given
        await self.seed(coverage=dict(missing=((D - 12 * DAY, "fbs"),)))
        # When
        read = await self.read_both()
        # Then
        self.check(read, None, None, None)

    # Тест-кейс: К3 · Прошедший день остался открытым.
    # allureid: 1a778af7-da07-415f-9f70-e2380d1b7e95
    async def test_unclosed_yesterday(self):
        """Тест-кейс: К3 · Прошедший день остался открытым.
        Ожидается следующий результат. Нет нуля FBS и расчётной прибыли при положительном выкупе.
        """
        # Given
        await self.seed(coverage=dict(opened=((D - DAY, "fbo"),)))
        # When
        read = await self.read_both()
        # Then
        self.check(read, None, None, None)

    # Тест-кейс: К3 · Сегодня нет успешной выгрузки FBO.
    # allureid: 12fb864a-68c6-4c28-a483-6305ed55109d
    async def test_today_failed_fbo(self):
        """Тест-кейс: К3 · Сегодня нет успешной выгрузки FBO.
        Ожидается следующий результат. Нет нуля до успешного чтения второй схемы.
        """
        # Given
        await self.seed(coverage=dict(today=D, failed=((D, "fbo"),)))
        # When
        before = await self.card()
        old = await self.points(D)
        async with self.db.transaction(write=True) as conn:
            await conn.execute(ozon_order_days.delete().where(ozon_order_days.c.day == D.isoformat()))
        await self.fx.coverage(D, D, today=D)
        after = await self.card()
        points = await self.points(D)
        # Then
        self.assertFalse(before.storage.fbs_only_zero)
        self.assertIsNone(before.current_economics.day_profit)
        self.assertIsNone(old[D].margin_rub)
        self.assertTrue(after.storage.fbs_only_zero)
        self.check_daily((after.current_economics.calculation, points[D]), 0, 660, 33)

    # Тест-кейс: К3 · Сегодня нет успешной выгрузки FBS.
    # allureid: 420d388e-261b-4b4c-ae45-4ef6370cb620
    async def test_today_failed_fbs(self):
        """Тест-кейс: К3 · Сегодня нет успешной выгрузки FBS.
        Ожидается следующий результат. Нет нуля до успешного чтения второй схемы.
        """
        # Given
        await self.seed(coverage=dict(today=D, failed=((D, "fbs"),)))
        # When
        before = await self.card()
        old = await self.points(D)
        async with self.db.transaction(write=True) as conn:
            await conn.execute(ozon_order_days.delete().where(ozon_order_days.c.day == D.isoformat()))
        await self.fx.coverage(D, D, today=D)
        after = await self.card()
        points = await self.points(D)
        # Then
        self.assertFalse(before.storage.fbs_only_zero)
        self.assertIsNone(before.current_economics.day_profit)
        self.assertIsNone(old[D].margin_rub)
        self.assertTrue(after.storage.fbs_only_zero)
        self.check_daily((after.current_economics.calculation, points[D]), 0, 660, 33)

    # Тест-кейс: К3, К7 · Нет исходной загрузки заказов за D.
    # allureid: d0e526ee-3a1e-4ecb-b179-00493da7bcfa
    async def test_not_loaded(self):
        """Тест-кейс: К3, К7 · Нет исходной загрузки заказов за D.
        Ожидается следующий результат. Количество, выкупы и прибыль неизвестны.
        """
        # Given
        await self.seed(fbs=0, coverage=dict(missing=((D, "fbo"), (D, "fbs"))))
        await self.fx.order(D - DAY)
        # When
        day, point = (await self.daily())[D]
        # Then
        self.assertIsNone(day.orders)
        self.assertIsNone(day.expected_buyouts)
        self.assertIn("orders_count", day.missing)
        self.assertIsNone(point.orders_count)
        self.check_daily((day, point), None, None, None)

    # Тест-кейс: К3 · Нет отчёта на дату.
    # allureid: 1d090cc8-fc88-44df-a27d-b3d306ae73e5
    async def test_future_report(self):
        """Тест-кейс: К3 · Нет отчёта на дату.
        Ожидается следующий результат. Нет нуля FBS, в Юните и истории пропуск.
        """
        # Given
        await self.seed(report_day=D + DAY)
        # When
        read = await self.read_both()
        # Then
        self.check(read, None, None, None)

    # Тест-кейс: К3 · Нет строки артикула.
    # allureid: 26ee9244-6dd0-4a88-96a7-458eb3d629c9
    async def test_missing_row(self):
        """Тест-кейс: К3 · Нет строки артикула.
        Ожидается следующий результат. Нет нуля FBS, в Юните и истории пропуск.
        """
        # Given
        await self.seed(report=dict(omit=True))
        await self.fx.report(R - 7 * DAY)
        # When
        read = await self.read_both()
        # Then
        self.check(read, None, None, None)

    # Тест-кейс: К3 · Последний отчёт неполный.
    # allureid: 1a607e43-9fb5-47a3-b40a-5aa81f1bf31f
    async def test_partial_report(self):
        """Тест-кейс: К3 · Последний отчёт неполный.
        Ожидается следующий результат. Нет нуля FBS, в Юните и истории пропуск.
        """
        # Given
        await self.seed(report=dict(partial=True))
        await self.fx.report(R - 7 * DAY)
        # When
        read = await self.read_both()
        # Then
        self.check(read, None, None, None)

    # Тест-кейс: К3 · Положительное начисление без базы.
    # allureid: 9a941ffa-7338-467c-bad2-8793a7b34f63
    async def test_charge(self):
        """Тест-кейс: К3 · Положительное начисление без базы.
        Ожидается следующий результат. Нет нуля FBS, в Юните и истории пропуск.
        """
        # Given
        await self.seed(report=dict(charges=(20,)))
        # When
        read = await self.read_both()
        # Then
        self.check(read, None, None, None)

    # Тест-кейс: К3 · Кредитовая корректировка без базы.
    # allureid: 77846382-68b3-499b-b6fb-76059f457434
    async def test_credit(self):
        """Тест-кейс: К3 · Кредитовая корректировка без базы.
        Ожидается следующий результат. Нет нуля FBS, в Юните и истории пропуск.
        """
        # Given
        await self.seed(report=dict(charges=(-20,)))
        # When
        read = await self.read_both()
        # Then
        self.check(read, None, None, None)

    # Тест-кейс: К3 · Начисление перекрыто возвратом.
    # allureid: 19202f14-e5ed-4131-a288-054af086826f
    async def test_offsetting(self):
        """Тест-кейс: К3 · Начисление перекрыто возвратом.
        Ожидается следующий результат. Нет нуля FBS, в Юните и истории пропуск.
        """
        # Given
        await self.seed(report=dict(charges=(20, -20)))
        # When
        read = await self.read_both()
        # Then
        self.check(read, None, None, None)

    # Тест-кейс: К3, К7 · Неудачное обновление после полного отчёта.
    # allureid: b1d466e6-60d1-4ac0-ba89-388727b666eb
    async def test_failed_refresh(self):
        """Тест-кейс: К3, К7 · Неудачное обновление после полного отчёта.
        Ожидается следующий результат. Берётся отчёт 14.12, ошибка видна отдельно, 0 ₽.
        """
        # Given
        await self.seed()
        await AsyncStorageRepository(self.db).fail(self.fx.store, D - DAY, "failed")
        # When
        read = await self.read_both()
        # Then
        self.check(read, 0, 660, 33, fbs=True)
        self.assertTrue(read[0].storage.stale)
        self.assertEqual(read[0].storage.error, "failed")
        self.assertEqual(read[0].storage.report_period.day, R)

    # Тест-кейс: К4 · Нулевой процент выкупа при заказах.
    # allureid: c8e33fc1-0b77-4513-9108-3393b59e066b
    async def test_zero_percent(self):
        """Тест-кейс: К4 · Нулевой процент выкупа при заказах.
        Ожидается следующий результат. Прибыль −40 ₽, маржа и ROI отсутствуют, без оценки.
        """
        # Given
        await self.new_fbo(buyout=0)
        # When
        card = await self.card(D + DAY)
        points = await self.points()
        day = card.economics_7d.daily[-1]
        # Then
        self.assertEqual(day.expected_buyouts, 0)
        self.assertIsNone(day.margin)
        self.assertIsNone(day.roi)
        self.assertEqual(card.economics_7d.margin, -40)
        self.assertEqual(day.profit, -40)
        self.assertEqual(points[D].margin_rub, -40)
        self.assertIsNone(points[D].margin_percent)
        self.assertNotIn("storage_estimated", day.issues)
        self.assertFalse(points[D].storage_estimated)

    # Тест-кейс: К4 · Без заказов и снимка маржи.
    # allureid: eee89db0-5ad8-4167-81af-0049de753104
    async def test_zero_spend_no_snapshot(self):
        """Тест-кейс: К4 · Без заказов и снимка маржи.
        Ожидается следующий результат. Прибыль ровно 0 ₽, процент пуст.
        """
        # Given
        await self.seed(fbs=0, saved=False, ads=dict(amount=0))
        # When
        pair = (await self.daily())[D]
        # Then
        self.check_daily(pair, None, 0, None)

    # Тест-кейс: К4, К3 · Неизвестная реклама при нуле выкупов.
    # allureid: 4c55478f-af14-4aab-a200-40f3c29996ef
    async def test_missing_cpo(self):
        """Тест-кейс: К4, К3 · Неизвестная реклама при нуле выкупов.
        Ожидается следующий результат. Пропуск вместо нулевого расхода и прибыли.
        """
        # Given
        await self.seed(fbs=0, ads=dict(missing="cpo"))
        # When
        pair = (await self.daily())[D]
        # Then
        self.assertIn("advertising_spend", pair[0].missing)
        self.check_daily(pair, None, None, None)

    # Тест-кейс: К4, К1 · Неизвестный выкуп при FBS.
    # allureid: 41af87c4-5225-46c6-9377-729eddc30a73
    async def test_unknown_buyout(self):
        """Тест-кейс: К4, К1 · Неизвестный выкуп при FBS.
        Ожидается следующий результат. Ноль хранения не даёт выкуп или прибыль.
        """
        # Given
        await self.seed(buyout=None)
        # When
        pair = (await self.daily())[D]
        # Then
        self.assertIn("buyout_percent", pair[0].missing)
        self.check_daily(pair, 0, None, None)

    # Тест-кейс: К5, К1 · TRUSTHOME за три дня декабря.
    # allureid: a263e02f-45df-4762-b82c-7ff5cc57714d
    async def test_trusthome_synthetic(self):
        """Тест-кейс: К5, К1 · TRUSTHOME за три дня декабря.
        Ожидается следующий результат. 13 838,16 + 8 828,04 + 2 853,19 = 25 519,39 ₽.
        """
        # Given
        self.fx = StorageFixture(self.db, article=TRUSTHOME)
        await self.fx.product()
        await self.fx.coverage(D - 39 * DAY, D)
        await self.fx.report(R)
        examples = (
            (17, 19570, "2762.43", 8, "2161.84"),
            (18, 19570, "2762.43", 5, "1171.96"),
            (20, 19600, "2792.43", 5, "7146.81"),
        )
        for number, price, commission, orders, ads in examples:
            day = D.replace(day=number)
            await self.fx.order(day, quantity=orders)
            await self.fx.snapshot(
                day,
                seller_price=price,
                commission_amount=commission,
                buyout=100,
                purchase=14000,
                logistics_amount=500,
                fulfillment="307.57",
            )
            await self.fx.advertising(day, ads)
        before = await self.inputs()
        # When
        days = await self.daily()
        after = await self.inputs()
        # Then
        self.assertEqual(before, after)
        for number, profit, percent in [
            (17, "13838.16", "8.84"),
            (18, "8828.04", "9.02"),
            (20, "2853.19", "2.91"),
        ]:
            pair = days[D.replace(day=number)]
            self.check_daily(pair, 0, Decimal(profit), Decimal(percent))
            self.assertEqual(pair[0].inputs.fulfillment, Decimal("307.57"))
        self.assertEqual(sum(days[D.replace(day=i)][0].profit for i in (17, 18, 20)), Decimal("25519.39"))

    # Тест-кейс: К5, К3 · TRUSTHOME за 11 декабря без цен.
    # allureid: 62509685-f3bd-4c98-8359-2c5abec53211
    async def test_trusthome_prices_missing(self):
        """Тест-кейс: К5, К3 · TRUSTHOME за 11 декабря без цен.
        Ожидается следующий результат. Пропуск по ценам остаётся, хранение не мешает расчёту.
        """
        # Given
        self.fx = StorageFixture(self.db, article=TRUSTHOME)
        await self.fx.product()
        await self.fx.coverage(D - 39 * DAY, D)
        day = D.replace(day=11)
        await self.fx.report(R - 7 * DAY)
        await self.fx.order(day, quantity=1)
        await self.fx.advertising(day)
        await self.fx.snapshot(
            day, buyout=100, fulfillment="307.57", seller_price=None, acquiring_amount=None
        )
        await self.fx.snapshot(day - DAY)
        await self.fx.snapshot(day + DAY)
        # When
        product = await self.card(D + DAY)
        result = next(v for v in product.economics_7d.daily if v.day == day)
        points = await self.points()
        # Then
        self.assertIn(day.isoformat(), product.economics_7d.margin_coverage.missing_dates)
        self.assertIn("seller_price", result.missing)
        self.check_daily((result, points[day]), 0, None, None)

    # Тест-кейс: К8 · Средняя по всему магазину и одно округление.
    # allureid: f5529b3c-e9ef-4ad4-9ea9-a8dd5c489dca
    async def test_all_report_articles(self):
        """Тест-кейс: К8 · Средняя по всему магазину и одно округление.
        Ожидается следующий результат. 12,35 ₽ в Юните и марже, 635,30 ₽ за день.
        """
        # Given
        await self.new_fbo()
        await StorageFixture(self.db, "tris").report(R, later=True)
        # When
        read = await self.read_both()
        # Then
        self.check_average(read)

    # Тест-кейс: К8, К2 · Новинка со смешанными заказами.
    # allureid: 5d1a90b1-d390-496a-ae07-0f32e8604069
    async def test_mixed_cancelled(self):
        """Тест-кейс: К8, К2 · Новинка со смешанными заказами.
        Ожидается следующий результат. Средняя 12,35 ₽ вместо нуля, для прибыли учтены все 4 шт..
        """
        # Given
        await self.new_fbo(fbs=3, fbo=1, cancelled=1)
        # When
        read = await self.read_both()
        # Then
        self.check_average(read)

    # Тест-кейс: К8 · Последний день новизны.
    # allureid: c7d86482-a193-4998-af42-3e306789f2fa
    async def test_last_new_day(self):
        """Тест-кейс: К8 · Последний день новизны.
        Ожидается следующий результат. В D ещё 12,35 ₽ с пометкой оценки.
        """
        # Given
        await self.new_fbo(age=21)
        # When
        read = await self.read_both()
        # Then
        self.check_average(read)

    # Тест-кейс: К8 · Первый обычный день.
    # allureid: c7f4ec37-7346-41c6-97a1-094a42173a4c
    async def test_day_22(self):
        """Тест-кейс: К8 · Первый обычный день.
        Ожидается следующий результат. С 22 дней средняя отключена, в марже пропуск.
        """
        # Given
        await self.new_fbo(age=22)
        # When
        read = await self.read_both()
        # Then
        self.check(read, None, None, None)

    # Тест-кейс: К8, К3 · Возраст не установлен.
    # allureid: ef491525-deb8-449f-a8b8-0aa5f32437df
    async def test_unknown_age(self):
        """Тест-кейс: К8, К3 · Возраст не установлен.
        Ожидается следующий результат. Нет ни средней, ни нуля FBS.
        """
        # Given
        await self.seed(fbs=0, age=None)
        await self.fx.stock(D + DAY)
        # When
        product = await self.card()
        unit = recalculate(calculator_values(product))
        # Then
        self.assertIsNone(product.is_new)
        self.assertFalse(product.storage.fbs_only_zero)
        self.assertIsNone(unit.storage_amount)
        self.assertIn("storage_amount", unit.result.missing)

    # Тест-кейс: К8, К4 · Новинка без заказов с положительным остатком.
    # allureid: e81875cb-1973-46f1-800c-e523cb4c7c21
    async def test_no_orders_new(self):
        """Тест-кейс: К8, К4 · Новинка без заказов с положительным остатком.
        Ожидается следующий результат. В Юните 12,35 ₽, за день −40 ₽ без пометки оценки.
        """
        # Given
        await self.seed(fbs=0, age=7)
        # When
        card, unit, (day, point) = await self.read_both()
        # Then
        self.assertEqual(unit.storage_amount, AVG)
        self.assertFalse(card.storage.fbs_only_zero)
        self.assertEqual((day.expected_buyouts, day.profit, point.margin_rub), (0, -40, -40))
        self.assertIsNone(point.margin_percent)
        self.assertNotIn("storage_estimated", day.issues)
        self.assertFalse(point.storage_estimated)

    # Тест-кейс: К8, К3 · Неизвестна база другой строки.
    # allureid: 0ff06897-0b5c-4e40-bd7d-c2c2af45f7f2
    async def test_unknown_report_basis(self):
        """Тест-кейс: К8, К3 · Неизвестна база другой строки.
        Ожидается следующий результат. Средняя недоступна, пропуск в расчёте.
        """
        # Given
        await self.new_fbo(report=dict(unknown=True))
        # When
        read = await self.read_both()
        # Then
        self.check(read, None, None, None)

    # Тест-кейс: К8, К3 · Нет положительной базы.
    # allureid: faf8dfdb-3bbc-4ac9-ba27-4b7b32b23064
    async def test_empty_report_basis(self):
        """Тест-кейс: К8, К3 · Нет положительной базы.
        Ожидается следующий результат. Средняя недоступна, пропуск в расчёте.
        """
        # Given
        await self.new_fbo(report=dict(empty=True))
        # When
        read = await self.read_both()
        # Then
        self.check(read, None, None, None)

    # Тест-кейс: К8, К3 · Неполный отчёт для средней.
    # allureid: e820b196-7f10-4dbc-845f-53fc72edd944
    async def test_partial_report_basis(self):
        """Тест-кейс: К8, К3 · Неполный отчёт для средней.
        Ожидается следующий результат. Средняя недоступна, пропуск в расчёте.
        """
        # Given
        await self.new_fbo(report=dict(partial=True))
        await self.fx.report(R - 7 * DAY)
        # When
        read = await self.read_both()
        # Then
        self.check(read, None, None, None)

    # Тест-кейс: К8, К7 · Восстановление по периоду отчёта.
    # allureid: d015df47-44be-4345-afec-75ae3ba64d85
    async def test_restore_basis(self):
        """Тест-кейс: К8, К7 · Восстановление по периоду отчёта.
        Ожидается следующий результат. Средняя из исторической базы, текущая настройка не влияет.
        """
        # Given
        await self.new_fbo(report=dict(restore=True))
        await self.buyout(R, "B", 10, 4, 1)
        await self.fx.report(D + DAY, later=True, own_orders=4)
        await self.settings(80)
        before = await self.inputs()
        # When
        first = await self.daily(D + 2 * DAY)
        await self.settings(90)
        second = await self.daily(D + 2 * DAY)
        # Then
        self.assertEqual(before, await self.inputs())
        for results in (first, second):
            self.check_daily(results[D], AVG, Decimal("635.30"), Decimal("31.77"), estimated=True)

    # Тест-кейс: К7, К8 · Сохранённая база отчёта для прошлой даты.
    # allureid: d3d25c45-401b-490b-a8b8-135755da641f
    async def test_saved_basis(self):
        """Тест-кейс: К7, К8 · Сохранённая база отчёта для прошлой даты.
        Ожидается следующий результат. Для D остаются 12,35 ₽, для D+1 берётся 20 ₽.
        """
        # Given
        await self.new_fbo(cancelled=4)
        await self.fx.order(D + DAY, "fbo")
        await self.fx.snapshot(D + DAY)
        await self.fx.advertising(D + DAY)
        await self.fx.report(D + DAY, later=True, own_orders=4)
        await self.settings(80)
        before = await self.inputs()
        # When
        first = await self.daily(D + 2 * DAY)
        await self.settings(90)
        second = await self.daily(D + 2 * DAY)
        # Then
        self.assertEqual(before, await self.inputs())
        for results in (first, second):
            self.check_daily(results[D], AVG, Decimal("635.30"), Decimal("31.77"), estimated=True)
            self.check_daily(results[D + DAY], 20, 620, 31, estimated=True)

    # Тест-кейс: К8, К6 · Средняя численно равна нулю.
    # allureid: ac57c577-a2b2-41f4-804d-dfdfd22396f1
    async def test_estimated_zero(self):
        """Тест-кейс: К8, К6 · Средняя численно равна нулю.
        Ожидается следующий результат. 0 ₽ отмечены как средняя, признак FBS выключен.
        """
        # Given
        await self.new_fbo(report=dict(free=True))
        # When
        read = await self.read_both()
        # Then
        self.check(read, 0, 660, 33, estimated=True)

    # Тест-кейс: К3, К8 · Положительная сумма по товару.
    # allureid: 76451347-b473-41d1-b92c-1d3067643c44
    async def test_positive_fact(self):
        """Тест-кейс: К3, К8 · Положительная сумма по товару.
        Ожидается следующий результат. Учтено 5 ₽, прибыль 650 ₽ без оценки.
        """
        # Given
        await self.new_fbo(age=10, storage=5, report=dict(own_orders=4, charges=(10,)))
        # When
        read = await self.read_both()
        # Then
        self.check(read, 5, 650, Decimal("32.5"))
        self.assertEqual(read[0].storage.snapshot.per_unit, 5)

    # Тест-кейс: К3, К8 · Подтверждённый ноль по товару.
    # allureid: 699d4c63-9937-4007-970c-0f3641a20183
    async def test_zero_fact(self):
        """Тест-кейс: К3, К8 · Подтверждённый ноль по товару.
        Ожидается следующий результат. Учтено 0 ₽, прибыль 660 ₽ без оценки.
        """
        # Given
        await self.new_fbo(age=10, storage=0, report=dict(own_orders=4, charges=(0,)))
        # When
        read = await self.read_both()
        # Then
        self.check(read, 0, 660, Decimal("33"))
        self.assertEqual(read[0].storage.snapshot.per_unit, 0)

    # Тест-кейс: К3, К8 · Кредитовая сумма по товару.
    # allureid: 69c283d4-012c-4936-9089-4faef2a1579c
    async def test_negative_fact(self):
        """Тест-кейс: К3, К8 · Кредитовая сумма по товару.
        Ожидается следующий результат. Учтено -5 ₽, прибыль 670 ₽ без оценки.
        """
        # Given
        await self.new_fbo(age=10, storage=-5, report=dict(own_orders=4, charges=(-10,)))
        # When
        read = await self.read_both()
        # Then
        self.check(read, -5, 670, Decimal("33.5"))
        self.assertEqual(read[0].storage.snapshot.per_unit, -5)

    # Тест-кейс: К1, К7 · Известная сумма в старом снимке.
    # allureid: 6a53afc5-ba2f-4720-bf85-aea5645da2a6
    async def test_saved_amount(self):
        """Тест-кейс: К1, К7 · Известная сумма в старом снимке.
        Ожидается следующий результат. В прошлом остаются 7 ₽ и прибыль 646 ₽.
        """
        # Given
        await self.seed(storage=7)
        # When
        pair = (await self.daily())[D]
        # Then
        self.check_daily(pair, 7, 646, Decimal("32.3"))

    # Тест-кейс: К9, К7 · Ручная поправка поверх известного факта.
    # allureid: 539dc6f8-c4c7-4cfe-b264-73484d1dfa46
    async def test_journal_before_fact(self):
        """Тест-кейс: К9, К7 · Ручная поправка поверх известного факта.
        Ожидается следующий результат. Прибыль 640 ₽, после снятия поправки хранения 626 ₽.
        """
        # Given
        await self.seed(storage=7)
        await self.override(storage_amount=0, purchase=410)
        before = await self.inputs()
        # When
        manual = (await self.daily())[D]
        after = await self.inputs()
        await self.override(purchase=410)
        restored = (await self.daily())[D]
        # Then
        self.assertEqual(before, after)
        self.check_daily(manual, 0, 640, 32)
        self.check_daily(restored, 7, 626, Decimal("31.3"))
        self.assertEqual((await self.inputs())[0], before[0])

    # Тест-кейс: К8, К9, К6 · Ручное хранение вместо средней.
    # allureid: 062a595e-7a51-432c-81fc-ec20ff8ff3db
    async def test_independent_logistics_override(self):
        """Тест-кейс: К8, К9, К6 · Ручное хранение вместо средней.
        Ожидается следующий результат. 670 ₽, остаётся только признак оценки логистики.
        """
        # Given
        await self.new_fbo(issues=("logistics_estimated",))
        await self.override(storage_amount=-5)
        # When
        manual = (await self.daily())[D]
        await self.override()
        restored = (await self.daily())[D]
        # Then
        self.check_daily(manual, -5, 670, Decimal("33.5"))
        self.check_daily(restored, AVG, Decimal("635.30"), Decimal("31.77"), estimated=True)
        self.assertTrue(manual[1].logistics_estimated)
        self.assertTrue(restored[1].logistics_estimated)
