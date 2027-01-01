import unittest
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from app.core.constants import OZON_CABINET
from app.dto.ozon_advertising import AdvertisingPeriod
from app.dto.ozon_analytics import OzonAnalyticsCatalog, OzonAnalyticsSourceBundle
from app.dto.ozon_cabinet import OzonBuyoutProduct, OzonBuyoutSnapshot, OzonCabinetRecord, OzonEffectiveBuyout
from app.dto.ozon_economics import OzonCoverage, OzonTurnoverValue
from app.economics.ozon_margin import current
from app.ozon.advertising_normalizer import period_days, source_days, traffic_metrics
from app.ozon.analytics_normalizer import OzonAnalyticsCalculator
from app.ozon.drr import calculator, calculator_advertising_period, metrics
from tests.economics.ozon_margin_fixture import NOW, D, S, T, orders, period_result, reports, result, saved
from tests.web.test_ozon_product_list import product

BUYOUT = OzonEffectiveBuyout(
    percent=50,
    actual_percent=50,
    state="available",
    period_from=T - timedelta(days=30),
    period_to=T - timedelta(days=1),
    observed_at=NOW,
)
DAY = AdvertisingPeriod(start=D, end=D)


def turnover(window):
    covered = {S: frozenset(period_days(window))}
    return replace(orders(), eligible_days=covered, confirmed_days=covered)


def week_reports(window, active, now=NOW):
    return tuple(
        s
        for day in period_days(window)
        for s in (active if day == D else reports(day, own=(), extra=(), now=now))
    )


def analyzer(extra=None):
    start = D - timedelta(days=1)
    window = AdvertisingPeriod(start=start, end=start + timedelta(days=6))
    days = period_days(window)
    today = T + timedelta(days=5)
    instant = NOW + timedelta(days=5)
    buyouts = tuple(
        OzonBuyoutSnapshot(
            store_slug=S,
            day=day,
            period_from=day - timedelta(days=30),
            period_to=day - timedelta(days=1),
            formula_version=OZON_CABINET.buyout_formula_version,
            observed_at=instant - (today - day),
            state="available",
            products=(OzonBuyoutProduct(article="A", received=3, cancelled=3, percent=50),),
        )
        for day in days
    )
    value = result(day=today, statuses=reports(today, extra=extra, now=instant))
    sales = OzonTurnoverValue(
        amount=20000,
        coverage=OzonCoverage(days=1, expected_days=1, dates=(str(today),), missing_dates=(), complete=True),
    )
    item = product(S, partial=False).model_copy(
        update={"article": "A", "current_economics": current(value, sales, net_orders_count=5)}
    )
    bundle = OzonAnalyticsSourceBundle(
        catalog=(OzonAnalyticsCatalog(store_slug=S, article="A", name="A"),),
        current=(item,),
        turnover=turnover(window),
        advertising=week_reports(window, reports(extra=extra, now=instant), instant),
        advertising_configured=frozenset({S}),
        cabinets=(OzonCabinetRecord(store_slug=S),),
        buyouts=buyouts,
        margins=tuple(saved(day=day) for day in days),
        prices=(),
        references=(),
        notes=(),
        comments=(),
        stocks=(),
        funnel=(),
        statuses=(),
    )
    with patch("app.ozon.analytics_normalizer.STORES", {S: SimpleNamespace(name=S)}):
        return OzonAnalyticsCalculator(bundle, instant).analyzer(start).rows[0]


class MarginQualityTests(unittest.TestCase):
    # Тест-кейс: Качество ROI в анализаторе.
    # allureid: c266915e-8ddf-4266-a881-49d0b7c31714
    def test_roi_quality(self):
        """Тест-кейс: Качество ROI в анализаторе.
        Ожидается полное качество ROI за неделю при частичном ДРР.
        """
        # Given
        with patch(
            "app.ozon.advertising_normalizer.completed_period",
            return_value=AdvertisingPeriod(start=D, end=T + timedelta(days=4)),
        ):
            before = analyzer(extra=())
        # When
        with patch(
            "app.ozon.advertising_normalizer.completed_period",
            return_value=AdvertisingPeriod(start=D, end=T + timedelta(days=4)),
        ):
            row = analyzer()
        # Then
        self.assertEqual(row.weights.profit, 4547.12)
        self.assertEqual(row.weights.purchase, 3000)
        self.assertEqual(round(row.roi, 2), 151.57)
        self.assertEqual(row.currentRoi, 151.57)
        for field in ("roi", "currentRoi"):
            self.assertEqual(row.quality[field], before.quality[field])
            self.assertTrue(row.quality[field].complete)
            self.assertFalse(row.quality[field].stale)
        self.assertIn(D, row.quality["roi"].known_dates)
        self.assertFalse(row.quality["drr"].complete)

    # Тест-кейс: Табличный ДРР.
    # allureid: 62f9d402-5e05-437e-9233-1cd8fe39e7a9
    def test_traffic(self):
        """Тест-кейс: Табличный ДРР.
        Ожидается независимое покрытие трафика, ДРР и маржи.
        """
        # Given
        statuses = []
        for s in reports():
            if s.source == "cpc":
                facts = tuple(
                    f.model_copy(
                        update={"clicks": 20 if f.article else 5, "impressions": 1000 if f.article else 100}
                    )
                    for f in s.snapshot.facts
                )
                s = s.model_copy(update={"snapshot": s.snapshot.model_copy(update={"facts": facts})})
            statuses.append(s)
        sources = source_days(DAY, tuple(statuses))
        # When
        ratio = metrics(DAY, orders(), sources, store=S, article="A", buyout=BUYOUT)
        before = metrics(
            DAY, orders(), source_days(DAY, reports(extra=())), store=S, article="A", buyout=BUYOUT
        )
        traffic = traffic_metrics(DAY, sources, article="A")
        period = period_result(result(statuses=tuple(statuses)))
        # Then
        self.assertEqual(ratio.drr, 29.5288)
        self.assertEqual(ratio.drr, before.drr)
        self.assertEqual(ratio.spend, Decimal("2952.88"))
        self.assertTrue(before.coverage.complete)
        self.assertEqual(ratio.coverage.partial_dates, (str(D),))
        self.assertEqual(traffic.impressions, 1000)
        self.assertEqual(traffic.clicks, 20)
        self.assertFalse(traffic.coverage.complete)
        self.assertTrue(period.margin_coverage.complete)

    # Тест-кейс: Недельный калькулятор при U в cpc.
    # allureid: 094a7bad-6b02-419b-9a36-19e6b3110027
    def test_week_cpc(self):
        """Тест-кейс: Недельный калькулятор при U в cpc.
        Ожидается неполная рекламная неделя при известной прибыли.
        """
        # Given
        window = calculator_advertising_period(T)
        active = reports(extra=(("cpc", "59.94"),))
        sources = source_days(window, week_reports(window, active))
        # When
        value = calculator(
            T, turnover(window), sources, store=S, article="A", buyout=BUYOUT, credentials_present=True
        )
        week = value.advertising_week
        day = result(statuses=active)
        # Then
        self.assertFalse(week.complete)
        self.assertEqual(week.partial_dates, (D,))
        self.assertIsNone(week.spend)
        self.assertIsNone(value.total_drr)
        self.assertIsNone(week.click_spend)
        self.assertIsNone(value.clicks.drr)
        self.assertEqual(week.order_spend, Decimal("1752.88"))
        self.assertEqual(value.orders.drr, 17.5288)
        self.assertEqual(day.profit, Decimal("4547.12"))
        self.assertFalse(day.issues)

    # Тест-кейс: Недельный калькулятор при U в cpo_all.
    # allureid: b144c2aa-061c-409c-b46d-1649a2242265
    def test_week_cpo_all(self):
        """Тест-кейс: Недельный калькулятор при U в cpo_all.
        Ожидается неполная рекламная неделя при известной прибыли.
        """
        # Given
        window = calculator_advertising_period(T)
        active = reports(extra=(("cpo_all", "59.94"),))
        sources = source_days(window, week_reports(window, active))
        # When
        value = calculator(
            T, turnover(window), sources, store=S, article="A", buyout=BUYOUT, credentials_present=True
        )
        week = value.advertising_week
        day = result(statuses=active)
        # Then
        self.assertFalse(week.complete)
        self.assertEqual(week.partial_dates, (D,))
        self.assertIsNone(week.spend)
        self.assertIsNone(value.total_drr)
        self.assertIsNone(week.order_spend)
        self.assertIsNone(value.orders.drr)
        self.assertEqual(week.click_spend, Decimal("1200"))
        self.assertEqual(value.clicks.drr, 12)
        self.assertEqual(day.profit, Decimal("4547.12"))
        self.assertFalse(day.issues)
