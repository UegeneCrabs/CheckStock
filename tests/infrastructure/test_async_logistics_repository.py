import tempfile
import unittest
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock

from app.application.ozon_logistics import OzonLogisticsService
from app.dto.ozon_cabinet import OzonCabinetValues
from app.dto.ozon_logistics import LogisticsPeriod
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.async_logistics_repository import AsyncLogisticsRepository
from app.infrastructure.orm import OrmBase
from app.ozon.cabinet_normalizer import OzonCabinetParameters
from app.ozon.logistics_normalizer import normalize
from tests.ozon.logistics_fixture import NOW, PERIOD, charge, evidence, shipment


class LogisticsRefreshTests(unittest.IsolatedAsyncioTestCase):
    database_url = ""

    async def asyncSetUp(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "logistics.sqlite"
        db = AsyncDatabase(url=self.database_url, path=path)
        self.addAsyncCleanup(db.close)
        async with db.transaction(write=True) as connection:
            await connection.run_sync(OrmBase.metadata.create_all)
        self.repository = AsyncLogisticsRepository(db)
        self.store = self._testMethodName

    async def seed_old_version(self, observed):
        period = LogisticsPeriod.for_day(observed.date())
        source = evidence(shipment("old", "delivered", 1, charge(1, -90))).model_copy(
            update={"period": period}
        )
        old = normalize(self.store, source, ("A",), observed, lambda _: None)
        (item,) = old.products
        saved = item.model_copy(update={"version": 3})
        await self.repository.commit(old.model_copy(update={"products": (saved,)}))
        return saved

    def service(self, units=1):
        source = evidence(shipment("sale", "delivered", 2, charge(1, -200, 2), charge(38, -5, units)))
        return OzonLogisticsService(
            self.store,
            self.repository,
            AsyncMock(return_value=source),
            lambda: NOW,
            AsyncMock(return_value=OzonCabinetParameters(OzonCabinetValues(), None, NOW)),
        )

    # Тест-кейс: однократная замена старой версии текущего дня.
    # allureid: 2044ea70-babc-4442-a337-c787874f7f92
    async def test_refresh_only_today_once(self):
        """Тест-кейс: два последовательных запуска при сохранённой версии 3.
        Ожидается версия 4 только за сегодня, повтор пропущен, вчерашняя строка прежняя.
        """
        # Given
        yesterday = await self.seed_old_version(NOW - timedelta(days=1))
        await self.seed_old_version(NOW)
        service = self.service()
        # When
        first = await service.sync()
        repeated = await service.sync()
        history = await self.repository.history((self.store,), PERIOD.end, PERIOD.day)
        # Then
        self.assertEqual(first.products, 1)
        self.assertEqual(repeated.skipped, 1)
        previous, today = history
        self.assertEqual(previous, yesterday)
        self.assertEqual(today.version, 4)
        self.assertEqual(today.actual_per_unit, Decimal("102.50"))

    # Тест-кейс: сбой обновления и повторная загрузка после исправления количества.
    # allureid: e6d28ec8-c03e-4f75-a05c-bfa053cee034
    async def test_failed_refresh_keeps_previous_until_retry(self):
        """Тест-кейс: начисление по трём штукам при двух в отправлении.
        Ожидается отказ без потери данных, затем успешный повтор с версией 4.
        """
        # Given
        previous = await self.seed_old_version(NOW)
        # When
        with self.assertRaisesRegex(ValueError, "quantity exceeds"):
            await self.service(units=3).sync()
        failed_history = await self.repository.history((self.store,), PERIOD.day, PERIOD.day)
        completed = await self.repository.completed(self.store, PERIOD.day)
        retry = await self.service().sync()
        (today,) = await self.repository.history((self.store,), PERIOD.day, PERIOD.day)
        # Then
        self.assertEqual(failed_history, (previous,))
        self.assertFalse(completed)
        self.assertEqual(retry.products, 1)
        self.assertEqual(today.version, 4)
        self.assertEqual(today.actual_per_unit, Decimal("102.50"))
