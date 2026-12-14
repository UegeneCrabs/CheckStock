import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from app import db
from app.infrastructure.database import Database
from app.infrastructure.economics_coverage_orm import economics_source_days
from app.infrastructure.orm import (
    WbFunnelDailyOrderRecord,
    WbFunnelOrdersSyncStateRecord,
    WbFunnelProductMetricRecord,
)
from app.repositories import unit_economics_1c
from app.wb import funnel_orders as funnel
from scripts.sync import backfill_wb_funnel as backfill

DAY = date(2026, 12, 9)
STORE = "tris"


def product(nm_id, **metrics):
    selected = {
        "orderCount": 10,
        "orderSum": 1000,
        "cancelCount": 3,
        "cancelSum": 300,
        "buyoutCount": 6,
        "buyoutSum": 600,
        "cartCount": 40,
        "conversions": {"buyoutPercent": 60},
        **metrics,
    }
    return {"product": {"nmId": nm_id}, "statistic": {"selected": selected}}


class FunnelOrdersTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.database = Database(self.directory / "funnel.sqlite")
        self.addCleanup(self.database.dispose)
        for table in (
            WbFunnelDailyOrderRecord.__table__,
            WbFunnelProductMetricRecord.__table__,
            WbFunnelOrdersSyncStateRecord.__table__,
            economics_source_days,
        ):
            table.create(self.database.engine)
        self.enterContext(patch.object(db, "get_connection", self.database.connect))
        self.enterContext(patch.object(unit_economics_1c, "get_connection", self.database.connect))
        self.enterContext(patch("app.economics.daily_metrics.refresh_wb"))
        self.enterContext(patch.object(funnel.wb_tokens, "has_token", return_value=True))
        self.enterContext(patch.object(funnel.wb_tokens, "get_token", return_value="test"))
        self.request = self.enterContext(patch.object(funnel.wb_api, "request"))

    def rows(self):
        return unit_economics_1c.get_funnel_daily_order_rows((STORE,), "2026-12-07", "2026-12-16")

    def coverage(self):
        with self.database.connect() as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM economics_source_days ORDER BY day")]

    # Тест-кейс: обновление воронки при закрытии дня.
    # allureid: 37c8bfcf-db32-4e28-9a66-42f633ac9d49
    def test_close_replaces_openings_and_preserves_metrics(self):
        """Тест-кейс: обычная загрузка 200 открытий с последующим закрытием дня.
        Ожидается одна строка с 210 открытиями и прежними корзинами, заказами и отменами.
        """
        # Given
        self.request.side_effect = [{"data": {"products": [product(100, openCount=n)]}} for n in (200, 210)]

        # When
        with patch.object(funnel, "_days_to_sync", return_value=[DAY]):
            initial = funnel.sync_store(STORE)
        (first,) = self.rows()
        closed = funnel._sync_previous_day_store(STORE, DAY)
        (last,) = self.rows()

        # Then
        self.assertEqual((initial["status"], closed["status"]), ("success", "success"))
        self.assertEqual(first.get("open_count"), 200)
        self.assertEqual((last["article"], last["day"], last["open_count"]), ("100", DAY.isoformat(), 210))
        self.assertEqual((last["cart_count"], last["orders_count"], last["cancel_count"]), (40, 10, 3))
        self.assertEqual(len(self.coverage()), 1)

    # Тест-кейс: различать нулевой и неизвестный счётчики открытий.
    # allureid: ccd3450c-d813-464f-a2db-fc3d38a43d33
    def test_unknown_openings_are_not_confirmed_zero(self):
        """Тест-кейс: товар с нулём открытий рядом с отсутствующим и неверным счётчиками.
        Ожидается один ноль и пропуски без потери корзин и заказов.
        """
        # Given
        products = [product(100, openCount=0), product(101), product(102, openCount="нет")]
        self.request.return_value = {"data": {"products": products}}

        # When
        result = funnel._sync_previous_day_store(STORE, DAY)
        rows = self.rows()

        # Then
        self.assertEqual(result["status"], "success")
        self.assertEqual([row.get("open_count") for row in rows], [0, None, None])
        self.assertEqual([(row["cart_count"], row["orders_count"]) for row in rows], [(40, 10)] * 3)

    # Тест-кейс: ошибка следующей страницы сохраняет ранее закрытый день.
    # allureid: d5cadf95-5639-46a5-9538-57a992d32561
    def test_failed_second_page_preserves_day_and_coverage(self):
        """Тест-кейс: повторная загрузка завершается ошибкой на второй странице.
        Ожидается статус ошибки и сохранение исходных строк и маркера покрытия.
        """
        # Given
        self.request.side_effect = [
            {"data": {"products": [product(100, openCount=200)]}},
            {"data": {"products": [product(101, openCount=50)], "cursor": "next"}},
            RuntimeError("WB test error"),
        ]
        self.assertEqual(funnel._sync_previous_day_store(STORE, DAY)["status"], "success")
        original, coverage = self.rows(), self.coverage()

        # When
        result = funnel._sync_previous_day_store(STORE, DAY)

        # Then
        self.assertEqual(result["status"], "error")
        self.assertEqual(self.rows(), original)
        self.assertEqual(len(coverage), 1)
        self.assertEqual(self.coverage(), coverage)

    # Тест-кейс: отдельная периодная выгрузка выкупов.
    # allureid: 2c100f7a-ad0c-4089-aa80-ff0ad2d2ce47
    def test_period_buyout_does_not_change_daily_data(self):
        """Тест-кейс: загрузка выкупов за период с новыми полями в ответе.
        Ожидается прежний набор метрик периода без замены дневных строк.
        """
        # Given
        self.request.side_effect = [
            {"data": {"products": [product(100, openCount=200)]}},
            {"data": {"products": [product(100, openCount=250, orderCount=14)]}},
        ]
        self.assertEqual(funnel._sync_previous_day_store(STORE, DAY)["status"], "success")
        original = self.rows()
        self.enterContext(patch.object(db, "record_sync_health"))
        self.enterContext(
            patch.object(
                db, "get_unit_economics_1c_cabinet_settings", return_value=Mock(buyout_period_days=7)
            )
        )

        # When
        result = funnel.sync_weekly_metrics_store(STORE)
        (row,) = unit_economics_1c.get_funnel_product_metrics((STORE,))

        # Then
        self.assertEqual(result["status"], "success")
        self.assertEqual((row["orders_count"], row["cancel_count"], row["buyout_percent"]), (14, 3, 60))
        self.assertEqual((row["net_orders_count"], row["net_orders_amount"]), (11, 700))
        self.assertNotIn("open_count", row)
        self.assertEqual(self.rows(), original)

    # Тест-кейс: разовая дозагрузка отсутствующих дней и повтор с тем же прогрессом.
    # allureid: 70877cc2-5d51-478a-854a-43be13054488
    def test_backfill_only_replaces_requested_days_once(self):
        """Тест-кейс: дозагрузка 7–9 декабря перед штатным окном 10–16 декабря.
        Ожидается сохранение открытий для трёх дат без изменения заказов и повторной записи.
        """
        # Given
        start = date(2026, 12, 7)
        days = backfill.days_between(start, DAY)
        path = self.directory / "state.json"
        self.request.return_value = {"data": {"products": [product(100)]}}
        for day in days:
            self.assertEqual(funnel._sync_previous_day_store(STORE, day)["status"], "success")
        self.request.return_value = {"data": {"products": [product(100, openCount=80)]}}
        with patch.object(
            funnel,
            "_days_to_sync",
            return_value=backfill.days_between(date(2026, 12, 10), date(2026, 12, 16)),
        ):
            self.assertEqual(funnel.sync_store(STORE)["status"], "success")
        outside = self.rows()[3:]
        client = Mock()
        client.request.return_value = {"data": {"products": [product(100, openCount=210)]}}

        # When
        backfill.load_store(STORE, client, days, backfill.Checkpoint(path, start, DAY, [STORE]))
        loaded = self.rows()
        client.request.side_effect = AssertionError("Повторная загрузка завершённого дня")
        resumed = backfill.Checkpoint(path, start, DAY, [STORE])
        backfill.load_store(STORE, client, days, resumed)
        backfill.verify(resumed)

        # Then
        self.assertEqual(self.rows(), loaded)
        self.assertEqual(len(loaded), 10)
        self.assertEqual(loaded[3:], outside)
        self.assertEqual([row.get("open_count") for row in loaded[:3]], [210] * 3)
        self.assertEqual([(row["orders_count"], row["cancel_count"]) for row in loaded], [(10, 3)] * 10)
