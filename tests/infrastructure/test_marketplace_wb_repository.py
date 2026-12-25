import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import insert

from app.core.constants import Marketplace
from app.core.stores import StoreSlug
from app.economics.period import EconomicsPeriod
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.economics_coverage_orm import economics_source_days
from app.infrastructure.marketplace_wb_repository import MarketplaceWbRepository
from app.infrastructure.orm import (
    StockItemRecord,
    WbFunnelDailyOrderRecord,
    WbFunnelProductMetricRecord,
)

ALPHA = StoreSlug("rimili")
BETA = StoreSlug("trusthome")
NM_ID = "12345678"
TODAY = date(2026, 10, 4)
OCTOBER_1 = date(2026, 10, 1)
OCTOBER_2 = date(2026, 10, 2)
OCTOBER_3 = date(2026, 10, 3)
SEPTEMBER_30 = date(2026, 9, 30)
PERIOD = EconomicsPeriod(3, OCTOBER_1, OCTOBER_3, "custom")
ONE_DAY = EconomicsPeriod(1, OCTOBER_3, OCTOBER_3, "custom")


class MarketplaceWbRepositoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        path = Path(self.enterContext(TemporaryDirectory())) / "wb-marketplace.sqlite3"
        self.database = AsyncDatabase(url="", path=path)
        self.repository = MarketplaceWbRepository(self.database)
        self.addAsyncCleanup(self.database.close)
        async with self.database.transaction(write=True) as connection:
            for table in (
                StockItemRecord.__table__,
                WbFunnelDailyOrderRecord.__table__,
                WbFunnelProductMetricRecord.__table__,
                economics_source_days,
            ):
                await connection.run_sync(table.create)

    async def product(
        self,
        store: StoreSlug,
        article: str = f"{NM_ID} / S",
        barcode: str = "4600000000001",
        *,
        service: bool = False,
    ) -> None:
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                insert(StockItemRecord).values(
                    store_slug=store,
                    marketplace=Marketplace.WB,
                    article=article,
                    barcode=barcode,
                    name="Товар",
                    is_service=int(service),
                )
            )

    async def day(
        self,
        store: StoreSlug,
        day: date,
        orders: float,
        cancelled: float = 0,
        *,
        article: str = NM_ID,
        orders_count: int = 1,
        version: int = 4,
    ) -> None:
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                insert(WbFunnelDailyOrderRecord).values(
                    store_slug=store,
                    article=article,
                    day=day.isoformat(),
                    orders_count=orders_count,
                    orders_amount=orders,
                    cancel_amount=cancelled,
                    source_version=version,
                    updated_at=TODAY.isoformat(),
                )
            )

    async def confirmed(self, store: StoreSlug, day: date) -> None:
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                insert(economics_source_days).values(
                    marketplace=Marketplace.WB,
                    store_slug=store,
                    source="orders",
                    day=day.isoformat(),
                    updated_at=TODAY.isoformat(),
                )
            )

    async def aggregate(self, start: date, orders: float, cancelled: float) -> None:
        values = {"period_from": start.isoformat(), "orders_amount": orders, "cancel_amount": cancelled}
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                insert(WbFunnelProductMetricRecord).values(
                    **values,
                    period_to=OCTOBER_3.isoformat(),
                    store_slug=ALPHA,
                    article=NM_ID,
                    updated_at=TODAY.isoformat(),
                )
            )

    # Тест-кейс: Размеры имеют отдельные карточки с одним ключом ТО WB.
    # allureid: 079d4199-a420-4ae6-bb58-6abe513cd1c6
    async def test_sizes_share_one_turnover_per_store(self) -> None:
        """Тест-кейс: Два размера WB и одинаковый nmID в другом кабинете.
        Ожидается три каталожные строки и две независимые суммы ТО.
        """
        # Given: два размера в одном кабинете, один в другом и служебная карточка.
        await self.product(ALPHA)
        await self.product(ALPHA, f"{NM_ID} / M", "4600000000002")
        await self.product(BETA)
        await self.product(ALPHA, "87654321 / S", service=True)
        await self.day(ALPHA, OCTOBER_3, 2000, 200)
        await self.day(BETA, OCTOBER_3, 700)
        await self.day(ALPHA, OCTOBER_3, 900, article="87654321")

        # When: читаем каталог и ТО за день в обоих кабинетах.
        products = await self.repository.products((ALPHA, BETA))
        turnovers = await self.repository.turnovers((ALPHA, BETA), ONE_DAY, TODAY)

        # Then: товары различаются по размеру, обороты уникальны по кабинету и nmID.
        self.assertCountEqual(
            [(item.store_slug, item.article, item.product_key, item.barcode) for item in products],
            [
                (ALPHA, f"{NM_ID} / S", NM_ID, "4600000000001"),
                (ALPHA, f"{NM_ID} / M", NM_ID, "4600000000002"),
                (BETA, f"{NM_ID} / S", NM_ID, "4600000000001"),
            ],
        )
        self.assertCountEqual(
            [(item.store_slug, item.product_key, item.turnover) for item in turnovers],
            [(ALPHA, NM_ID, 1800), (BETA, NM_ID, 700)],
        )
        for item in turnovers:
            self.assertTrue(item.turnover_coverage.complete)
            self.assertEqual(item.turnover_coverage.days, 1)

    # Тест-кейс: При полном покрытии применяется только точный агрегат.
    # allureid: 411469b8-e60e-438f-be98-1f604a2fdf0a
    async def test_exact_aggregate_requires_matching_dates(self) -> None:
        """Тест-кейс: Точный и более длинный сохранённые агрегаты WB.
        Ожидается ТО 600 для точного периода и 540 из дневных данных для другого периода.
        """
        # Given: подтверждённые дни воронки, первая продажа до периода и точный агрегат.
        await self.product(ALPHA, f"{NM_ID} / M")
        await self.day(ALPHA, SEPTEMBER_30, 50)
        await self.day(ALPHA, OCTOBER_1, 100, 10)
        await self.day(ALPHA, OCTOBER_2, 200, 20)
        await self.day(ALPHA, OCTOBER_3, 300, 30)
        await self.aggregate(OCTOBER_1, 700, 100)
        # When: читаем ТО до и после замены агрегата более длинным.
        exact = await self.repository.turnovers((ALPHA,), PERIOD, TODAY)
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                WbFunnelProductMetricRecord.__table__.update().values(
                    period_from=SEPTEMBER_30.isoformat(), orders_amount=900
                )
            )
        fallback = await self.repository.turnovers((ALPHA,), PERIOD, TODAY)

        # Then: точный агрегат даёт 600, а более длинный уступает сумме 540 из дневных фактов.
        self.assertEqual([item.turnover for item in exact], [600])
        self.assertEqual([item.turnover for item in fallback], [540])
        for item in (*exact, *fallback):
            self.assertEqual(item.product_key, NM_ID)
            self.assertTrue(item.turnover_coverage.complete)
            self.assertEqual(item.turnover_coverage.days, 3)

    # Тест-кейс: Неполное покрытие требует подтверждённых дневных сумм после первой продажи.
    # allureid: 114d464e-00fb-48cb-8cc5-24af8bafeb4f
    async def test_fallback_skips_days_before_first_sale_and_unconfirmed_days(self) -> None:
        """Тест-кейс: Подтверждён только один день продажи, присутствует точный агрегат.
        Ожидается ТО 150 с покрытием 1 из 3 дней.
        """
        # Given: маркер до первой продажи, совместимая загрузка v4 и старый неподтверждённый факт.
        await self.product(ALPHA)
        await self.confirmed(ALPHA, OCTOBER_1)
        await self.day(ALPHA, OCTOBER_1, 0, 50, orders_count=0, version=3)
        await self.day(ALPHA, OCTOBER_2, 180, 30)
        await self.day(ALPHA, OCTOBER_3, 900, version=3)
        await self.aggregate(OCTOBER_1, 1200, 100)

        # When: читаем ТО за три дня.
        result = await self.repository.turnovers((ALPHA,), PERIOD, TODAY)

        # Then: остаётся дневная сумма в единственную покрытую дату.
        self.assertEqual(len(result), 1)
        item = result[0]
        self.assertEqual(item.turnover, 150)
        coverage = item.turnover_coverage
        self.assertEqual((coverage.days, coverage.expected_days, coverage.complete), (1, 3, False))
        self.assertEqual(coverage.dates, [OCTOBER_2])
        self.assertEqual(coverage.missing_dates, [OCTOBER_1, OCTOBER_3])

    # Тест-кейс: Только подтверждённый день без фактов даёт ноль.
    # allureid: f7456f0c-c1be-4934-83ff-bec9acde8aeb
    async def test_zero_and_unknown_are_distinct(self) -> None:
        """Тест-кейс: Подтверждённый и неподтверждённый пустые дни в двух кабинетах.
        Ожидаются ноль и null с разным покрытием.
        """
        # Given: первая продажа до периода в обоих кабинетах, есть один маркер.
        await self.product(ALPHA)
        await self.product(BETA)
        await self.day(ALPHA, SEPTEMBER_30, 25)
        await self.day(BETA, SEPTEMBER_30, 25)
        await self.confirmed(ALPHA, OCTOBER_3)

        # When: читаем ТО в обоих кабинетах за пустой день.
        result = await self.repository.turnovers((ALPHA, BETA), ONE_DAY, TODAY)

        # Then: успешная пустая загрузка подтверждает ноль только в первом кабинете.
        self.assertCountEqual(
            [
                (item.store_slug, item.product_key, item.turnover, item.turnover_coverage.complete)
                for item in result
            ],
            [(ALPHA, NM_ID, 0, True), (BETA, NM_ID, None, False)],
        )
