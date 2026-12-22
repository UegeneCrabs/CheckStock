from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch

from sqlalchemy import select

from app.dto.identity import User
from app.dto.ozon_storage import StoragePeriod
from app.infrastructure.async_database import table_for
from app.infrastructure.ozon_calendar_repository import records_table
from app.infrastructure.ozon_margin_orm import OzonMarginDailyRecord
from app.infrastructure.ozon_price_changes_orm import OzonPriceChangeRecord
from app.infrastructure.ozon_prices_orm import OzonPriceCurrentRecord
from app.infrastructure.ozon_storage_orm import OzonStorageDailyRecord
from app.web.json_gzip import OZON_API
from tests.infrastructure.ozon_storage_fixture import StorageFixture
from tests.web.ozon_stock_fixture import StockTableCase

A, B = "trusthome", "tris"
DAY = date(2026, 12, 20)
REPORT = date(2026, 12, 14)
CALCULATOR = OZON_API + "/calculator/calculate"
HISTORY = OZON_API + "/history"


def values(**changes):
    return (
        dict(
            seller_price=1000,
            buyer_price=1000,
            wallet_price=1000,
            commission_amount=100,
            purchase=400,
            fulfillment=50,
            logistics_amount=100,
            acquiring_percent=0,
            team_percent=0,
            vat_percent=0,
            usn_percent=0,
            advertising_amount=20,
            advertising_manual=True,
            buyout_percent=50,
            storage_amount=None,
            storage_manual=False,
            new_product_costs=None,
        )
        | changes
    )


def number(value):
    return Decimal(str(value)) if value is not None else None


class StorageApiCase(StockTableCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.stores = (A, B)
        self.day = DAY + timedelta(days=1)
        self.enterContext(patch("app.container.settings", self.config))
        self.enterContext(patch("app.ozon.tokens.has_performance_credentials", return_value=True))
        logistics = self.enterContext(patch("app.web.routers.ozon_economics.ozon_logistics_client"))
        logistics.return_value.dimensions = AsyncMock(return_value=())
        sessions = {
            key: User(id=index, login=key, full_name=key, created_at=self.now)
            for index, key in enumerate(("fixture", "limited"), 1)
        }
        self.app.state.container.identity.user_for_token = lambda token: sessions.get(token.value)

        def access(user, market):
            return self.stores if user.id == 1 else (A,)

        self.enterContext(patch("app.web.routers.ozon_economics.accessible_stores", access))
        self.enterContext(patch("app.web.ozon_product_access.accessible_stores", access))
        self.source = StorageFixture(self.db)

    async def configure(self):
        await super().configure(ozon_detail_cache_seconds=300, ozon_history_cache_seconds=300)

    async def original_data(self, *, include_storage=True):
        tables = (
            records_table(),
            table_for(OzonMarginDailyRecord),
            *((table_for(OzonStorageDailyRecord),) if include_storage else ()),
            table_for(OzonPriceCurrentRecord),
            table_for(OzonPriceChangeRecord),
        )
        async with self.db.transaction() as conn:
            return [
                (await conn.execute(select(table).order_by(*table.primary_key))).all() for table in tables
            ]

    async def sample(self, store=A, article="X", *, snapshot=True, missing=None, charges=()):
        source = StorageFixture(self.db, store, article)
        await source.product()
        await source.stock(DAY - timedelta(days=40))
        await source.coverage(DAY - timedelta(days=30), self.day, today=self.day)
        await source.report(
            REPORT, charges=(10,) if store == B else charges, own_orders=4 if store == B else 0
        )
        await source.order(DAY)
        await source.advertising(DAY, missing=missing)
        if snapshot:
            await source.snapshot(DAY, storage=5 if store == B else None)
        return source

    def success(self, response):
        self.assertEqual(response.status_code, 200, response.text[:400])
        return response.json()


class StorageAccessTests(StorageApiCase):
    async def restricted_access(self, path):
        await self.sample()
        await self.sample(B)
        original = await self.original_data()

        async def request(store):
            params = {"store": store, "article": "X"}
            if path == CALCULATOR:
                return await self.client.post(
                    path,
                    params=params,
                    json={"values": values(storage_amount=5 if store == B else 0), "edits": []},
                )
            if path == HISTORY:
                params["days"] = 14
            return await self.client.get(path, params=params)

        public = self.success(await request(B))
        self.client.cookies.set("paketa_session", "limited")
        denied = await request(B)
        private = self.success(await request(A))
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(denied.json(), {"detail": "forbidden"})
        self.assertEqual(await self.original_data(), original)
        return public, private

    # Тест-кейс: история чужого магазина после прогрева кэша.
    # allureid: 06cb4937-d89e-4cca-82e6-2cc49ce79637
    async def test_history_access(self):
        """Тест-кейс: два пользователя запрашивают историю одинакового артикула.
        Ожидается отказ для чужого кабинета и независимая прибыль за день в своём.
        """
        # Given
        self.assertTrue(self.cache.history_enabled)
        # When
        other, own = await self.restricted_access(HISTORY)
        # Then
        self.assertEqual(number(other["days"][-2]["margin_rub"]), 650)
        self.assertEqual(number(own["days"][-2]["margin_rub"]), 660)

    # Тест-кейс: карточка чужого магазина после прогрева кэша.
    # allureid: 148f33f6-6fc4-48f6-968b-b6968a52e290
    async def test_detail_access(self):
        """Тест-кейс: доступ к карточке одинакового артикула в двух кабинетах.
        Ожидается HTTP 403 в чужом кабинете и собственные данные хранения в доступном.
        """
        # Given
        self.assertTrue(self.cache.full_enabled)
        # When
        other, own = await self.restricted_access(OZON_API)
        # Then
        self.assertEqual(other["product"]["store_slug"], B)
        self.assertEqual(own["product"]["store_slug"], A)
        self.assertEqual(number(other["product"]["storage"]["snapshot"]["per_unit"]), 5)
        self.assertIs(own["product"]["storage"].get("fbs_only_zero"), True)

    # Тест-кейс: калькулятор чужого магазина.
    # allureid: d6ed981d-caa5-4082-a76b-fde26658a9d2
    async def test_calculator_access(self):
        """Тест-кейс: расчёт доступного и чужого товара после успешного запроса.
        Ожидается HTTP 403 для второго кабинета, свой сценарий рассчитывается независимо.
        """
        # Given
        path = CALCULATOR
        # When
        other, own = await self.restricted_access(path)
        # Then
        self.assertEqual(number(other["result"]["margin"]), 325)
        self.assertEqual(number(own["result"]["margin"]), 330)

    # Тест-кейс: артикул есть только в соседнем магазине.
    # allureid: b2f1a310-a28f-4128-abd3-db46a3152cd2
    async def test_article_not_found_in_store(self):
        """Тест-кейс: запрос истории в кабинете без указанного артикула.
        Ожидается HTTP 404 без данных соседнего магазина и изменений снимков.
        """
        # Given
        await self.sample()
        await self.sample(B, "Y")
        params = {"article": "X", "days": 7}
        original = await self.original_data()
        self.success(await self.client.get(HISTORY, params=params | {"store": A}))
        # When
        response = await self.client.get(HISTORY, params=params | {"store": B})
        # Then
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "not_found"})
        self.assertEqual(await self.original_data(), original)

    # Тест-кейс: недопустимый период истории.
    # allureid: 1fbc2056-475b-430a-ab67-fa18bd82e921
    async def test_history_invalid_period(self):
        """Тест-кейс: период в восемь дней и повтор без периода.
        Ожидается HTTP 422 и неизменная история за две недели с неделей сравнения.
        """
        # Given
        await self.sample()
        params = {"store": A, "article": "X"}
        baseline = self.success(await self.client.get(HISTORY, params=params | {"days": 14}))
        # When
        response = await self.client.get(HISTORY, params=params | {"days": 8})
        default = self.success(await self.client.get(HISTORY, params=params))
        # Then
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"][0]["loc"], ["query", "days"])
        self.assertEqual(default, baseline)
        self.assertEqual(len(default["days"]), 21)
        self.assertEqual(default["period_from"], (self.day - timedelta(days=13)).isoformat())


class StorageCalculatorTests(StorageApiCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.source.product()
        self.params = {"store": A, "article": "X"}

    async def calculate(self, data, **changes):
        edits = [{"field": key, "value": value} for key, value in changes.items()]
        response = await self.client.post(
            CALCULATOR, params=self.params, json={"values": data, "edits": edits}
        )
        return self.success(response)

    # Тест-кейс: цепочка правок товара с нулём FBS.
    # allureid: b7f0e7f2-1b75-4e43-8339-c3a4ea001912
    async def test_fbs_manual_and_clear(self):
        """Тест-кейс: смена цены и закупки, ручное хранение, очистка и повтор.
        Ожидается возврат нуля FBS без потери остальных правок или записи на сервере.
        """
        # Given
        original = await self.original_data()
        initial = values(storage_fbs_only_zero=True)
        # When
        first = await self.calculate(initial)
        updated = await self.calculate(first, seller_price=1100, purchase=410)
        manual = await self.calculate(updated, storage_amount=15.50)
        raised = await self.calculate(manual, seller_price=1150)
        control = await self.calculate(updated, seller_price=1150)
        cleared = await self.calculate(raised, storage_amount=None)
        repeated = await self.calculate(cleared)
        # Then
        self.assertEqual(number(first["storage_amount"]), 0)
        self.assertEqual(number(first["result"]["margin"]), 330)
        self.assertEqual(number(updated["result"]["margin"]), 420)
        self.assertEqual(number(manual["result"]["margin"]), Decimal("404.50"))
        for item in (manual, raised):
            self.assertTrue(item["storage_manual"])
            self.assertEqual(number(item["storage_amount"]), Decimal("15.50"))
        for item in (cleared, repeated):
            self.assertFalse(item["storage_manual"])
            self.assertTrue(item["storage_fbs_only_zero"])
            self.assertEqual(number(item["storage_amount"]), 0)
            self.assertEqual(number(item["seller_price"]), 1150)
            self.assertEqual(number(item["purchase"]), 410)
            self.assertEqual(item["result"], control["result"])
        self.assertEqual(await self.original_data(), original)

    # Тест-кейс: ручной ноль при доступной средней.
    # allureid: 984409bd-ed92-4db7-96a0-6d2a394fcebf
    async def test_manual_zero_over_average(self):
        """Тест-кейс: нулевая поправка новинки и очистка после смены закупки.
        Ожидается выгода 12,35 ₽ при ручном нуле, затем снова средняя и новая закупка.
        """
        # Given
        estimate = {
            "period": StoragePeriod.for_day(REPORT).model_dump(mode="json"),
            "expenses": "30.868",
            "expected_units": "2.5",
        }
        initial = values(storage_fbs_only_zero=False, new_product_costs={"storage": estimate})
        # When
        first = await self.calculate(initial)
        manual = await self.calculate(first, storage_amount=0)
        changed = await self.calculate(manual, purchase=410)
        cleared = await self.calculate(changed, storage_amount=None)
        # Then
        self.assertEqual(number(first["storage_amount"]), Decimal("12.35"))
        self.assertEqual(
            number(manual["result"]["margin"]) - number(first["result"]["margin"]), Decimal("12.35")
        )
        for item in (manual, changed):
            self.assertTrue(item["storage_manual"])
            self.assertEqual(number(item["storage_amount"]), 0)
        self.assertFalse(cleared["storage_manual"])
        self.assertEqual(number(cleared["storage_amount"]), Decimal("12.35"))
        self.assertEqual(number(cleared["purchase"]), 410)
        self.assertEqual(number(cleared["result"]["margin"]), Decimal("307.65"))

    # Тест-кейс: прежний запрос калькулятора.
    # allureid: ab56914b-c27e-45bb-b994-ce7f75b70439
    async def test_legacy_request(self):
        """Тест-кейс: прежние входы с известным хранением без флага FBS.
        Ожидается сохранение собственных 6 ₽ до и после изменения цены.
        """
        # Given
        initial = values(storage_amount=6)
        # When
        first = await self.calculate(initial)
        changed = await self.calculate(initial, seller_price=1100)
        # Then
        for item in (first, changed):
            self.assertEqual(number(item["storage_amount"]), 6)
            self.assertNotIn("storage_amount", item["result"]["missing"])
        self.assertEqual(number(changed["result"]["margin"]), 424)

    # Тест-кейс: некорректная поправка хранения.
    # allureid: 67247547-8d0f-4e68-abba-35ef79552c23
    async def test_invalid_edit(self):
        """Тест-кейс: попытка передать текст вместо числового значения.
        Ожидается HTTP 422 по полю правки, исходный расчёт доступен без изменения данных.
        """
        # Given
        await self.source.snapshot(DAY)
        original = await self.original_data()
        initial = values(storage_fbs_only_zero=True)
        # When
        response = await self.client.post(
            CALCULATOR,
            params=self.params,
            json={"values": initial, "edits": [{"field": "storage_amount", "value": "abc"}]},
        )
        # Then
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("result", response.json())
        self.assertIn(["body", "edits", 0, "value"], [error["loc"] for error in response.json()["detail"]])
        correct = await self.calculate(initial)
        self.assertEqual(number(correct["storage_amount"]), 0)
        self.assertFalse(correct["storage_manual"])
        self.assertEqual(await self.original_data(), original)
