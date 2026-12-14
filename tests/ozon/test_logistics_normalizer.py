import unittest
from decimal import Decimal

from app.core.constants import OzonLogisticsPart, OzonLogisticsState
from app.dto.ozon_cabinet import OzonCabinetExpenses, OzonEffectiveBuyout, OzonEffectiveParameters
from app.dto.ozon_commissions import OzonCommissionData
from app.dto.ozon_logistics import (
    LogisticsData,
    LogisticsReturn,
    LogisticsScenario,
    ReturnLogistic,
    ReturnProduct,
)
from app.dto.ozon_margin import OzonMarginSource
from app.dto.ozon_prices import PriceValues
from app.dto.ozon_storage import StorageData
from app.economics.ozon_logistics_volume import calculate
from app.economics.ozon_margin import snapshot as margin_snapshot
from app.ozon.logistics_normalizer import normalize
from tests.ozon.logistics_fixture import NOW, PERIOD, charge, evidence, shipment


def mixed_evidence():
    return evidence(
        shipment("sale", "delivered", 10, charge(1, -1000, 10)),
        shipment("return", "cancelled", 2, charge(38, -10, 2), charge(39, -20, 2)),
        shipment("pending", "delivering", 1, charge(84, -15, sku="")),
    )


class ReturnPackagingTests(unittest.TestCase):
    # Тест-кейс: упаковка вернувшейся единицы без прогноза выкупа.
    # allureid: 5abff194-76b1-458c-a13a-6b7400cdf489
    def test_return_packaging_uses_retained_units(self):
        """Тест-кейс: возвращена одна из двух доставленных единиц.
        Ожидается 205 ₽ на оставленную единицу без прогноза выкупа.
        """
        # Given
        returned = LogisticsReturn(
            id=1,
            posting_number="sale",
            type="ClientReturn",
            product=ReturnProduct(sku="1", offer_id="A", quantity=1),
            logistic=ReturnLogistic(return_date=NOW.replace(day=12)),
        )
        source = evidence(
            shipment("sale", "delivered", 2, charge(1, -200, 2), charge(38, -5)), returns=(returned,)
        )
        # When
        (item,) = normalize("shop", source, ("A",), NOW, lambda _: None).products
        result = calculate(LogisticsScenario(cohorts=item.cohorts), None, PERIOD.day)
        # Then
        self.assertEqual(item.cohorts.retained_units, 1)
        self.assertEqual(item.cohorts.completed_expenses, 205)
        self.assertEqual(item.cohorts.early_expenses, 0)
        self.assertEqual(item.actual_per_unit, Decimal("205.00"))
        self.assertEqual(result.total, item.actual_per_unit)

    # Тест-кейс: корректировка платы за упаковку возврата.
    # allureid: 8bf29e92-eefb-4876-ba14-7199ea0d6f41
    def test_fee_correction_is_not_an_extra_unit(self):
        """Тест-кейс: на две единицы списано 10 ₽ и возвращено 2 ₽.
        Ожидается чистый расход 8 ₽ и итог 104 ₽ на штуку.
        """
        # Given
        source = evidence(
            shipment("sale", "delivered", 2, charge(1, -200, 2), charge(39, -10), charge(39, 2))
        )
        # When
        (item,) = normalize("shop", source, ("A",), NOW, lambda _: None).products
        # Then
        fee = next(entry for entry in item.charges if entry.type_id == 39)
        self.assertEqual((fee.part, fee.amount), (OzonLogisticsPart.EXTRA, 8))
        self.assertEqual(item.cohorts.completed_expenses, 208)
        self.assertEqual(item.cohorts.retained_units, 2)
        self.assertEqual(item.cohorts.early_expenses, 0)
        self.assertEqual(item.actual_per_unit, Decimal("104.00"))

    # Тест-кейс: упаковка возврата и упаковка перед продажей в одном окне.
    # allureid: 0d7643c7-d8ec-4803-98f7-387ec5911e9a
    def test_mixed_fees_flow_to_calculator_and_margin(self):
        """Тест-кейс: 38 и 39 по отмене, 84 по товару в пути.
        Ожидается 103 ₽ на выкуп плюс 30 ₽ на ожидаемый выкуп во всех расчётах.
        """
        # Given
        source = mixed_evidence()
        cabinet = OzonEffectiveParameters(
            target_drr_percent=0,
            target_roi_percent=0,
            expenses=OzonCabinetExpenses(),
            buyout=OzonEffectiveBuyout(percent=50),
        )
        # When
        (item,) = normalize("shop", source, ("A",), NOW, lambda _: 50).products
        scenario = LogisticsScenario(cohorts=item.cohorts, buyout_percent=Decimal(50))
        result = calculate(scenario, None, PERIOD.day)
        margin = margin_snapshot(
            OzonMarginSource(
                store_slug="shop",
                article="A",
                mp_product_id=None,
                purchase_price=None,
                fulfillment_cost=None,
                team_commission_percent=None,
            ),
            PriceValues(),
            OzonCommissionData(),
            LogisticsData(snapshot=item),
            StorageData(),
            cabinet,
            NOW,
        )
        # Then
        self.assertEqual(item.total_expenses, 1045)
        self.assertEqual(item.cohorts.completed_expenses, 1030)
        self.assertEqual(item.cohorts.retained_units, 10)
        self.assertEqual(item.cohorts.early_expenses, 15)
        self.assertEqual(item.cost_basis.expected_units, Decimal("0.5"))
        self.assertEqual(item.actual_per_unit, Decimal("133.00"))
        self.assertEqual(result.total, item.actual_per_unit)
        self.assertEqual(margin.inputs.logistics_amount, item.actual_per_unit)

    # Тест-кейс: переход из доставки в завершённую отмену.
    # allureid: 5352d676-db49-4c9b-b749-b3e5f84ef40f
    def test_pending_return_fees_wait_for_completion(self):
        """Тест-кейс: 15 ₽ по незавершённому отправлению с последующей отменой.
        Ожидается переход со 100 ₽ на 107,50 ₽ при двух выкупах.
        """
        # Given
        sale = shipment("sale", "delivered", 2, charge(1, -200, 2))

        def snapshot(status):
            source = evidence(sale, shipment("other", status, 1, charge(38, -5), charge(39, -10)))
            return normalize("shop", source, ("A",), NOW, lambda _: 90).products[0]

        # When
        pending = snapshot("delivering")
        final = snapshot("cancelled")
        # Then
        self.assertEqual(pending.state, OzonLogisticsState.PARTIAL)
        self.assertEqual(pending.cohorts.pending_delivery_expenses, 15)
        self.assertEqual(pending.cohorts.early_expenses, 0)
        self.assertEqual(pending.actual_per_unit, 100)
        self.assertEqual(final.cohorts.pending_delivery_expenses, 0)
        self.assertEqual(final.cohorts.retained_units, 2)
        self.assertEqual(final.actual_per_unit, Decimal("107.50"))

    # Тест-кейс: общие услуги 38 и 39 без SKU.
    # allureid: 6556c870-c3d7-471d-8fb8-4e883d965408
    def test_shared_packaging_follows_product_quantities(self):
        """Тест-кейс: общая упаковка распределяется в пропорции два к одному.
        Ожидается по 105 ₽ за штуку с сохранением общей суммы.
        """
        # Given
        source = evidence(
            shipment(
                "mixed",
                "delivered",
                2,
                charge(1, -200, 2),
                charge(1, -100, sku="2"),
                charge(38, -5, 3, sku=""),
                charge(39, -10, 3, sku=""),
                second=True,
            )
        )
        # When
        products = normalize("shop", source, ("A", "B"), NOW, lambda _: None).products
        # Then
        self.assertEqual(
            [(p.article, p.cohorts.completed_expenses) for p in products], [("A", 210), ("B", 105)]
        )
        self.assertEqual(sum(p.total_expenses for p in products), 315)
        for item in products:
            self.assertEqual(item.cohorts.early_expenses, 0)
            self.assertEqual(item.actual_per_unit, 105)

    # Тест-кейс: основная перевозка без SKU для разных товаров.
    # allureid: e0b6fb75-3702-46d4-8c4c-3f91e60e58ee
    def test_unallocated_main_service_is_rejected(self):
        """Тест-кейс: у общей основной перевозки нет SKU.
        Ожидается ошибка сопоставления и отсутствие результата.
        """
        # Given
        source = evidence(shipment("mixed", "delivered", 2, charge(1, -300, sku=""), second=True))
        # When
        with self.assertRaises(ValueError) as raised:
            normalize("shop", source, ("A", "B"), NOW, lambda _: None)
        # Then
        self.assertIn("shared by multiple SKUs", str(raised.exception))

    # Тест-кейс: отмена без подтверждённых выкупов.
    # allureid: 094eb0e7-2385-4763-b32f-5577937a0b92
    def test_only_cancelled_units_have_no_unit_cost(self):
        """Тест-кейс: по одной отмене начислена упаковка на 15 ₽.
        Ожидается сохранённый расход без рассчитанной цены на выкуп.
        """
        # Given
        source = evidence(shipment("cancel", "cancelled", 1, charge(38, -5), charge(39, -10)))
        # When
        (item,) = normalize("shop", source, ("A",), NOW, lambda _: 90).products
        # Then
        self.assertEqual(item.cohorts.completed_expenses, 15)
        self.assertEqual(item.cohorts.retained_units, 0)
        self.assertEqual(item.state, OzonLogisticsState.INSUFFICIENT)
        self.assertIsNone(item.actual_per_unit)

    # Тест-кейс: ручной ноль имеет приоритет над группами расходов.
    # allureid: b351d995-71dc-473e-9b52-83dc7f60cb1c
    def test_manual_zero_can_be_cleared(self):
        """Тест-кейс: задать и убрать ручную нулевую логистику.
        Ожидается сначала ноль, затем 133 ₽ по начислениям.
        """
        # Given
        (item,) = normalize("shop", mixed_evidence(), ("A",), NOW, lambda _: 50).products
        scenario = LogisticsScenario(cohorts=item.cohorts, buyout_percent=Decimal(50), total=Decimal(0))
        # When
        manual = calculate(scenario, None, PERIOD.day)
        restored = calculate(scenario.model_copy(update={"total": None}), None, PERIOD.day)
        # Then
        self.assertTrue(manual.manual)
        self.assertEqual(manual.total, 0)
        self.assertFalse(restored.manual)
        self.assertEqual(restored.total, Decimal("133.00"))
