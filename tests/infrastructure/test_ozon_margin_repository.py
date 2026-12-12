import json
import tempfile
import unittest
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import insert

from app.dto.ozon_margin import OzonMarginInputs, OzonMarginSnapshot
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.orm import OrmBase, SalesOrderLineRecord
from app.infrastructure.ozon_logistics_orm import OzonLogisticsDailyRecord, OzonLogisticsRunRecord
from app.infrastructure.ozon_margin_repository import OzonMarginRepository


class MarginLogisticsTests(unittest.IsolatedAsyncioTestCase):
    day = date(2026, 12, 11)
    observed = datetime(2026, 12, 11, 12, tzinfo=UTC)

    async def asyncSetUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.db = AsyncDatabase(url="", path=Path(directory) / "margin.db")
        self.addAsyncCleanup(self.db.close)
        async with self.db.transaction(write=True) as conn:
            await conn.run_sync(OrmBase.metadata.create_all)
        self.repository = OzonMarginRepository(self.db)

    def snapshot(self, article="product", store="main", *, price=250, buyout=80, actual=None):
        return OzonMarginSnapshot(
            store_slug=store,
            article=article,
            day=self.day,
            observed_at=self.observed,
            inputs=OzonMarginInputs(seller_price=price, logistics_amount=actual),
            buyout_percent=buyout,
        )

    async def local_route(self):
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                insert(table_for(SalesOrderLineRecord)).values(
                    marketplace="OZON",
                    store_slug="main",
                    scheme="fbo",
                    order_key="order",
                    line_key="line",
                    article="product",
                    ordered_at=(self.day - timedelta(days=1)).isoformat(),
                    synced_at=self.observed.isoformat(),
                    quantity=1,
                    order_amount=250,
                    cancelled_quantity=0,
                    cancelled_amount=0,
                    sold_quantity=1,
                    raw_json=json.dumps({"financial_data": {"cluster_from": "A", "cluster_to": "A"}}),
                )
            )

    async def volumes(self, stamp, products, *, store="main", completed=True):
        day = stamp.date().isoformat()
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                insert(table_for(OzonLogisticsRunRecord)).values(
                    store_slug=store,
                    day=day,
                    attempted_at=stamp.isoformat(),
                    completed_at=stamp.isoformat() if completed else None,
                )
            )
            await conn.execute(
                insert(table_for(OzonLogisticsDailyRecord)),
                [
                    {
                        "store_slug": store,
                        "article": article,
                        "day": day,
                        "period_from": (stamp.date() - timedelta(days=30)).isoformat(),
                        "period_to": (stamp.date() - timedelta(days=1)).isoformat(),
                        "observed_at": stamp.isoformat(),
                        "payload": json.dumps({"volume_l": volume}),
                    }
                    for article, volume in products.items()
                ],
            )

    # Тест-кейс: при неизвестной фактической логистике применяется тариф калькулятора.
    # allureid: 05b83fd2-55c1-4ca4-bd16-a948eb0c4707
    async def test_margin_uses_calculator_estimate(self):
        """Тест-кейс: тарифная логистика рассчитана по дневным входам.
        Ожидается сумма 54,37 рубля с признаком оценки и сохранение фактического нуля.
        """
        # Given
        await self.volumes(self.observed, {"product": "0.2", "free": "0.2"})
        await self.local_route()
        missing, known = self.snapshot(), self.snapshot("free", actual=0)
        # When
        calculated = await self.repository.with_logistics_estimates((missing, known), self.day)
        # Then
        self.assertEqual(calculated[0].inputs.logistics_amount, Decimal("54.37"))
        self.assertIn("logistics_estimated", calculated[0].issues)
        self.assertIsNone(missing.inputs.logistics_amount)
        self.assertEqual(calculated[1], known)
        self.assertEqual(await self.repository.with_logistics_estimates(calculated, self.day), calculated)

    # Тест-кейс: объём берётся из последнего успешного измерения товара на момент снимка.
    # allureid: d43686f6-9997-43fd-9ef5-0a5ff277dde0
    async def test_margin_volume_scope_and_time(self):
        """Тест-кейс: проверка магазина, давности и времени получения измерения.
        Ожидается последнее доступное измерение за 30 дней того же товара и кабинета.
        """
        # Given
        await self.local_route()
        await self.volumes(self.observed - timedelta(days=31), {"gap": "0.2"})
        await self.volumes(self.observed - timedelta(days=30), {"product": "0.8", "boundary": "0.2"})
        await self.volumes(self.observed - timedelta(days=2), {"product": "0.2"})
        await self.volumes(self.observed - timedelta(days=1), {"gap": "0.2"}, completed=False)
        await self.volumes(self.observed, {"gap": "0.2"}, store="other")
        await self.volumes(self.observed + timedelta(hours=1), {"product": "2", "gap": "0.2"})
        rows = (self.snapshot(), self.snapshot("boundary"), self.snapshot("gap"))
        # When
        calculated = await self.repository.with_logistics_estimates(rows, self.day)
        # Then
        self.assertEqual([x.inputs.logistics_amount for x in calculated], [Decimal("54.37")] * 2 + [None])
        self.assertNotIn("logistics_estimated", calculated[-1].issues)

    # Тест-кейс: неизвестные обязательные параметры тарифа оставляют пропуск.
    # allureid: 2c247035-ee4d-4e19-a5e4-62af230eb606
    async def test_incomplete_estimate_preserves_gap(self):
        """Тест-кейс: без маршрутов, цены или выкупа сумма неизвестна.
        Ожидается сохранение пропуска без признака применённой оценки.
        """
        # Given
        await self.local_route()
        await self.volumes(self.observed, {"price": "0.2", "buyout": "0.2"})
        await self.volumes(self.observed, {"product": "0.2"}, store="no-routes")
        rows = (
            self.snapshot("price", price=None),
            self.snapshot("buyout", buyout=None),
            self.snapshot(store="no-routes"),
        )
        # When
        calculated = await self.repository.with_logistics_estimates(rows, self.day)
        # Then
        self.assertEqual(calculated, rows)
