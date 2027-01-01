import unittest
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

from app.core.constants import AdvertisingKind
from app.dto.ozon_advertising import AdvertisingCorrection, AdvertisingPeriod, AllProductsOrdersReport
from app.dto.ozon_cabinet import OzonEffectiveBuyout
from app.dto.ozon_calendar import (
    OzonCalendarJournal,
    OzonCalendarOverride,
    OzonCalendarProduct,
    OzonCalendarProductSource,
    OzonCalendarSources,
)
from app.dto.ozon_history import OzonHistoryEvidence, OzonHistoryQuery
from app.economics import ozon_calendar
from app.economics.ozon_margin import calculate_day
from app.economics.ozon_reports import daily
from app.ozon.advertising_normalizer import (
    all_product_facts,
    breakdown,
    source_days,
    spend_days,
    window_adjustments,
)
from app.ozon.advertising_read_index import AdvertisingReadIndex
from app.ozon.drr import metrics
from app.ozon.history_normalizer import history_days
from tests.economics.ozon_margin_fixture import OWN, D, S, orders, period_result, reports, result, saved

DAY = AdvertisingPeriod(start=D, end=D)
SPEND = Decimal("2952.88")
PROFIT = Decimal("4547.12")


def history(snapshot, statuses):
    evidence = OzonHistoryEvidence(
        turnover=orders(), advertising=statuses, stocks=(), prices=(), margins=(snapshot,)
    )
    return history_days(OzonHistoryQuery(store=S, article="A"), DAY, evidence)[0]


class MarginTests(unittest.TestCase):
    def calculate(self, statuses, article="A", snapshot=None, turnover=None):
        index = AdvertisingReadIndex(source_days(DAY, statuses))

        def spend(product, defaults=None):
            return spend_days(
                (D,), index.article(product), article=product, credentials_present=True, defaults=defaults
            )[0]

        defaults = {D: spend("")}
        if article == "B":
            spend("A", defaults)

        def margin(expense):
            return calculate_day(S, article, D, snapshot or saved(article), turnover or orders(), expense)

        direct = spend(article)
        cached = spend(article, defaults)
        self.assertEqual(direct, cached)
        self.assertEqual(margin(direct), margin(cached))
        self.assertEqual(set(direct.model_dump()), {"day", "amount", "breakdown", "complete", "stale"})
        return margin(direct), direct

    def check_allocation(self, day, expense, before, extra, statuses):
        self.assertEqual(day, before)
        self.assertEqual(day.expected_buyouts, 3)
        self.assertEqual(day.advertising_spend, SPEND)
        self.assertEqual(day.inputs.advertising_amount, Decimal("984.29"))
        self.assertEqual(day.margin, Decimal("1515.71"))
        self.assertEqual(day.roi, Decimal("151.57"))
        self.assertEqual(day.profit, PROFIT)
        self.assertFalse(day.missing or day.issues)
        period = period_result(day)
        for coverage in (period.margin_coverage, period.roi_coverage):
            self.assertTrue(coverage.complete)
            self.assertEqual(coverage.dates, (D.isoformat(),))
        self.assertFalse(expense.complete)
        self.assertEqual(
            {e.kind for e in expense.breakdown if e.state == "partial"}, {kind for kind, _ in extra}
        )
        sources = source_days(DAY, statuses)
        actual = {
            k: breakdown(k, DAY, sources, article=None, credentials_present=True).amount
            for k in AdvertisingKind
        }
        self.assertEqual({k: v for k, v in actual.items() if v}, {k: Decimal(v) for k, v in extra})
        self.assertEqual(sum(actual.values()), Decimal("59.94"))

    def check_missing(self, day):
        self.assertIsNone(day.advertising_spend)
        self.assertIsNone(day.inputs.advertising_amount)
        self.assertIsNone(day.margin)
        self.assertIsNone(day.profit)
        self.assertIsNone(day.roi)
        self.assertIn("advertising_spend", day.missing)
        self.assertIn("advertising_amount", day.missing)
        self.assertIn("advertising_partial", day.issues)
        period = period_result(day)
        self.assertIsNone(period.margin)
        for coverage in (period.margin_coverage, period.roi_coverage):
            self.assertEqual(coverage.missing_dates, (D.isoformat(),))
            self.assertFalse(coverage.complete)

    # Тест-кейс: Без артикула в cpc.
    # allureid: 3a10f78b-ca2b-4f24-807e-75c193dfe2d6
    def test_unallocated_cpc(self):
        """Тест-кейс: Без артикула в cpc.
        Ожидается полная прибыль A 4 547,12 ₽ при частичной рекламной сводке.
        """
        # Given
        extra = (("cpc", "59.94"),)
        before = result(statuses=reports(extra=()))
        statuses = reports(extra=extra)
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_allocation(day, expense, before, extra, statuses)

    # Тест-кейс: Без артикула в cpo_selected.
    # allureid: 830c36da-7c3b-45d2-8bd6-0089d99018f9
    def test_unallocated_cpo_selected(self):
        """Тест-кейс: Без артикула в cpo_selected.
        Ожидается полная прибыль A 4 547,12 ₽ при частичной рекламной сводке.
        """
        # Given
        extra = (("cpo_selected", "59.94"),)
        before = result(statuses=reports(extra=()))
        statuses = reports(extra=extra)
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_allocation(day, expense, before, extra, statuses)

    # Тест-кейс: Без артикула в cpo_combo.
    # allureid: 0ffe27b9-c772-4780-8c9d-dba88b4e6092
    def test_unallocated_cpo_combo(self):
        """Тест-кейс: Без артикула в cpo_combo.
        Ожидается полная прибыль A 4 547,12 ₽ при частичной рекламной сводке.
        """
        # Given
        extra = (("cpo_combo", "59.94"),)
        before = result(statuses=reports(extra=()))
        statuses = reports(extra=extra)
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_allocation(day, expense, before, extra, statuses)

    # Тест-кейс: Без артикула в cpo_all.
    # allureid: c69a4761-6ecf-4b70-bd62-4ee0ee59cb3e
    def test_unallocated_cpo_all(self):
        """Тест-кейс: Без артикула в cpo_all.
        Ожидается полная прибыль A 4 547,12 ₽ при частичной рекламной сводке.
        """
        # Given
        extra = (("cpo_all", "59.94"),)
        before = result(statuses=reports(extra=()))
        statuses = reports(extra=extra)
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_allocation(day, expense, before, extra, statuses)

    # Тест-кейс: Без артикула в cpc + cpo_selected.
    # allureid: 912d2c39-494b-4c94-9c2a-97fc11a5e03e
    def test_unallocated_cpc_cpo_selected(self):
        """Тест-кейс: Без артикула в cpc + cpo_selected.
        Ожидается полная прибыль A 4 547,12 ₽ при частичной рекламной сводке.
        """
        # Given
        extra = (
            ("cpc", "29.97"),
            ("cpo_selected", "29.97"),
        )
        before = result(statuses=reports(extra=()))
        statuses = reports(extra=extra)
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_allocation(day, expense, before, extra, statuses)

    # Тест-кейс: Без артикула в cpc + cpo_combo.
    # allureid: 0ee2fbe4-9b7a-464a-8c5b-3476ed536021
    def test_unallocated_cpc_cpo_combo(self):
        """Тест-кейс: Без артикула в cpc + cpo_combo.
        Ожидается полная прибыль A 4 547,12 ₽ при частичной рекламной сводке.
        """
        # Given
        extra = (
            ("cpc", "29.97"),
            ("cpo_combo", "29.97"),
        )
        before = result(statuses=reports(extra=()))
        statuses = reports(extra=extra)
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_allocation(day, expense, before, extra, statuses)

    # Тест-кейс: Без артикула в cpo_selected + cpo_combo.
    # allureid: 05a985b6-6c93-46b7-b28c-06a880e3d010
    def test_unallocated_cpo_selected_cpo_combo(self):
        """Тест-кейс: Без артикула в cpo_selected + cpo_combo.
        Ожидается полная прибыль A 4 547,12 ₽ при частичной рекламной сводке.
        """
        # Given
        extra = (
            ("cpo_selected", "29.97"),
            ("cpo_combo", "29.97"),
        )
        before = result(statuses=reports(extra=()))
        statuses = reports(extra=extra)
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_allocation(day, expense, before, extra, statuses)

    # Тест-кейс: Без артикула в cpc + cpo_all.
    # allureid: 5aeb8e2c-4b43-4542-9483-e70d26e272ad
    def test_unallocated_cpc_cpo_all(self):
        """Тест-кейс: Без артикула в cpc + cpo_all.
        Ожидается полная прибыль A 4 547,12 ₽ при частичной рекламной сводке.
        """
        # Given
        extra = (
            ("cpc", "29.97"),
            ("cpo_all", "29.97"),
        )
        before = result(statuses=reports(extra=()))
        statuses = reports(extra=extra)
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_allocation(day, expense, before, extra, statuses)

    # Тест-кейс: Без артикула в cpo_selected + cpo_all.
    # allureid: d0479da0-af49-4d3b-af4b-64298d47a064
    def test_unallocated_cpo_selected_cpo_all(self):
        """Тест-кейс: Без артикула в cpo_selected + cpo_all.
        Ожидается полная прибыль A 4 547,12 ₽ при частичной рекламной сводке.
        """
        # Given
        extra = (
            ("cpo_selected", "29.97"),
            ("cpo_all", "29.97"),
        )
        before = result(statuses=reports(extra=()))
        statuses = reports(extra=extra)
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_allocation(day, expense, before, extra, statuses)

    # Тест-кейс: Без артикула в cpo_combo + cpo_all.
    # allureid: 6fd73638-0a5c-41d2-9669-80b0bf285830
    def test_unallocated_cpo_combo_cpo_all(self):
        """Тест-кейс: Без артикула в cpo_combo + cpo_all.
        Ожидается полная прибыль A 4 547,12 ₽ при частичной рекламной сводке.
        """
        # Given
        extra = (
            ("cpo_combo", "29.97"),
            ("cpo_all", "29.97"),
        )
        before = result(statuses=reports(extra=()))
        statuses = reports(extra=extra)
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_allocation(day, expense, before, extra, statuses)

    # Тест-кейс: Без артикула в cpc + cpo_selected + cpo_combo.
    # allureid: 092d0f6a-645d-4617-af60-76a221dafc0d
    def test_unallocated_cpc_cpo_selected_cpo_combo(self):
        """Тест-кейс: Без артикула в cpc + cpo_selected + cpo_combo.
        Ожидается полная прибыль A 4 547,12 ₽ при частичной рекламной сводке.
        """
        # Given
        extra = (
            ("cpc", "19.98"),
            ("cpo_selected", "19.98"),
            ("cpo_combo", "19.98"),
        )
        before = result(statuses=reports(extra=()))
        statuses = reports(extra=extra)
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_allocation(day, expense, before, extra, statuses)

    # Тест-кейс: Без артикула в cpc + cpo_selected + cpo_all.
    # allureid: 0578816e-df64-4297-9714-7b9bef9dc05d
    def test_unallocated_cpc_cpo_selected_cpo_all(self):
        """Тест-кейс: Без артикула в cpc + cpo_selected + cpo_all.
        Ожидается полная прибыль A 4 547,12 ₽ при частичной рекламной сводке.
        """
        # Given
        extra = (
            ("cpc", "19.98"),
            ("cpo_selected", "19.98"),
            ("cpo_all", "19.98"),
        )
        before = result(statuses=reports(extra=()))
        statuses = reports(extra=extra)
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_allocation(day, expense, before, extra, statuses)

    # Тест-кейс: Без артикула в cpc + cpo_combo + cpo_all.
    # allureid: e6d8ace1-28c7-493c-baf2-17d972f33eb3
    def test_unallocated_cpc_cpo_combo_cpo_all(self):
        """Тест-кейс: Без артикула в cpc + cpo_combo + cpo_all.
        Ожидается полная прибыль A 4 547,12 ₽ при частичной рекламной сводке.
        """
        # Given
        extra = (
            ("cpc", "19.98"),
            ("cpo_combo", "19.98"),
            ("cpo_all", "19.98"),
        )
        before = result(statuses=reports(extra=()))
        statuses = reports(extra=extra)
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_allocation(day, expense, before, extra, statuses)

    # Тест-кейс: Без артикула в cpo_selected + cpo_combo + cpo_all.
    # allureid: c92c64c3-7930-406b-b991-686d4e2b13b9
    def test_unallocated_cpo_selected_cpo_combo_cpo_all(self):
        """Тест-кейс: Без артикула в cpo_selected + cpo_combo + cpo_all.
        Ожидается полная прибыль A 4 547,12 ₽ при частичной рекламной сводке.
        """
        # Given
        extra = (
            ("cpo_selected", "19.98"),
            ("cpo_combo", "19.98"),
            ("cpo_all", "19.98"),
        )
        before = result(statuses=reports(extra=()))
        statuses = reports(extra=extra)
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_allocation(day, expense, before, extra, statuses)

    # Тест-кейс: Без артикула в cpc + cpo_selected + cpo_combo + cpo_all.
    # allureid: 56c063ad-f2fd-4bea-80a3-9ab2f9295e42
    def test_unallocated_cpc_cpo_selected_cpo_combo_cpo_all(self):
        """Тест-кейс: Без артикула в cpc + cpo_selected + cpo_combo + cpo_all.
        Ожидается полная прибыль A 4 547,12 ₽ при частичной рекламной сводке.
        """
        # Given
        extra = (
            ("cpc", "15.00"),
            ("cpo_selected", "15.00"),
            ("cpo_combo", "15.00"),
            ("cpo_all", "14.94"),
        )
        before = result(statuses=reports(extra=()))
        statuses = reports(extra=extra)
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_allocation(day, expense, before, extra, statuses)

    # Тест-кейс: Своя строка только по одному виду.
    # allureid: 3028da45-63b5-4b0e-8ac0-b5895a5cda3e
    def test_only_clicks(self):
        """Тест-кейс: Своя строка только по одному виду.
        Ожидается расход только по кликам без пропуска комбо.
        """
        # Given
        statuses = reports(own=(("cpc", "2952.88"),), extra=(("cpo_combo", "59.94"),))
        # When
        day, _ = self.calculate(statuses)
        # Then
        self.assertEqual(day, result(statuses=reports(extra=())))
        self.assertEqual(day.profit, PROFIT)
        self.assertFalse(day.issues or day.missing)

    # Тест-кейс: Товар без своих строк.
    # allureid: 9797ac22-9522-47b7-83bb-f300a1331938
    def test_no_own_rows(self):
        """Тест-кейс: Товар без своих строк.
        Ожидается нулевая реклама B даже при отсутствии чисел в рекламной сводке.
        """
        # Given
        extra = (("cpc", "15"), ("cpo_selected", "15"), ("cpo_combo", "15"), ("cpo_all", "14.94"))
        before = result("B", statuses=reports(extra=(), missing="campaigns"))
        # When
        day, expense = self.calculate(reports(extra=extra, missing="campaigns"), "B")
        # Then
        self.assertIsNone(expense.amount)
        self.assertFalse(expense.complete)
        self.assertEqual(day, before)
        self.assertEqual(day.advertising_spend, 0)
        self.assertEqual(day.inputs.advertising_amount, 0)
        self.assertEqual(day.margin, Decimal("2726.44"))
        self.assertEqual(day.profit, Decimal("5452.88"))
        self.assertEqual(day.roi, Decimal("272.64"))
        self.assertFalse(day.issues or day.missing)

    # Тест-кейс: Пустые успешные отчёты.
    # allureid: 5fb2bec2-218c-453d-baa5-178c5601b21d
    def test_empty(self):
        """Тест-кейс: Пустые успешные отчёты.
        Ожидается полная прибыль 7 500 ₽ при нулевом расходе.
        """
        # Given
        self.assertEqual(all_product_facts(AllProductsOrdersReport.model_validate({})), ())
        statuses = reports(own=(), extra=())
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.assertTrue(all(e.state == "ready" and e.amount == 0 for e in expense.breakdown))
        self.assertEqual(day.advertising_spend, 0)
        self.assertEqual(day.inputs.advertising_amount, 0)
        self.assertEqual(day.profit, 7500)
        self.assertEqual(day.margin, 2500)
        self.assertEqual(day.roi, 250)
        self.assertTrue(period_result(day).complete)

    # Тест-кейс: Подтверждённый ноль.
    # allureid: 7dbae3f3-0184-4c8c-9bca-8b94bc725c4f
    def test_zero(self):
        """Тест-кейс: Подтверждённый ноль.
        Ожидается полная прибыль 7 500 ₽ при нулевом расходе.
        """
        # Given
        statuses = reports(own=(("cpc", "0"),))
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.assertFalse(expense.complete)
        self.assertEqual(day.advertising_spend, 0)
        self.assertEqual(day.inputs.advertising_amount, 0)
        self.assertEqual(day.profit, 7500)
        self.assertEqual(day.margin, 2500)
        self.assertEqual(day.roi, 250)
        self.assertTrue(period_result(day).complete)

    # Тест-кейс: Необязательные виды.
    # allureid: cda91a87-3b54-49a0-a3db-a2a78193349d
    def test_optional(self):
        """Тест-кейс: Необязательные виды.
        Ожидается учёт баннера один раз при недоступном VK.
        """
        # Given
        own = (*OWN, ("banner", "100"))
        before = result(statuses=reports(own=own, extra=(), unavailable=("vk",)))
        # When
        day, expense = self.calculate(reports(own=own, unavailable=("vk",)))
        # Then
        self.assertEqual(day, before)
        self.assertIsNone(next(e.amount for e in expense.breakdown if e.kind == "vk"))
        self.assertEqual(day.advertising_spend, Decimal("3052.88"))
        self.assertEqual(day.profit, Decimal("4447.12"))
        self.assertEqual(day.margin, Decimal("1482.37"))
        self.assertEqual(day.roi, Decimal("148.24"))

    # Тест-кейс: Нет снимка cpc.
    # allureid: 4877836f-737a-4c42-aaf4-fd984c0aeda2
    def test_missing_cpc(self):
        """Тест-кейс: Нет снимка cpc.
        Ожидается пропуск дня при известной части расходов.
        """
        # Given
        statuses = reports(missing="cpc", extra=(("cpo_all", "59.94"),))
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_missing(day)
        self.assertEqual(expense.amount, Decimal("1752.88"))
        self.assertFalse(expense.complete)

    # Тест-кейс: Нет снимка selected.
    # allureid: b6de5744-51cd-4811-8763-93aedfb61817
    def test_missing_selected(self):
        """Тест-кейс: Нет снимка selected.
        Ожидается пропуск дня при известной части расходов.
        """
        # Given
        statuses = reports(missing="selected", extra=(("cpc", "59.94"),))
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_missing(day)
        self.assertEqual(expense.amount, Decimal("2200"))
        self.assertFalse(expense.complete)

    # Тест-кейс: Нет снимка all_products.
    # allureid: 6a5ab2f6-7f62-419e-a7eb-7a542e08bae6
    def test_missing_all_products(self):
        """Тест-кейс: Нет снимка all_products.
        Ожидается пропуск дня при известной части расходов.
        """
        # Given
        statuses = reports(missing="all_products", extra=(("cpc", "59.94"),))
        # When
        day, expense = self.calculate(statuses)
        # Then
        self.check_missing(day)
        self.assertEqual(expense.amount, Decimal("1952.88"))
        self.assertFalse(expense.complete)

    # Тест-кейс: Недоступен cpc.
    # allureid: 9a4f82f6-56eb-4d0b-b46c-9b9c161d8dc4
    def test_unavailable_cpc(self):
        """Тест-кейс: Недоступен cpc.
        Ожидается пропуск только после потери доступности вида при одинаковом статусе partial.
        """
        # Given
        extra = (("cpc", "59.94"),)
        before, initial = self.calculate(reports(extra=extra))
        # When
        day, expense = self.calculate(reports(extra=extra, unavailable=("cpc",)))
        # Then
        self.check_missing(day)
        for value in (initial, expense):
            part = next(e for e in value.breakdown if e.kind == "cpc")
            self.assertEqual(part.state, "partial")
            self.assertIsNotNone(part.amount)
        self.assertEqual(before.profit, PROFIT)

    # Тест-кейс: Недоступен cpo_selected.
    # allureid: 52078874-d987-4de7-bc93-2d4490822ea6
    def test_unavailable_cpo_selected(self):
        """Тест-кейс: Недоступен cpo_selected.
        Ожидается пропуск только после потери доступности вида при одинаковом статусе partial.
        """
        # Given
        extra = (("cpo_selected", "59.94"),)
        before, initial = self.calculate(reports(extra=extra))
        # When
        day, expense = self.calculate(reports(extra=extra, unavailable=("cpo_selected",)))
        # Then
        self.check_missing(day)
        for value in (initial, expense):
            part = next(e for e in value.breakdown if e.kind == "cpo_selected")
            self.assertEqual(part.state, "partial")
            self.assertIsNotNone(part.amount)
        self.assertEqual(before.profit, PROFIT)

    # Тест-кейс: Недоступен cpo_combo.
    # allureid: c2407d4b-fb54-4271-94cb-12b5c3c8e4a7
    def test_unavailable_cpo_combo(self):
        """Тест-кейс: Недоступен cpo_combo.
        Ожидается пропуск только после потери доступности вида при одинаковом статусе partial.
        """
        # Given
        extra = (("cpo_combo", "59.94"),)
        before, initial = self.calculate(reports(extra=extra))
        # When
        day, expense = self.calculate(reports(extra=extra, unavailable=("cpo_combo",)))
        # Then
        self.check_missing(day)
        for value in (initial, expense):
            part = next(e for e in value.breakdown if e.kind == "cpo_combo")
            self.assertEqual(part.state, "partial")
            self.assertIsNotNone(part.amount)
        self.assertEqual(before.profit, PROFIT)

    # Тест-кейс: Недоступен cpo_all.
    # allureid: bdac24b3-8498-4a6e-9a63-23bfd638b5be
    def test_unavailable_cpo_all(self):
        """Тест-кейс: Недоступен cpo_all.
        Ожидается пропуск только после потери доступности вида при одинаковом статусе partial.
        """
        # Given
        extra = (("cpo_all", "59.94"),)
        before, initial = self.calculate(reports(extra=extra))
        # When
        day, expense = self.calculate(reports(extra=extra, unavailable=("cpo_all",)))
        # Then
        self.check_missing(day)
        for value in (initial, expense):
            part = next(e for e in value.breakdown if e.kind == "cpo_all")
            self.assertEqual(part.state, "partial")
            self.assertIsNotNone(part.amount)
        self.assertEqual(before.profit, PROFIT)

    # Тест-кейс: Перерасход CPO.
    # allureid: 2b3f67b2-9cbd-49a5-966b-85c9509bbcbd
    def test_over_expenses(self):
        """Тест-кейс: Перерасход CPO.
        Ожидается перерасход 10 ₽ отдельно от рекламы магазина и пропуск расчёта.
        """
        # Given
        statuses = reports(over=10)
        sources = source_days(DAY, statuses)
        # When
        day, expense = self.calculate(statuses)
        (adjustment,) = window_adjustments(sources)
        # Then
        self.check_missing(day)
        self.assertEqual(expense.amount, SPEND)
        self.assertEqual(adjustment.over_expenses, 10)
        self.assertEqual(adjustment.period, DAY)
        self.assertEqual(
            breakdown(AdvertisingKind.CPC, DAY, sources, article=None, credentials_present=True).amount,
            Decimal("59.94"),
        )

    # Тест-кейс: Ошибка после успешной версии.
    # allureid: 600a9200-7b65-4504-b20a-5db3856f4269
    def test_late_error(self):
        """Тест-кейс: Ошибка после успешной версии.
        Ожидается сохранение расчёта по принятой версии с признаком устаревания.
        """
        # Given
        statuses = reports(stale="cpc")
        # When
        day, expense = self.calculate(statuses)
        period = period_result(day)
        point = history(saved(), statuses)
        ratio = metrics(
            DAY,
            orders(),
            source_days(DAY, statuses),
            store=S,
            article="A",
            buyout=OzonEffectiveBuyout(percent=50),
        )
        # Then
        self.assertTrue(expense.stale)
        self.assertEqual(day.profit, PROFIT)
        self.assertEqual(day.advertising_spend, SPEND)
        self.assertEqual(day.roi, Decimal("151.57"))
        self.assertEqual(day.issues, ("advertising_partial",))
        self.assertFalse(day.missing)
        self.assertIn("margin", point.stale_fields)
        self.assertEqual(ratio.coverage.days, 0)
        for coverage in (period.margin_coverage, period.roi_coverage):
            self.assertFalse(coverage.complete)
            self.assertEqual(coverage.partial_dates, (D.isoformat(),))
            self.assertFalse(coverage.missing_dates)

    # Тест-кейс: Пропуск цены при сохранённом итоге.
    # allureid: 77ea321c-751a-4d67-a309-fb52df1874c9
    def test_price_gap(self):
        """Тест-кейс: Пропуск цены при сохранённом итоге.
        Ожидается пропуск цены без подстановки старых 777 ₽.
        """
        # Given
        snapshot = saved().model_copy(
            update={
                "inputs": saved().inputs.model_copy(update={"seller_price": None}),
                "daily_profit_rub": Decimal(777),
                "daily_margin_percent": Decimal(12),
            }
        )
        # When
        day, _ = self.calculate(reports(), snapshot=snapshot)
        point = history(snapshot, reports())
        # Then
        self.assertIsNone(point.margin_rub)
        self.assertIsNone(point.margin_percent)
        self.assertEqual(day, self.calculate(reports(extra=()), snapshot=snapshot)[0])
        self.assertEqual(day.missing, ("seller_price",))
        self.assertEqual(day.advertising_spend, SPEND)
        self.assertFalse(day.issues)
        self.assertIsNone(day.profit)
        self.assertIsNone(day.roi)

    # Тест-кейс: Неизвестны заказы.
    # allureid: 25346388-d8ec-4158-9532-270f9cc43fee
    def test_unknown_orders(self):
        """Тест-кейс: Неизвестны заказы.
        Ожидается известный расход и неизвестная база выкупов.
        """
        # Given
        turnover = replace(orders(), products={}, confirmed_days={}, eligible_days={})
        # When
        day, _ = self.calculate(reports(), turnover=turnover)
        before, _ = self.calculate(reports(extra=()), turnover=turnover)
        # Then
        self.assertEqual(day, before)
        self.assertEqual(day.advertising_spend, SPEND)
        self.assertIn("orders_count", day.missing)
        self.assertNotIn("advertising_spend", day.missing)
        self.assertNotIn("advertising_partial", day.issues)
        self.assertIsNone(day.expected_buyouts)
        self.assertIsNone(day.profit)
        self.assertIsNone(day.margin)
        self.assertIsNone(day.roi)

    # Тест-кейс: Неизвестен выкуп.
    # allureid: c452272c-c16f-49a4-9479-beb5f8c362e4
    def test_unknown_buyout(self):
        """Тест-кейс: Неизвестен выкуп.
        Ожидается известный расход и неизвестная база выкупов.
        """
        # Given
        snapshot = saved().model_copy(update={"buyout_percent": None})
        # When
        day, _ = self.calculate(reports(), snapshot=snapshot)
        before, _ = self.calculate(reports(extra=()), snapshot=snapshot)
        # Then
        self.assertEqual(day, before)
        self.assertEqual(day.advertising_spend, SPEND)
        self.assertIn("buyout_percent", day.missing)
        self.assertNotIn("advertising_spend", day.missing)
        self.assertNotIn("advertising_partial", day.issues)
        self.assertIsNone(day.expected_buyouts)
        self.assertIsNone(day.profit)
        self.assertIsNone(day.margin)
        self.assertIsNone(day.roi)

    # Тест-кейс: Оценки логистики и хранения.
    # allureid: 5676ac42-5bbe-4c57-a3a0-a72a5cdf4c78
    def test_estimates(self):
        """Тест-кейс: Оценки логистики и хранения.
        Ожидается сохранение обеих оценок и частичной даты.
        """
        # Given
        issues = ("logistics_estimated", "storage_estimated")
        snapshot = saved().model_copy(update={"issues": issues})
        # When
        day, _ = self.calculate(reports(), snapshot=snapshot)
        point = history(snapshot, reports())
        # Then
        self.assertEqual(day, self.calculate(reports(extra=()), snapshot=snapshot)[0])
        self.assertEqual(day.issues, issues)
        self.assertEqual(day.profit, PROFIT)
        self.assertTrue(point.logistics_estimated and point.storage_estimated)
        self.assertEqual(period_result(day).margin_coverage.partial_dates, (D.isoformat(),))

    # Тест-кейс: Нулевой выкуп со своим расходом.
    # allureid: 682c0ba4-ec0c-4ce4-9d67-f4323f3f33da
    def test_zero_rate(self):
        """Тест-кейс: Нулевой выкуп со своим расходом.
        Ожидается прибыль в размере минус собственная реклама.
        """
        # Given
        snapshot = saved().model_copy(update={"buyout_percent": Decimal(0)})
        # When
        day, _ = self.calculate(reports(), "A", snapshot=snapshot)
        detail = daily(day, 5)
        # Then
        self.assertEqual(day.expected_buyouts, 0)
        self.assertEqual(day.purchase_value, 0)
        self.assertIsNone(day.margin)
        self.assertIsNone(day.roi)
        self.assertEqual(day.profit, -SPEND)
        self.assertFalse(day.missing or day.issues)
        self.assertTrue(detail.available and detail.complete)

    # Тест-кейс: Подтверждённое отсутствие заказов.
    # allureid: 95dcf9df-2001-4ef1-8a16-9b561c1392f1
    def test_zero_orders(self):
        """Тест-кейс: Подтверждённое отсутствие заказов.
        Ожидается прибыль в размере минус собственная реклама.
        """
        # Given
        turnover = replace(orders(), products={})
        # When
        day, _ = self.calculate(reports(), "A", turnover=turnover)
        detail = daily(day, 0)
        # Then
        self.assertEqual(day.expected_buyouts, 0)
        self.assertEqual(day.purchase_value, 0)
        self.assertIsNone(day.margin)
        self.assertIsNone(day.roi)
        self.assertEqual(day.profit, -SPEND)
        self.assertFalse(day.missing or day.issues)
        self.assertTrue(detail.available and detail.complete)

    # Тест-кейс: Нет выкупов и своих расходов.
    # allureid: d11a1be6-c97b-4501-9c56-cbd50565f24e
    def test_no_orders_or_spend(self):
        """Тест-кейс: Нет выкупов и своих расходов.
        Ожидается прибыль в размере минус собственная реклама.
        """
        # Given
        turnover = replace(orders(), products={})
        # When
        day, _ = self.calculate(reports(), "B", turnover=turnover)
        detail = daily(day, 0)
        # Then
        self.assertEqual(day.expected_buyouts, 0)
        self.assertEqual(day.purchase_value, 0)
        self.assertIsNone(day.margin)
        self.assertIsNone(day.roi)
        self.assertEqual(day.profit, 0)
        self.assertFalse(day.missing or day.issues)
        self.assertTrue(detail.available and detail.complete)

    # Тест-кейс: При нуле выкупов нет обязательного отчёта.
    # allureid: d0a8cbfa-2346-4c74-90c7-6d5385eef93b
    def test_missing_at_zero(self):
        """Тест-кейс: При нуле выкупов нет обязательного отчёта.
        Ожидается пропуск расхода и прибыли.
        """
        # Given
        turnover = replace(orders(), products={})
        # When
        day, _ = self.calculate(reports(missing="all_products"), "A", turnover=turnover)
        detail = daily(day, 0)
        # Then
        self.assertEqual(day.expected_buyouts, 0)
        self.assertEqual(day.purchase_value, 0)
        self.assertIsNone(day.margin)
        self.assertIsNone(day.roi)
        self.assertIsNone(day.profit)
        self.assertEqual(day.missing, ("advertising_spend",))
        self.assertFalse(detail.available or detail.complete)

    # Тест-кейс: Дни с разной полнотой.
    # allureid: 18b4619d-4ba9-424d-b1f2-f7fd7be44c5a
    def test_mixed_dates(self):
        """Тест-кейс: Дни с разной полнотой.
        Ожидается совпадение базы ROI и дат прибыли.
        """
        # Given
        first, second = D - timedelta(days=2), D - timedelta(days=1)
        snapshot = saved(day=second).model_copy(
            update={"inputs": saved().inputs.model_copy(update={"seller_price": None})}
        )
        spending = spend_days(
            (second,),
            source_days(AdvertisingPeriod(start=second, end=second), reports(second, extra=())),
            article="A",
            credentials_present=True,
        )[0]
        gap = calculate_day(S, "A", second, snapshot, orders(second), spending)
        # When
        period = period_result(result(day=first), gap, result(statuses=reports(stale="cpc", extra=())))
        # Then
        self.assertEqual(period.margin, 9094.24)
        self.assertEqual(period.roi_purchase_value, 6000)
        self.assertEqual(period.roi, 151.57)
        for coverage in (period.margin_coverage, period.roi_coverage):
            self.assertEqual(coverage.dates, (first.isoformat(), D.isoformat()))
            self.assertEqual(coverage.partial_dates, (D.isoformat(),))
            self.assertEqual(coverage.missing_dates, (second.isoformat(),))
            self.assertFalse(coverage.complete)

    # Тест-кейс: Старые числа на графике.
    # allureid: a4098225-d44e-45f4-84e5-cca8c61c177f
    def test_recalculated_history(self):
        """Тест-кейс: Старые числа на графике.
        Ожидается пересчёт по снимку дня без резервного значения.
        """
        # Given
        snapshot = saved().model_copy(
            update={"daily_profit_rub": Decimal(777), "daily_margin_percent": Decimal(12)}
        )
        original = snapshot.model_dump_json()
        # When
        point = history(snapshot, reports())
        # Then
        self.assertEqual(point.margin_rub, PROFIT)
        self.assertEqual(point.margin_percent, Decimal("37.89"))
        self.assertNotIn("margin", point.stale_fields + point.partial_fields)
        self.assertIn("ads", point.partial_fields)
        self.assertEqual(point.advertising_rub, SPEND)
        self.assertEqual(snapshot.model_dump_json(), original)

    # Тест-кейс: Поправка календаря.
    # allureid: aed0618d-ae60-4508-9f0f-14ac98c1bf8d
    def test_journal(self):
        """Тест-кейс: Поправка календаря.
        Ожидается полный расчёт с поправкой логистики без изменения исходника.
        """
        # Given
        snapshot = saved()
        journal = OzonCalendarJournal(
            source=snapshot,
            original=snapshot,
            overrides=(OzonCalendarOverride(field="logistics_amount", value=120),),
        )
        product = OzonCalendarProduct(article="A", name="A", barcode="1")
        sources = OzonCalendarSources(
            products=(OzonCalendarProductSource(product=product, journal=journal),),
            first_day=D,
            turnover=orders(),
            advertising=reports(),
            credentials_present=True,
        )
        # When
        day = ozon_calendar.days(sources, S, D)[0].calculation
        calendar = ozon_calendar.result(day)
        point = history(ozon_calendar.effective(journal), reports())
        detail = daily(day, 5)
        # Then
        self.assertTrue(calendar.complete and calendar.daily_complete)
        self.assertEqual(calendar.day_profit, 4487.12)
        self.assertEqual(calendar.margin, 1495.71)
        self.assertEqual(calendar.roi, 149.57)
        self.assertEqual(detail.day_profit, calendar.day_profit)
        self.assertEqual(point.margin_percent, Decimal("37.39"))
        self.assertEqual(point.margin_rub, day.profit)
        self.assertEqual(journal.source.inputs.logistics_amount, 100)
        self.assertEqual(len(journal.overrides), 1)

    # Тест-кейс: Прочие расходы и корректировка окна.
    # allureid: 803171e3-6405-4ab6-8518-668977febb44
    def test_correction(self):
        """Тест-кейс: Прочие расходы и корректировка окна.
        Ожидается вычет только 40 ₽ прочих расходов на штуку.
        """
        # Given
        window = AdvertisingPeriod(start=D - timedelta(days=1), end=D)
        correction = AdvertisingCorrection(campaign_id="1", kind="cpc", amount=7)
        statuses = tuple(
            s.model_copy(
                update={
                    "period": window,
                    "snapshot": s.snapshot.model_copy(
                        update={"period": window, "corrections": (correction,)}
                    ),
                }
            )
            if s.source == "cpc"
            else s
            for s in reports()
        )
        snapshot = saved().model_copy(
            update={"inputs": saved().inputs.model_copy(update={"unallocated_amount": Decimal(40)})}
        )
        # When
        day, _ = self.calculate(statuses, snapshot=snapshot)
        detail = daily(day, 5)
        sources = source_days(DAY, statuses)
        (adjustment,) = window_adjustments(sources)
        # Then
        self.assertEqual(adjustment.period, window)
        self.assertEqual(adjustment.corrections, (correction,))
        self.assertEqual(
            breakdown(AdvertisingKind.CPC, DAY, sources, article=None, credentials_present=True).amount,
            Decimal("59.94"),
        )
        self.assertEqual(detail.unallocated_value, 40)
        self.assertEqual(detail.advertising_spend, 2952.88)
        self.assertEqual(detail.day_profit, 4427.12)
        self.assertTrue(detail.complete)
