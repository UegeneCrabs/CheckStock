import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from app.infrastructure.database import Database
from app.infrastructure.orm import WbFunnelDailyOrderRecord, WbFunnelProductMetricRecord
from app.repositories import schema, unit_economics_1c

POSTGRES_URL = os.environ.get("CHECKSTOCK_TEST_POSTGRES_URL")


class FunnelSchemaTests(unittest.TestCase):
    def prepare_legacy_day(self, db: Database) -> None:
        WbFunnelDailyOrderRecord.__table__.create(db.engine)
        WbFunnelProductMetricRecord.__table__.create(db.engine)
        with db.connect() as conn:
            if "open_count" in conn.column_names("wb_funnel_daily_orders"):
                conn.execute("ALTER TABLE wb_funnel_daily_orders DROP COLUMN open_count")
            conn.execute(
                """INSERT INTO wb_funnel_daily_orders
                   (store_slug, article, day, orders_count, cart_count, updated_at)
                   VALUES ('tris', '100', '2026-12-07', 5, 20, '2026-12-07')"""
            )
            conn.commit()

    def read_rows(self, db: Database) -> list:
        with patch.object(unit_economics_1c, "get_connection", db.connect):
            return unit_economics_1c.get_funnel_daily_order_rows(("tris",), "2026-12-07", "2026-12-08")

    # Тест-кейс: обновление SQLite с данными старой воронки.
    # allureid: fe399507-0ffa-424f-b297-107626eede66
    def test_sqlite_upgrade_preserves_legacy_day(self):
        """Тест-кейс: два обновления SQLite с сохранёнными заказами и корзинами.
        Ожидается неизвестное число открытий и неизменные старые значения.
        """
        # Given
        directory = self.enterContext(TemporaryDirectory())
        db = Database(Path(directory) / "funnel.sqlite")
        self.addCleanup(db.dispose)
        self.prepare_legacy_day(db)

        # When
        schema._migrate_wb_funnel_daily_orders(db)
        schema._migrate_wb_funnel_daily_orders(db)
        (row,) = self.read_rows(db)

        # Then
        self.assertIn("open_count", row)
        self.assertIsNone(row["open_count"])
        self.assertEqual((row["orders_count"], row["cart_count"]), (5, 20))

    @unittest.skipUnless(POSTGRES_URL, "Для отдельной тестовой БД задайте CHECKSTOCK_TEST_POSTGRES_URL")
    # Тест-кейс: обновление PostgreSQL, чтение старых и новых дней воронки.
    # allureid: 8cbbe6a5-2d31-40d8-9161-fd8368f807b7
    def test_postgres_upgrade_reads_both_days(self):
        """Тест-кейс: два обновления PostgreSQL с последующей записью нового дня.
        Ожидается NULL в истории и 80 открытий за новую дату.
        """
        # Given
        url = make_url(POSTGRES_URL)
        self.assertEqual(url.get_backend_name(), "postgresql")
        self.assertIn(url.host, ("127.0.0.1", "localhost", "::1"))
        self.assertIn("test", url.database or "")
        self.assertFalse(url.query)
        namespace = f"test_funnel_{uuid4().hex}"
        isolated = url.update_query_dict({"options": f"-csearch_path={namespace}"})
        db = Database(url=isolated.render_as_string(hide_password=False))
        self.addCleanup(db.dispose)
        with db.engine.begin() as conn:
            conn.execute(CreateSchema(namespace))
        self.addCleanup(self.drop_schema, db, namespace)
        self.prepare_legacy_day(db)

        # When
        schema._migrate_wb_funnel_daily_orders(db)
        schema._migrate_wb_funnel_daily_orders(db)
        with db.connect() as conn:
            self.assertIn("open_count", conn.column_names("wb_funnel_daily_orders"))
            conn.execute(
                """INSERT INTO wb_funnel_daily_orders
                   (store_slug, article, day, open_count, updated_at)
                   VALUES ('tris', '100', '2026-12-08', 80, '2026-12-08')"""
            )
            conn.commit()
        old, new = self.read_rows(db)

        # Then
        self.assertEqual((old["orders_count"], old["cart_count"], old["open_count"]), (5, 20, None))
        self.assertEqual(new["open_count"], 80)

    @staticmethod
    def drop_schema(db: Database, namespace: str) -> None:
        with db.engine.begin() as conn:
            conn.execute(DropSchema(namespace, cascade=True))
