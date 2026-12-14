import unittest
from datetime import UTC, date, datetime
from decimal import Decimal

from app.core.constants import OZON_LOGISTICS
from app.dto.ozon_logistics import (
    AccrualType,
    LogisticsAccrual,
    LogisticsAccrued,
    LogisticsCohorts,
    LogisticsEvidence,
    LogisticsPeriod,
    LogisticsScenario,
    PostingAccruals,
)
from app.dto.ozon_orders import OzonPosting
from app.ozon.logistics_normalizer import calculate, normalize


class LogisticsCohortTests(unittest.TestCase):
    # Тест-кейс: вся упаковка относится к завершённым отменам артикула.
    # allureid: b26cc59f-8678-448b-af45-4da066eb73ae
    def test_confirmed_cancelled_early_fees(self) -> None:
        """Тест-кейс: ранние услуги начислены только по отменённым единицам.

        Ожидается 66,06 рубля за штуку по фактическим выкупам в снимке и калькуляторе.
        """
        # Given
        period = LogisticsPeriod.for_day(date(2026, 12, 11))
        types = tuple(
            AccrualType(id=i, name=name) for i, (name, _) in enumerate(OZON_LOGISTICS.accrual_parts)
        )
        type_ids = {item.name: item.id for item in types}

        def posting(number: str, status: str, units: int) -> OzonPosting:
            return OzonPosting.model_validate(
                {
                    "posting_number": number,
                    "status": status,
                    "products": [{"offer_id": "article", "sku": "1", "quantity": units}],
                }
            )

        def charge(name: str, units: int, amount: str) -> LogisticsAccrual:
            return LogisticsAccrual(
                type_id=type_ids[name],
                sku="1",
                quantity=units,
                accrued=LogisticsAccrued(amount=Decimal(amount), currency="RUB"),
                accrual_date=period.end,
            )

        evidence = LogisticsEvidence(
            period=period,
            postings=(
                posting("a", "delivered", 62),
                posting("b", "cancelled", 6),
                posting("c", "cancelled", 2),
            ),
            accruals=(
                PostingAccruals(posting_number="a", accruals=(charge("Logistic", 62, "-3605.64"),)),
                PostingAccruals(
                    posting_number="b",
                    accruals=(charge("ReturnFlowLogistic", 6, "-300"), charge("ItemPacking", 6, "-90")),
                ),
                PostingAccruals(posting_number="c", accruals=(charge("ReturnFlowLogistic", 2, "-100"),)),
            ),
            returns=(),
            types=types,
        )
        # When
        now = datetime(2026, 12, 11, 12, tzinfo=UTC)
        (snapshot,) = normalize("store", evidence, ("article",), now, lambda _: None).products
        calculator = calculate(LogisticsScenario(cohorts=snapshot.cohorts))
        # Then
        self.assertEqual(snapshot.cohorts.early_expenses, Decimal("90"))
        self.assertEqual(snapshot.cohorts.early_units, 6)
        self.assertEqual(snapshot.cohorts.early_cancelled_units, 6)
        self.assertEqual(snapshot.actual_per_unit, Decimal("66.06"))
        self.assertEqual(calculator.total, snapshot.actual_per_unit)

    # Тест-кейс: ранние расходы распределяются на ожидаемые выкупы при частичной отмене.
    # allureid: 32dddfa7-36c1-40b0-b32f-d73b8d8465c4
    def test_mixed_early_cohort(self) -> None:
        """Тест-кейс: из шести ранних единиц отменена одна.

        Ожидается 120 рублей на штуку с учётом прогноза выкупа 90%.
        """
        # Given
        cohorts = LogisticsCohorts(
            completed_expenses=Decimal("1000"),
            completed_units=11,
            retained_units=10,
            early_expenses=Decimal("90"),
            early_units=6,
            early_cancelled_units=1,
            pending_delivery_expenses=Decimal("40"),
            quantities_known=True,
        )
        # When
        result = calculate(LogisticsScenario(cohorts=cohorts, buyout_percent=Decimal("90")))
        # Then
        self.assertEqual(result.total, Decimal("120.00"))
