import asyncio
import json
import tempfile
import unittest
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import event, func, select
from sqlalchemy.exc import DBAPIError

from app.core.constants import OZON_ORDERS, DatabaseDialect
from app.dto.orders import OzonOrderDayState
from app.dto.ozon_economics import OzonOrderDay, OzonProductsQuery
from app.dto.ozon_logistics import LogisticsPeriod
from app.dto.ozon_reports import OzonProfitQuery
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.async_turnover_repository import AsyncTurnoverRepository
from app.infrastructure.economics_coverage_orm import economics_source_days, ozon_order_days
from app.infrastructure.orm import OrmBase, SalesOrderLineRecord, SalesSyncStateRecord
from app.infrastructure.ozon_analytics_repository import OzonAnalyticsRepository
from app.infrastructure.ozon_logistics_orm import OzonFboHandoffRecord
from app.infrastructure.ozon_reports_repository import OzonReportsRepository
from tests.web.ozon_target_fixture import seed


class TurnoverTests(unittest.IsolatedAsyncioTestCase):
    database_url = ""
    today = date(2026, 10, 25)
    stamp = datetime(2026, 10, 25, 16, tzinfo=UTC)
    lines = table_for(SalesOrderLineRecord)

    async def asyncSetUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.db = AsyncDatabase(url=self.database_url, path=Path(directory) / "orders.db")
        self.addAsyncCleanup(self.db.close)
        async with self.db.transaction(write=True) as conn:
            await conn.run_sync(OrmBase.metadata.create_all)
        self.orders = AsyncOrdersRepository(self.db)
        self.turnover = AsyncTurnoverRepository(self.db)
        self.sql = []

        def observe(conn, cursor, statement, params, ctx, many):
            self.sql.append(statement)

        event.listen(self.db.engine.sync_engine, "before_cursor_execute", observe)

    def query(self, days=7, stores=("trusthome",), article=""):
        return OzonProductsQuery(
            stores=stores,
            period_from=self.today - timedelta(days=days),
            period_to=self.today,
            article=article,
        )

    async def line(self, conn, key, *, raw=None, **values):
        await conn.execute(
            self.lines.insert().values(
                dict(
                    marketplace="OZON",
                    store_slug="trusthome",
                    scheme="fbo",
                    order_key=key,
                    line_key="line",
                    article=key,
                    ordered_at="2026-10-24",
                    synced_at=self.stamp.isoformat(),
                    quantity=2,
                    order_amount=20.50,
                    cancelled_quantity=1,
                    cancelled_amount=10.25,
                    sold_quantity=1,
                    raw_json=json.dumps(raw) if raw is not None else None,
                )
                | values
            )
        )

    # Тест-кейс: один и тот же заказ при разных доказательствах стадии отмены.
    async def test_cancellation_and_amounts(self):
        """Ожидаются исходные денежные суммы и классификация на дату расчёта для обеих схем."""
        # Given
        cases = [
            ("fbs", {"cancellation": {"cancelled_after_ship": True}}, "after"),
            ("fbs", {"cancellation": {"cancelled_after_ship": False}}, "before"),
            ("fbs", {"cancellation": {"cancelled_after_ship": "unknown"}}, None),
            ("fbo", {"cancellation": {"cancel_reason_id": 79}}, "after"),
            ("fbo", {"cancel_reason_id": "587"}, "after"),
            ("fbo", {"cancel_reason_id": 509}, "before"),
            ("fbo", {"cancellation": {"cancel_reason_id": "509"}, "cancel_reason_id": "79"}, "before"),
            ("fbo", {"analytics_data": {"fact_delivery_date": "2026-10-24T23:59:59+03:00"}}, "after"),
            ("fbo", {"fact_delivery_date": "2026-10-25"}, "after"),
            ("fbo", {"fact_delivery_date": "2026-10-23"}, None),
            ("fbo", {"fact_delivery_date": "2026-10-26"}, None),
            ("fbo", None, None),
        ]
        day = self.today - timedelta(days=1)
        async with self.db.transaction(write=True) as conn:
            for i, (scheme, raw, _) in enumerate(cases):
                await self.line(conn, str(i), scheme=scheme, raw=raw)
            await self.line(
                conn,
                "full",
                cancelled_quantity=2,
                cancelled_amount=20.50,
                sold_quantity=0,
                raw={"cancel_reason_id": 509},
            )
            await self.line(
                conn,
                "zero",
                cancelled_quantity=0,
                order_amount=0,
                cancelled_amount=0,
                raw={"cancel_reason_id": 79},
            )
        # When
        data = await self.turnover.load(self.query(), today=self.today)
        later = await self.turnover.load(self.query(), today=self.today + timedelta(days=1))
        # Then
        for i, (scheme, _, stage) in enumerate(cases):
            row = data.products["trusthome", str(i)][0]
            self.assertEqual(
                row,
                OzonOrderDay(
                    store_slug="trusthome",
                    article=str(i),
                    day=day,
                    amount=Decimal("10.25"),
                    gross_amount=Decimal("20.50"),
                    cancelled_amount=Decimal("10.25"),
                    ordered=1,
                    received=1,
                    cancelled=1,
                    cancelled_before=int(stage == "before"),
                    cancelled_after=int(stage == "after"),
                    early_cancelled_amount=Decimal("10.25") if stage == "before" else Decimal(0),
                    unknown_cancelled_amount=Decimal("10.25") if stage is None else None,
                    fbs_ordered=2 if scheme == "fbs" else 0,
                    fbo_ordered=2 if scheme == "fbo" else 0,
                    fbo_cancelled=1 if scheme == "fbo" else 0,
                ),
            )
            self.assertIsInstance(row.amount, Decimal)
        self.assertEqual(later.products["trusthome", "10"][0].cancelled_after, 1)
        full = data.products["trusthome", "full"][0]
        self.assertEqual(
            (full.amount, full.ordered, full.cancelled_before, full.early_cancelled_amount),
            (0, 0, 2, Decimal("20.50")),
        )
        zero = data.products["trusthome", "zero"][0]
        self.assertEqual((zero.amount, zero.ordered, zero.cancelled_after), (0, 2, 0))

    # Тест-кейс: поздний handoff и изменение строк в момент сборки.
    async def test_source_is_private_to_build(self):
        """Ожидается неизменность прочитанного представления и новые суммы при следующей сборке."""
        # Given
        async with self.db.transaction(write=True) as conn:
            for store in ("tris", "trusthome"):
                await self.line(conn, "same", store_slug=store, raw={"cancel_reason_id": 509})
        q = self.query(stores=("trusthome", "tris"))
        entered = asyncio.Event()
        resume = asyncio.Event()
        state_evidence = self.orders.state_evidence

        async def hold(*args, **kwargs):
            entered.set()
            await resume.wait()
            return await state_evidence(*args, **kwargs)

        # When
        with patch.object(AsyncOrdersRepository, "state_evidence", side_effect=hold):
            pending = asyncio.create_task(self.turnover.read(q, today=self.today))
            await asyncio.wait_for(entered.wait(), 5)
            async with self.db.transaction(write=True) as conn:
                await conn.execute(
                    table_for(OzonFboHandoffRecord)
                    .insert()
                    .values(store_slug="trusthome", posting_number="same", observed_at=self.stamp.isoformat())
                )
                await conn.execute(
                    self.lines.update()
                    .where(self.lines.c.store_slug == "trusthome")
                    .values(order_amount=30.75)
                )
            resume.set()
            previous = (await asyncio.wait_for(pending, 5)).view(q)
        current = await self.turnover.load(q, today=self.today)
        # Then
        old = previous.products["trusthome", "same"][0]
        new = current.products["trusthome", "same"][0]
        self.assertEqual((old.amount, old.cancelled_before, old.cancelled_after), (Decimal("10.25"), 1, 0))
        self.assertEqual((new.amount, new.cancelled_before, new.cancelled_after), (Decimal("20.50"), 0, 1))
        self.assertEqual(current.products["tris", "same"], previous.products["tris", "same"])

    # Тест-кейс: календарные границы для строковых дат и неполных исторических префиксов.
    async def test_date_range_matches_prefix(self):
        """Ожидается прежний календарный день для смещений, полуночи и конца февраля."""
        # Given
        stamps = (
            "2026-02-27T23:59:59+03:00",
            "2026-02-28",
            "2026-02-28T00:00:00+03:00",
            "2026-02-28T23:59:59-05:00",
            "2026-02-28T22:00:00Z",
            "2026-02-29",
            "2026-03-0",
            "2026-03-01T00:00:00+03:00",
            "",
            "9999-12-31T23:59:59",
        )
        async with self.db.transaction(write=True) as conn:
            for i, stamp in enumerate(stamps):
                await self.line(conn, str(i), ordered_at=stamp)
        # When
        for d in (date(2026, 2, 28), date(2026, 3, 1), date.max):
            q = OzonProductsQuery(stores=("trusthome",), period_from=d, period_to=d)
            async with self.db.transaction() as conn:
                old = set(
                    await conn.scalars(
                        select(self.lines.c.article).where(
                            func.substr(self.lines.c.ordered_at, 1, 10).between(d.isoformat(), d.isoformat())
                        )
                    )
                )
            new = await self.turnover.load(q, today=self.today)
            # Then
            self.assertEqual(set(new.products), {("trusthome", article) for article in old})
            self.assertTrue(all(vals[0].day == d for vals in new.products.values()))

    # Тест-кейс: несколько позиций отправления, смешанные маршруты и совпадающие ключи кабинетов.
    async def test_localities_one_statement(self):
        """Ожидается один запрос на все кабинеты и нулевой результат для отсутствующего магазина."""
        # Given
        cases = (
            ("trusthome", "same", "A", "A"),
            ("tris", "same", "A", "B"),
            ("trusthome", "same", "A", None),
            ("trusthome", "mix", "A", "A"),
            ("trusthome", "mix", "A", "B"),
            ("trusthome", "blank", " ", "A"),
        )
        async with self.db.transaction(write=True) as conn:
            for i, (store, key, origin, dest) in enumerate(cases):
                await self.line(
                    conn,
                    key,
                    store_slug=store,
                    line_key=str(i),
                    article=str(i),
                    raw={"financial_data": {"cluster_from": origin, "cluster_to": dest}},
                )
            await self.line(
                conn, "skip", scheme="fbs", raw={"financial_data": {"cluster_from": "A", "cluster_to": "A"}}
            )
        stores = ("tris", "trusthome", "empty")
        states = await self.orders.state_evidence(stores)
        p = LogisticsPeriod.for_day(self.today)
        self.sql.clear()
        # When
        batch = await self.orders.fbo_localities(stores, p, order_states=states)
        # Then
        self.assertEqual(sum("min_route" in sql for sql in self.sql), 1)
        self.assertFalse(any("ozon_order_days" in sql for sql in self.sql))
        self.assertEqual(
            [(v.local, v.nonlocal_count, v.unknown, v.covered_days) for v in batch.values()],
            [(0, 1, 0, 0), (1, 0, 2, 0), (0, 0, 0, 0)],
        )
        for store in stores:
            self.assertEqual(batch[store], await self.orders.fbo_locality(store, p, order_states=states))
        self.sql.clear()
        self.assertEqual(await self.orders.fbo_localities((), p), {})
        self.assertEqual(self.sql, [])

    # Тест-кейс: совместимость областей, финансовое и аналитическое представления одного снимка.
    async def test_projection_and_reuse(self):
        """Ожидаются все поля исходного периода и один агрегат для пересекающихся окон."""
        # Given
        await seed(self.db, self.today, self.stamp)
        q = self.query(21, ("trusthome", "tris"))
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                table_for(SalesSyncStateRecord)
                .insert()
                .values(store_slug="tris", marketplace="OZON", ok=0, last_attempt_at=self.stamp.isoformat())
            )
        source = await self.turnover.read(q, today=self.today)
        short = q.model_copy(update={"period_from": self.today - timedelta(days=2)})
        # When
        view = source.view(short)
        separate = await self.turnover.load(short, today=self.today)
        # Then
        self.assertEqual(view, separate)
        self.assertEqual(view.stale_stores, {"tris"})
        for different in (
            self.query(22, q.stores),
            self.query(stores=("tris",)),
            self.query(stores=q.stores, article="one"),
        ):
            with self.assertRaises(ValueError):
                source.view(different)
        self.sql.clear()
        report = await OzonReportsRepository(self.db).evidence(
            OzonProfitQuery(date_from=short.period_from, date_to=short.period_to), q.stores, today=self.today
        )
        self.assertEqual(report.turnover, separate)
        self.assertEqual(sum("early_cancelled_amount" in s for s in self.sql), 1)
        self.assertEqual(sum("sales_sync_state" in s for s in self.sql), 1)
        self.assertEqual(sum("ozon_order_days" in s for s in self.sql), 1)
        analytics = OzonAnalyticsRepository(self.db)
        for start, end, expected in [(5, 0, 1), (8, 1, 1), (31, 28, 2)]:
            selected = q.model_copy(
                update={
                    "period_from": self.today - timedelta(days=start),
                    "period_to": self.today - timedelta(days=end),
                }
            )
            self.sql.clear()
            combined = await analytics._turnover_windows(selected, short)
            self.assertEqual(sum("early_cancelled_amount" in s for s in self.sql), expected)
            self.assertEqual(sum("sales_sync_state" in s for s in self.sql), expected)
            for key, rows in view.products.items():
                self.assertTrue(
                    set(row.day for row in rows) <= set(row.day for row in combined.products[key])
                )

    # Тест-кейс: исходная legacy-запись давала покрытие только внутри выбранного окна.
    async def test_projection_preserves_legacy_boundaries(self):
        """Ожидается различное покрытие двух периодов при одинаковом снимке статусов."""
        # Given
        outer = self.query(21)
        inside = self.today - timedelta(days=1)
        outside = self.today - timedelta(days=10)
        async with self.db.transaction(write=True) as conn:
            for day in (inside, outside):
                await conn.execute(
                    economics_source_days.insert().values(
                        store_slug="trusthome",
                        marketplace="OZON",
                        source=OZON_ORDERS.coverage_source,
                        day=day.isoformat(),
                        updated_at=self.stamp.isoformat(),
                    )
                )
                state = OzonOrderDayState(
                    store_slug="trusthome",
                    day=day,
                    scheme="fbo",
                    listed=False,
                    ok=False,
                    finalized=False,
                    attempted_at=self.stamp,
                )
                await conn.execute(
                    ozon_order_days.insert().values(
                        store_slug="trusthome",
                        day=day.isoformat(),
                        scheme="fbo",
                        payload=state.model_dump_json(),
                    )
                )
        source = await self.turnover.read(outer, today=self.today)
        narrow = self.query(2)
        # When
        full = source.view(outer)
        sub = source.view(narrow)
        # Then
        self.assertEqual(full.confirmed_days, {"trusthome": {inside, outside}})
        self.assertEqual(sub.confirmed_days, {"trusthome": {inside}})
        self.assertEqual(sub, await self.turnover.load(narrow, today=self.today))
        self.assertEqual((sub.products, sub.eligible_days, sub.updated_at), ({}, {}, {}))

    # Тест-кейс: не представимые точно в float копейки и несколько позиций одного артикула.
    async def test_database_sum_precision(self):
        """Ожидается точное значение старых SQL-сумм, включая представление Decimal и нулевую отмену."""
        # Given
        async with self.db.transaction(write=True) as conn:
            for i, (gross, cancelled) in enumerate(((12.03, 0.01), (20.15, 10.06), (0.1, 0), (7.04, 3.52))):
                await self.line(
                    conn,
                    str(i),
                    article="money",
                    scheme="fbs",
                    raw={"cancellation": {"cancelled_after_ship": False}},
                    order_amount=gross,
                    cancelled_amount=cancelled,
                    cancelled_quantity=int(bool(cancelled)),
                )
            line = self.lines.c
            net, gross, early = (
                await conn.execute(
                    select(
                        func.sum(line.order_amount - line.cancelled_amount),
                        func.sum(line.order_amount),
                        func.sum(line.cancelled_amount),
                    )
                    .where(
                        line.marketplace == "OZON",
                        line.store_slug == "trusthome",
                        line.article == "money",
                        func.substr(line.ordered_at, 1, 10).between("2026-10-18", "2026-10-25"),
                    )
                    .group_by(line.store_slug, line.article, func.substr(line.ordered_at, 1, 10))
                )
            ).one()
        # When
        data = await self.turnover.load(self.query(article="money"), today=self.today)
        row = data.products["trusthome", "money"][0]
        # Then
        self.assertEqual(
            (row.amount, row.gross_amount, row.cancelled_amount, row.early_cancelled_amount),
            tuple(Decimal(str(v)) for v in (net, gross, early, early)),
        )
        self.assertEqual(
            (row.ordered, row.cancelled_before, row.cancelled_after, row.received, row.fbs_ordered),
            (5, 3, 0, 4, 8),
        )

    # Тест-кейс: сохранённая строка с повреждённым JSON отмены.
    async def test_invalid_payload_keeps_dialect_behavior(self):
        """Ожидается прежняя обработка повреждения и возможность следующего чтения после ошибки."""
        # Given
        async with self.db.transaction(write=True) as conn:
            await self.line(conn, "bad", raw_json="{")
            await self.line(conn, "good")
        # When
        if self.db.dialect == DatabaseDialect.POSTGRESQL:
            with self.assertRaises(DBAPIError):
                await self.turnover.load(self.query(article="bad"), today=self.today)
        else:
            row = (await self.turnover.load(self.query(article="bad"), today=self.today)).products[
                "trusthome", "bad"
            ][0]
            self.assertEqual((row.cancelled, row.cancelled_before, row.cancelled_after), (1, 0, 0))
        data = await self.turnover.load(self.query(article="good"), today=self.today)
        # Then
        self.assertEqual(data.products["trusthome", "good"][0].amount, Decimal("10.25"))
