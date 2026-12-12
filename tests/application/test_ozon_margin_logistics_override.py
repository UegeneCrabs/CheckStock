import unittest
from datetime import UTC, datetime
from decimal import Decimal

from app.core.constants import OZON_MARGIN, OzonCalendarField
from app.dto.ozon_calendar import OzonCalendarJournal, OzonCalendarOverride
from app.dto.ozon_margin import OzonMarginInputs, OzonMarginSnapshot
from app.economics.ozon_calendar import effective
from app.ozon.margin_normalizer import day_margin


class MarginLogisticsOverrideTests(unittest.TestCase):
    # Тест-кейс: при повторном расчёте действует ручная логистика, а тариф сохраняется в источнике.
    # allureid: b67115f9-ba1d-4275-aad2-591592a068be
    def test_manual_logistics_after_tariff_recovery(self):
        """Тест-кейс: ручная корректировка тарифной оценки.
        Ожидается ручной расход, исходная оценка в журнале и сохранение пропуска рекламы.
        """
        # Given
        stamp = datetime(2026, 12, 11, 17, tzinfo=UTC)
        source = OzonMarginSnapshot(
            store_slug="tris",
            article="A",
            day=stamp.date(),
            observed_at=stamp,
            inputs=OzonMarginInputs(logistics_amount=Decimal(100)),
            buyout_percent=Decimal(90),
            issues=("logistics_estimated", OZON_MARGIN.storage_partial),
        )
        journal = OzonCalendarJournal(
            source=source,
            original=source,
            overrides=(OzonCalendarOverride(field=OzonCalendarField.LOGISTICS, value=Decimal(75)),),
        )

        # When
        manual = effective(journal)
        repeated = effective(journal.model_copy(update={"source": manual}))
        day = day_margin(stamp.date(), repeated, 1, None)
        restored = effective(journal.model_copy(update={"overrides": ()}))
        zero_orders = day_margin(stamp.date(), restored, 0, Decimal("5.00"))

        # Then
        self.assertEqual(manual, repeated)
        self.assertEqual(day.inputs.logistics_amount, Decimal(75))
        self.assertEqual(day.issues, (OZON_MARGIN.storage_partial,))
        self.assertIsNone(day.profit)
        self.assertIn(OZON_MARGIN.advertising_missing, day.missing)
        self.assertEqual(restored.inputs.logistics_amount, Decimal(100))
        self.assertIn("logistics_estimated", restored.issues)
        self.assertEqual(zero_orders.profit, Decimal("-5.00"))
        self.assertNotIn("logistics_estimated", zero_orders.issues)
