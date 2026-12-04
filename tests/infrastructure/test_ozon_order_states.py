import asyncio
import tempfile
import unittest
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

from sqlalchemy import event

from app.application.ozon_history import OzonHistoryService
from app.application.ozon_reports import OzonReportsService
from app.application.ozon_warehouses import OzonWarehouseService
from app.core.constants import OZON_ORDERS, OrderScheme
from app.dto.orders import OrderPeriod, OrderSaveBatch, OzonOrderDayState
from app.dto.ozon_economics import OzonProductsQuery
from app.dto.ozon_history import OzonHistoryQuery
from app.dto.ozon_logistics import LogisticsPeriod
from app.dto.ozon_reports import OzonProfitQuery
from app.dto.ozon_warehouses import OzonWarehouseQuery
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.async_turnover_repository import AsyncTurnoverRepository
from app.infrastructure.economics_coverage_orm import economics_source_days, ozon_order_days
from app.infrastructure.orm import OrmBase, SalesOrderLineRecord, SalesSyncStateRecord
from app.infrastructure.ozon_history_repository import OzonHistoryRepository
from app.infrastructure.ozon_list_cache import calculation_day
from app.infrastructure.ozon_reports_repository import OzonReportsRepository
from app.infrastructure.ozon_warehouse_repository import OzonWarehouseRepository
from app.ozon.turnover_normalizer import period_turnover
from tests.web.ozon_target_fixture import seed


class OrderStateTests(unittest.IsolatedAsyncioTestCase):
    database_url = ""

    async def asyncSetUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.db = AsyncDatabase(url=self.database_url, path=Path(directory) / "orders.db")
        self.addAsyncCleanup(self.db.close)
        async with self.db.transaction(write=True) as conn:
            await conn.run_sync(OrmBase.metadata.create_all)
        self.orders = AsyncOrdersRepository(self.db)
        self.turnover = AsyncTurnoverRepository(self.db)
        self.today = date(2026, 10, 25)
        self.stamp = datetime(2026, 10, 25, 16, tzinfo=UTC)
        self.reads = []

        def observe(conn, cursor, statement, params, ctx, many):
            if statement.lstrip().upper().startswith("SELECT") and "ozon_order_days" in statement:
                self.reads.append(statement)

        event.listen(self.db.engine.sync_engine, "before_cursor_execute", observe)

    def day(self, age):
        return self.today - timedelta(days=age)

    def state(self, age, scheme, store="trusthome", **overrides):
        values = dict(
            listed=True, finalized=True, ok=True, attempted_at=self.stamp + timedelta(hours=scheme == "fbs")
        )
        return OzonOrderDayState(store_slug=store, day=self.day(age), scheme=scheme, **(values | overrides))

    async def populate(self, states, legacy=()):
        async with self.db.transaction(write=True) as conn:
            for state in states:
                await conn.execute(
                    ozon_order_days.insert().values(
                        store_slug=state.store_slug,
                        day=state.day.isoformat(),
                        scheme=state.scheme.value,
                        payload=state.model_dump_json(),
                    )
                )
            for store, age in legacy:
                await conn.execute(
                    economics_source_days.insert().values(
                        store_slug=store,
                        marketplace="OZON",
                        source=OZON_ORDERS.coverage_source,
                        day=self.day(age).isoformat(),
                        updated_at=self.stamp.isoformat(),
                    )
                )

    def query(self, first, last, stores=("trusthome",)):
        return OzonProductsQuery(
            stores=stores, period_from=self.day(first), period_to=self.day(last), article="one"
        )

    # Тест-кейс: приоритет исходных статусов, синтетические схемы и две независимые меры полноты.
    async def test_native_legacy_matrix(self):
        """Тест-кейс: проверяем точные даты подтверждения, пригодности и самую раннюю попытку."""
        # Given
        states = [
            self.state(age, scheme, finalized=age not in (0, 1))
            for age in (0, 1, 2)
            for scheme in ("fbo", "fbs")
        ]
        states.extend(
            (
                self.state(3, "fbo"),
                self.state(4, "fbs"),
                self.state(6, "fbo", ok=False, error="timeout"),
                self.state(7, "fbs", listed=False),
                self.state(8, "fbo", finalized=False),
                self.state(12, "fbs", finalized=False),
            )
        )
        await self.populate(states, [("trusthome", age) for age in (5, 6, 7, 8, 12)])
        query = self.query(10, 0)
        # When
        evidence = await self.orders.state_evidence(query.stores)
        actual = await self.turnover.load(query, order_states=evidence, today=self.today)
        # Then
        self.assertEqual(len(self.reads), 1)
        self.assertEqual(set(evidence.current), set(states))
        self.assertEqual({row.day for row in evidence.legacy}, {self.day(age) for age in (5, 6, 7, 8, 12)})
        self.assertEqual(evidence.by_key["trusthome", self.day(6), OrderScheme.FBO].error, "timeout")
        self.assertTrue(evidence.by_key["trusthome", self.day(6), OrderScheme.FBS].ok)
        self.assertEqual(actual.confirmed_days, {"trusthome": {self.day(age) for age in (2, 5, 6, 7, 8)}})
        self.assertEqual(actual.eligible_days, {"trusthome": {self.day(age) for age in (0, 2, 5)}})
        self.assertEqual(actual.updated_at, {("trusthome", self.day(age)): self.stamp for age in (0, 2, 5)})
        self.assertEqual(actual, await self.turnover.load(query, today=self.today))
        self.assertEqual(await self.orders.days(query.stores), tuple(evidence.by_key.values()))
        tomorrow = await self.turnover.load(
            query, order_states=evidence, today=self.today + timedelta(days=1)
        )
        self.assertNotIn(self.today, tomorrow.eligible_days["trusthome"])

    # Тест-кейс: включённые границы периода, отдельные схемы и изоляция магазинов.
    async def test_scopes_and_store_locality(self):
        """Тест-кейс: во всех трёх схемах маршрута учитываются отправления всего магазина."""
        # Given
        await self.populate(
            [
                self.state(1, "fbo"),
                self.state(2, "fbs"),
                self.state(31, "fbo"),
                self.state(1, "fbo", "tris", ok=False),
            ],
            [("trusthome", 30)],
        )
        async with self.db.transaction(write=True) as conn:
            for i, raw in enumerate(
                (
                    '{"financial_data":{"cluster_from":"A","cluster_to":"A"}}',
                    '{"financial_data":{"cluster_from":"A","cluster_to":"B"}}',
                    "{}",
                )
            ):
                await conn.execute(
                    table_for(SalesOrderLineRecord)
                    .insert()
                    .values(
                        store_slug="trusthome",
                        marketplace="OZON",
                        article=str(i),
                        scheme="fbo",
                        order_key=str(i),
                        line_key="line",
                        ordered_at=self.day(2).isoformat(),
                        synced_at=self.stamp.isoformat(),
                        raw_json=raw,
                    )
                )
        # When
        scope = ("trusthome", "tris")
        period = LogisticsPeriod.for_day(self.today)
        evidence = await self.orders.state_evidence(scope, period.start, period.end)
        left, right = await asyncio.gather(
            *(self.orders.fbo_locality(store, period, order_states=evidence) for store in scope)
        )
        # Then
        self.assertEqual(len(self.reads), 1)
        self.assertEqual((left.local, left.nonlocal_count, left.unknown, left.covered_days), (1, 1, 1, 2))
        self.assertEqual((right.local, right.unknown, right.covered_days), (0, 0, 0))
        self.assertEqual(left, await self.orders.fbo_locality("trusthome", period))
        self.assertEqual(len(await self.orders.days(("trusthome",), self.day(30), self.day(30))), 2)
        self.assertEqual(await self.orders.days(scope, self.today, period.start), ())
        self.assertEqual(await self.orders.days((), end=self.today), ())
        self.assertEqual(
            await self.orders.days(("tris",), start=self.day(1)), (self.state(1, "fbo", "tris", ok=False),)
        )

    # Тест-кейс: различаем нулевой, неизвестный и частично загруженный оборот.
    async def test_partial_amount_and_stale_store(self):
        """Тест-кейс: ошибка синхронизации и одинаковый артикул двух кабинетов не смешивают оборот."""
        # Given
        await self.populate([self.state(1, "fbo"), self.state(1, "fbs", "tris")], [("trusthome", 2)])
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                table_for(SalesSyncStateRecord)
                .insert()
                .values(
                    store_slug="tris",
                    marketplace="OZON",
                    ok=0,
                    error="timeout",
                    last_attempt_at=self.stamp.isoformat(),
                )
            )
            for store, amount in (("trusthome", 100), ("tris", 200)):
                await conn.execute(
                    table_for(SalesOrderLineRecord)
                    .insert()
                    .values(
                        store_slug=store,
                        marketplace="OZON",
                        article="one",
                        scheme="fbo",
                        order_key="order",
                        line_key="line",
                        ordered_at=self.day(1).isoformat(),
                        synced_at=self.stamp.isoformat(),
                        quantity=1,
                        order_amount=amount,
                    )
                )
        # When
        value = await self.turnover.load(self.query(4, 0, ("trusthome", "tris")), today=self.today)
        # Then
        self.assertEqual(value.stale_stores, {"tris"})
        self.assertEqual(value.eligible_days, {"trusthome": {self.day(2)}})
        for store, amount in (("trusthome", 100), ("tris", 200)):
            observed = period_turnover(value, store, "one", self.day(1), self.day(1))
            self.assertEqual(observed.amount, amount)
            self.assertEqual(observed.coverage.partial_dates, (self.day(1).isoformat(),))
            self.assertEqual(observed.coverage.stale, store == "tris")
        zero = period_turnover(value, "trusthome", "one", self.day(2), self.day(2))
        self.assertEqual(zero.amount, 0)
        self.assertTrue(zero.coverage.complete)
        missing = period_turnover(value, "trusthome", "one", self.day(3), self.day(3))
        self.assertIsNone(missing.amount)
        self.assertEqual(missing.coverage.missing_dates, (self.day(3).isoformat(),))

    # Тест-кейс: запись неуспешной попытки и повторная загрузка после отмены чтения.
    async def test_failed_day_and_cancelled_reader(self):
        """Тест-кейс: старая сборка изолирована, следующая видит новую ошибку при наличии legacy."""
        # Given
        await self.populate([], [("trusthome", 1)])
        old = await self.orders.state_evidence(("trusthome",))
        failed = self.state(1, "fbo", ok=False, error="network")
        await self.orders.save(
            OrderSaveBatch(
                store_slug="trusthome",
                attempted_at=self.stamp,
                period=OrderPeriod(start=self.day(2), end=self.today),
                lines=(),
                days=(failed,),
                incremental=True,
                report_status=False,
            )
        )
        query = self.query(1, 1)
        # When
        entered = asyncio.Event()
        transaction = self.db.transaction

        @asynccontextmanager
        async def hold_connection():
            async with transaction() as conn:
                entered.set()
                await asyncio.Event().wait()
                yield conn

        with patch.object(self.db, "transaction", hold_connection):
            task = asyncio.create_task(self.orders.days(query.stores))
            await asyncio.wait_for(entered.wait(), 5)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        previous, current = await asyncio.gather(
            self.turnover.load(query, today=self.today, order_states=old),
            self.turnover.load(query, today=self.today),
        )
        # Then
        self.assertEqual(previous.confirmed_days, current.confirmed_days)
        self.assertIn(self.day(1), previous.eligible_days["trusthome"])
        self.assertEqual(current.eligible_days, {})
        self.assertEqual(current.updated_at, {})
        self.assertIn(failed, await self.orders.days(query.stores))

    # Тест-кейс: финансовая фикстура этапа 7, общий снимок в Unit Profit и недостающий день ДРР.
    async def test_financial_build_shares_inputs(self):
        """Тест-кейс: две схемы продаж, два кабинета и неполное покрытие рекламной недели."""
        # Given
        today = calculation_day()
        now = datetime.now(UTC)
        await seed(self.db, today, now)
        stores = ("trusthome", "tris")
        reports = OzonReportsRepository(self.db)
        service = OzonReportsService(reports, lambda: now, AsyncMock(return_value=()))
        query = OzonProfitQuery(date_from=today - timedelta(days=7), date_to=today - timedelta(days=1))
        # When
        original = await reports.evidence(query, stores)
        self.assertEqual(len(self.reads), 1)
        self.reads.clear()
        group = await service.targets(stores)
        # Then
        self.assertEqual(len(self.reads), 1)
        self.assertEqual(original.turnover.products["trusthome", "one"][0].amount, 10000)
        for row in group.rows:
            if row.article == "one":
                self.assertEqual(row.current_roi, 225.50 if row.store_slug == "trusthome" else -46.25)
                self.assertTrue(row.weekly.complete)
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                ozon_order_days.delete().where(
                    ozon_order_days.c.store_slug == "trusthome",
                    ozon_order_days.c.day == query.date_from.isoformat(),
                    ozon_order_days.c.scheme == "fbs",
                )
            )
        partial = (await service.targets(("trusthome",), "one")).rows[0]
        self.assertFalse(partial.weekly.complete)
        self.assertEqual(partial.weekly.spend, 144)

    # Тест-кейс: один пропущенный FBS-день в истории и в трёх складских окнах.
    async def test_history_and_warehouse_coverage(self):
        """Тест-кейс: неполный день сохраняет ненулевые заказы, пустые дни различаются по покрытию схем."""
        # Given
        await seed(self.db, self.today, self.stamp)
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                ozon_order_days.delete().where(
                    ozon_order_days.c.store_slug == "trusthome",
                    ozon_order_days.c.day == self.day(1).isoformat(),
                    ozon_order_days.c.scheme == "fbs",
                )
            )
        key = dict(store="trusthome", article="one")
        # When
        history = await OzonHistoryService(OzonHistoryRepository(self.db)).history(
            OzonHistoryQuery(**key, days=14), self.today
        )
        warehouses = await OzonWarehouseService(OzonWarehouseRepository(self.db), self.orders).read(
            OzonWarehouseQuery(**key), self.today
        )
        # Then
        self.assertEqual(len(self.reads), 2)
        days = {row.date: row for row in history.days}
        self.assertEqual(days[self.day(1)].orders_count, 10)
        self.assertEqual(days[self.day(1)].turnover_rub, 10000)
        self.assertIn("orders", days[self.day(1)].partial_fields)
        self.assertIn("orders", days[self.day(1)].stale_fields)
        self.assertEqual(days[self.day(2)].orders_count, 0)
        self.assertIsNone(days[self.day(8)].orders_count)
        groups = {item.group: item for item in warehouses.groups}
        self.assertEqual(groups["fbo"].covered_days, {7: 7, 14: 7, 30: 7})
        self.assertEqual(groups["fbs"].covered_days, {7: 6, 14: 6, 30: 6})
        self.assertIsNone(groups["fbs"].total.orders[7])
