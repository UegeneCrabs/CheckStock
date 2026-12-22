import json
import os
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import ValidationError
from sqlalchemy import event, inspect, select

from app.dto.yandex_economics import AdvertisingDay, AdvertisingFormatDay, SalesOrderDay
from app.infrastructure.async_read_models import AsyncReadConnection
from app.infrastructure.database import Database
from app.infrastructure.orm import (
    UnitEconomicsYandexDailyMetricRecord as Metric,
)
from app.infrastructure.orm import (
    UnitEconomicsYandexLoadedDayRecord as LoadedDay,
)
from app.infrastructure.read_context import repository_read_scope
from app.repositories import unit_economics_yandex as history

STORE = "history-fixture"
SKU = "SKU"
STAMP = "2026-10-07T12:00:00+03:00"
OCT_1 = "2026-10-01"
OCT_2 = "2026-10-02"
OCT_3 = "2026-10-03"
OCT_4 = "2026-10-04"
OCT_5 = "2026-10-05"
OCT_6 = "2026-10-06"
OCT_7 = "2026-10-07"


class CalculationHistoryTests(unittest.TestCase):
    def setUp(self) -> None:
        postgres_url = os.environ.get("CHECKSTOCK_TEST_YANDEX_POSTGRES_URL")
        if postgres_url:
            self.database = Database(url=postgres_url)
        else:
            path = Path(self.enterContext(TemporaryDirectory())) / "history.sqlite3"
            self.database = Database(path)
        self.addCleanup(self.database.dispose)
        # Roll back fixture rows after each case, including on the optional PostgreSQL test database.
        Metric.__table__.create(self.database.engine, checkfirst=True)
        LoadedDay.__table__.create(self.database.engine, checkfirst=True)
        self.connection = self.enterContext(self.database.engine.connect())
        self.addCleanup(self.connection.begin().rollback)

    @contextmanager
    def _read_fixture(self) -> Iterator[None]:
        with repository_read_scope(
            lambda: AsyncReadConnection(self.connection, self.connection.dialect.name)
        ):
            yield

    def _metric(self, store: str, source: str, day: str, article: str, **fields) -> None:
        self.connection.execute(
            Metric.__table__.insert().values(
                store_slug=store,
                source=source,
                day=day,
                article=article,
                updated_at=STAMP,
                data_json=json.dumps({"day": day, "article": article, **fields}),
            )
        )

    def _confirm(self, store: str, source: str, day: str) -> None:
        self.connection.execute(
            LoadedDay.__table__.insert().values(store_slug=store, source=source, day=day, updated_at=STAMP)
        )

    def _schema(self) -> list[tuple]:
        inspector = inspect(self.connection)
        return [
            (
                table.name,
                [
                    (column["name"], str(column["type"]), column["nullable"])
                    for column in inspector.get_columns(table.name)
                ],
                inspector.get_pk_constraint(table.name)["constrained_columns"],
            )
            for table in (Metric.__table__, LoadedDay.__table__)
        ]

    def _read(self, *, article: str | None = None, calculator: bool = False) -> history.CalculationHistory:
        with self._read_fixture():
            return history.get_calculation_history(
                STORE, "2026-09-17", OCT_1, OCT_5, OCT_7, article=article, include_calculator=calculator
            )

    # Тест-кейс: Типизированная дневная история сохраняет фильтры, порядок и значения.
    # allureid: 871266e4-427b-4d89-a4da-9825fc053bb5
    def test_typed_calculation_history(self) -> None:
        """Тест-кейс: Read-only история на старых и новых дневных строках.
        Ожидается один запрос на кабинет и отдельные модели заказов и рекламы.
        """
        # Given
        self._metric(STORE, "orders", OCT_7, SKU, orders_count=4)
        self._metric(STORE, "advertising", OCT_6, SKU, spend=3)
        self._metric(STORE, "orders", OCT_2, SKU, orders_amount=200)
        self._metric(
            STORE,
            "advertising",
            OCT_2,
            SKU,
            spend=9,
            sales_boost={"spend": 4, "attributed_amount": None},
            impressions_boost={"spend": 5},
        )
        self._metric(STORE, "orders", OCT_1, SKU, orders_count=0)
        self._metric(STORE, "orders", OCT_1, "OTHER", orders_count=1)
        self._metric(STORE, "advertising", OCT_1, SKU, spend=0)
        self._metric(STORE, "advertising", OCT_1, "OTHER", spend=20)
        self._metric(STORE, "orders", "2026-09-16", SKU, orders_count=99)
        self._metric(STORE, "advertising", "2026-09-29", SKU, spend=99)
        self._metric("neighbor", "orders", OCT_4, SKU, orders_count=99)
        self._metric("neighbor", "advertising", OCT_4, SKU, spend=99)
        self._confirm("neighbor", "orders", OCT_4)
        self._confirm("neighbor", "advertising", OCT_4)
        for day in (OCT_1, OCT_2, OCT_3):
            self._confirm(STORE, "orders", day)
            self._confirm(STORE, "advertising", day)
        self._confirm(STORE, "orders", OCT_7)
        self._confirm(STORE, "advertising", OCT_6)
        self._confirm(STORE, history.BREAKDOWN_SOURCE, OCT_2)
        self._confirm(STORE, history.BREAKDOWN_SOURCE, OCT_6)
        stored_json = select(Metric.data_json).order_by(
            Metric.store_slug, Metric.source, Metric.day, Metric.article
        )
        original = self.connection.scalars(stored_json).all()
        schema = self._schema()

        # When
        statements = []

        def observe(_conn, _cursor, statement, _arguments, _context, _executemany) -> None:
            statements.append(statement)

        event.listen(self.connection, "before_cursor_execute", observe)
        try:
            batch = self._read()
            addressed = self._read(article=SKU, calculator=True)
        finally:
            event.remove(self.connection, "before_cursor_execute", observe)

        # Then
        self.assertEqual(len(statements), 2)
        for statement in statements:
            self.assertIn(Metric.__tablename__, statement)
            self.assertIn(LoadedDay.__tablename__, statement)
        self.assertIsInstance(batch, history.CalculationHistory)
        self.assertEqual(
            [(row.day, row.article) for row in batch.orders.rows],
            [(OCT_1, "OTHER"), (OCT_1, SKU), (OCT_2, SKU), (OCT_7, SKU)],
        )
        self.assertEqual(
            [(row.day, row.article) for row in batch.advertising.rows],
            [(OCT_1, "OTHER"), (OCT_1, SKU), (OCT_2, SKU)],
        )
        zero, old, latest = addressed.orders.rows
        self.assertIsInstance(zero, SalesOrderDay)
        self.assertEqual(
            (zero.article, zero.orders_count, old.orders_amount, latest.day), (SKU, 0, 200, OCT_7)
        )
        self.assertIsNone(old.cancel_count)
        zero_ad, split_ad, recent_ad = addressed.advertising.rows
        self.assertIsInstance(zero_ad, AdvertisingDay)
        self.assertEqual((zero_ad.article, zero_ad.spend, recent_ad.day), (SKU, 0, OCT_6))
        self.assertIsNone(zero_ad.sales_boost)
        self.assertIsInstance(split_ad.sales_boost, AdvertisingFormatDay)
        self.assertIsNone(split_ad.sales_boost.attributed_amount)
        self.assertEqual(split_ad.impressions_boost.spend, 5)
        self.assertEqual(batch.orders.loaded_days, {OCT_1, OCT_2, OCT_3, OCT_7})
        self.assertEqual(addressed.orders.loaded_days, batch.orders.loaded_days)
        self.assertEqual(batch.advertising.loaded_days, {OCT_1, OCT_2, OCT_3})
        self.assertEqual(addressed.advertising.loaded_days, {OCT_1, OCT_2, OCT_3, OCT_6})
        self.assertEqual(batch.breakdown_days, {OCT_2})
        self.assertEqual(addressed.breakdown_days, {OCT_2, OCT_6})
        self.assertEqual(self.connection.scalars(stored_json).all(), original)
        self.assertEqual(self._schema(), schema)

    # Тест-кейс: Репозиторий валидирует вложенные поля рекламной метрики.
    # allureid: 5eac232e-5395-49c8-aceb-d95cb7ba28da
    def test_invalid_nested_advertising_metric_is_rejected(self) -> None:
        """Тест-кейс: Синтаксически корректный JSON с неверным типом поля.
        Ожидается ошибка валидации в репозитории до передачи данных в расчёт.
        """
        # Given
        self._metric(
            STORE,
            "advertising",
            OCT_2,
            SKU,
            spend=4,
            sales_boost={"spend": 4, "attributed_amount": [1, 2]},
        )
        # When
        with self.assertRaises(ValidationError) as raised:
            self._read(article=SKU)
        # Then
        self.assertEqual(raised.exception.errors()[0]["loc"], ("sales_boost", "attributed_amount"))
