import asyncio
import json
import os
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from sqlalchemy import select, update
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from app.application.loading_cache import BuildCapacity
from app.application.ozon_promotions import OzonPromotionsCache
from app.config import settings
from app.core.constants import OZON_API, OZON_PRICE_CHANGES, OZON_PROMOTIONS, OzonPriceSource
from app.dto.ozon_price_changes import OzonPriceChangeView
from app.dto.ozon_prices import PriceChange, PriceObservation, PriceValue, PriceValues
from app.infrastructure.async_commissions_repository import AsyncCommissionsRepository
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_prices_repository import AsyncPricesRepository
from app.infrastructure.ozon_commissions_orm import (
    OzonFboCommissionCurrentRecord,
    OzonFboCommissionDailyRecord,
)
from app.infrastructure.ozon_prices_orm import OzonPriceCurrentRecord, OzonPriceDailyRecord
from app.infrastructure.ozon_procurement_prices import PRICES
from app.jobs import ozon_price_recovery
from tests.application.ozon_price_scenario import ARTICLE, JOURNAL, STORE, PriceScenario, T

POSTGRES_URL = os.environ.get("CHECKSTOCK_TEST_OZON_PRICE_POSTGRES_URL")
DAILY = table_for(OzonPriceDailyRecord)
IMPORT = OZON_PRICE_CHANGES.update_path
ACTIONS = OZON_PROMOTIONS.actions_path


class DirectScenario(PriceScenario):
    def configure_promotions(self):
        self.resources.ozon_promotions_cache = OzonPromotionsCache(BuildCapacity(1, 1))

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.http.sleep = AsyncMock()
        self.product = 701
        self.identity = dict(id=701, offer_id=ARTICLE, is_archived=False, is_autoarchived=False)
        self.amounts["old_price"] = "1600"
        self.actions = [dict(id=31, title="Акция")]
        self.promotion_status = 200
        self.timeout = False
        self.reads = []
        self.resources.prices = AsyncPricesRepository(self.db)
        self.resources.commissions = AsyncCommissionsRepository(self.db)
        async with self.db.transaction(write=True) as conn:
            for table in (
                DAILY,
                table_for(OzonPriceCurrentRecord),
                PRICES,
                table_for(OzonFboCommissionCurrentRecord),
                table_for(OzonFboCommissionDailyRecord),
            ):
                await conn.run_sync(table.create)

    @property
    def promotion_calls(self):
        return [path for path in self.calls if "/actions" in path]

    async def seller(self, request):
        path = request.url.path
        self.calls.append(path)
        if path == OZON_API.product_info_path:
            return httpx.Response(200, json={"items": [self.identity]})
        if path == OzonPriceSource.SELLER:
            if self.on_read:
                await self.on_read()
            self.reads.append((len(self.imports), Decimal(self.amounts["min_price"])))
            return httpx.Response(
                200,
                json={
                    "items": [
                        dict(
                            product_id=self.product,
                            offer_id=ARTICLE,
                            price=self.amounts,
                            commissions={"sales_percent_fbo": 17},
                        )
                    ]
                },
            )
        if path == ACTIONS:
            if self.timeout:
                await asyncio.Event().wait()
            return httpx.Response(self.promotion_status, json={"result": self.actions})
        if path == OZON_PROMOTIONS.products_path:
            products = [] if self.incomplete else [dict(id=701, is_quarantined=self.quarantine)]
            return httpx.Response(200, json=dict(products=products, total=1))
        self.assertEqual(path, IMPORT)
        self.imports.append(json.loads(request.content))
        (item,) = self.imports[-1]["prices"]
        if self.replies:
            raise httpx.ReadTimeout("lost")
        errors = [dict(code="denied", message="Изменение запрещено")] if self.quarantine else []
        if not errors:
            self.amounts.update(
                item, marketing_seller_price="987" if Decimal(item["price"]) == 1100 else "900"
            )
        row = dict(product_id=701, offer_id=ARTICLE, updated=not errors, errors=errors)
        return httpx.Response(200, json={"result": [row]})

    async def prepare(self, **changes):
        response = await self.plan_post(**changes)
        self.assertEqual(response.status_code, 200)
        return OzonPriceChangeView.model_validate(response.json())

    async def journal(self):
        response = await self.history()
        self.assertEqual(response.status_code, 200)
        (item,) = response.json()["items"]
        return OzonPriceChangeView.model_validate(item)

    async def confirm(self, op):
        result = await self.post(op)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["state"], "checking")
        await asyncio.gather(*self.spawned)
        return await self.journal()

    def assert_imports(self, *expected):
        self.assertEqual(
            self.imports,
            [
                {
                    "prices": [
                        dict(
                            product_id=701,
                            price=str(price),
                            min_price=str(minimum),
                            old_price="1600",
                            currency_code="RUB",
                        )
                    ]
                }
                for price, minimum in expected
            ],
        )

    def slow_promotions(self):
        self.timeout = True
        self.enterContext(
            patch(
                "app.application.ozon_promotions.settings",
                settings.model_copy(update={"ozon_promotions_timeout_seconds": 0.1}),
            )
        )

    async def seed_prices(self, when):
        changes = []
        for field, amount in (
            ("base_price", 1000),
            ("seller_price", 900),
            ("black_price", 810),
            ("green_price", 729),
        ):
            source = (
                dict(source=OzonPriceSource.PRODUCTS, scheme="fbo", action_ids=(31,))
                if amount in (810, 729)
                else dict(source=OzonPriceSource.SELLER)
            )
            value = PriceValue(
                amount=amount,
                currency="RUB",
                state="available",
                received_at=when,
                attempted_at=when,
                **source,
            )
            changes.append(PriceChange(field=field, value=value))
        await self.resources.prices.save(
            STORE, (PriceObservation(product_id=701, offer_id=ARTICLE, changes=changes),)
        )
        return (await self.resources.prices.load((STORE,)))[0].prices

    async def blocked(self, issue, **changes):
        op = await self.prepare(**changes)
        self.assertEqual((op.state, op.issue), ("blocked", issue))
        self.assertEqual(op, await self.journal())
        self.assertEqual(op.target_field, changes.get("target_field", "base_price"))
        self.assertEqual(op.target_price, Decimal(changes.get("target_price", "1100")))
        self.assertIsNone(op.sent_at)
        self.assertFalse(self.imports or await self.owners())
        if op.target_field == "base_price" and not changes.get("minimum_only"):
            self.assertFalse(self.promotion_calls)
        else:
            self.assertIn(ACTIONS, self.calls)
            self.assertFalse(op.plan and op.plan.promotions_skipped)
        return op

    async def daily(self, database):
        async with database.transaction() as conn:
            return (await conn.execute(select(DAILY).order_by(DAILY.c.day))).all()

    async def initial_prices(self):
        self.now = T + timedelta(hours=7)
        await self.seed_prices(self.now - timedelta(days=1))
        self.initial = await self.seed_prices(self.now)
        await self.resources.prices.close_days(STORE, self.now)
        self.closed, self.today = await self.daily(self.db)
        self.assertIsNotNone(self.closed.closed_at)
        self.now += timedelta(minutes=5)
        self.actions = []

    async def check_saved(self, op, database):
        self.addAsyncCleanup(database.close)
        (prices,) = await AsyncPricesRepository(database).load((STORE,))
        closed, today = await self.daily(database)
        self.assertEqual(self.closed, closed)
        self.assertEqual(today.first_payload, self.today.first_payload)
        self.assertTrue(today.complete)
        self.assertEqual((self.initial.black_price.amount, self.initial.green_price.amount), (810, 729))
        for values in (prices.prices, PriceValues.model_validate_json(today.last_payload)):
            self.assertEqual((values.base_price.amount, values.seller_price.amount), (1100, 987))
            self.assertEqual(
                (values.black_price, values.green_price), (self.initial.black_price, self.initial.green_price)
            )
        commissions = AsyncCommissionsRepository(database)
        (current,) = await commissions.load((STORE,))
        (daily,) = await commissions.load_daily((STORE,), self.now.date(), self.now.date())
        self.assertEqual((current.value.percent, daily.first.percent, daily.last.percent), (17, 17, 17))
        self.assertEqual(op.state, "succeeded")
        self.assertTrue(op.plan.promotions_skipped)
        self.assertEqual(op.refreshed.seller_price.amount, 987)
        self.assertIsNone(op.refreshed.black_price.received_at)
        self.assertIsNone(op.refreshed.green_price.received_at)
        self.assert_imports((1100, 500))
        self.assertFalse(self.promotion_calls)


class DirectPrices(DirectScenario):
    # Тест-кейс: D01 · Прямая цена от ввода до журнала.
    # allureid: 78b1d846-cb00-4be8-bf8d-2c69a1f8caab
    async def test_d01_direct(self):
        """Тест-кейс: Прямая цена от ввода до журнала.

        Ожидается один импорт и подтверждение фактической цены без акций.
        """
        # Given
        self.promotion_status = 503
        entered, release = asyncio.Event(), asyncio.Event()

        async def pause():
            if self.imports:
                entered.set()
                await release.wait()

        self.on_read = pause
        # When
        op = await self.prepare()
        self.assertEqual(op.state, "prepared")
        self.assertEqual((op.target_field, op.target_price), ("base_price", 1100))
        self.assertEqual((op.plan.previous_price, op.plan.price, op.plan.impacts), (1000, 1100, ()))
        self.assertTrue(op.plan.promotions_skipped)
        self.assertFalse(self.imports)
        start = await self.post(op)
        try:
            self.assertEqual(start.json()["state"], "checking")
            await asyncio.wait_for(entered.wait(), 5)
            self.assertEqual((await self.journal()).state, "verifying")
        finally:
            release.set()
            await asyncio.gather(*self.spawned)
        result = await self.journal()
        # Then
        self.assertEqual(
            (result.id, result.user_name, result.state, result.plan),
            (op.id, op.user_name, "succeeded", op.plan),
        )
        self.assertEqual(result.plan.prediction.seller_price, 990)
        self.assertEqual(
            (result.refreshed.base_price.amount, result.refreshed.seller_price.amount), (1100, 987)
        )
        self.assertIsNone(result.observed.promotions)
        for action in ("confirm", "check"):
            self.assertEqual(OzonPriceChangeView.model_validate((await self.post(op, action)).json()), result)
        self.assertEqual(
            self.calls,
            [OZON_API.product_info_path, OzonPriceSource.SELLER] * 2 + [IMPORT, OzonPriceSource.SELLER],
        )
        self.assert_imports((1100, 500))
        self.assertFalse(await self.owners())

    # Тест-кейс: D02 · Прямая цена с минимумом.
    # allureid: 339763fc-57d8-42a5-825d-bbc028ef6bc6
    async def test_d02_two_steps(self):
        """Тест-кейс: Прямая цена с минимумом.

        Ожидается сверка минимума до повторного чтения и отправки цены.
        """
        # Given
        self.promotion_status = 503

        async def delayed_minimum():
            if len(self.imports) == 1:
                self.amounts["min_price"] = "500" if len(self.reads) == 2 else "600"

        self.on_read = delayed_minimum
        # When
        op = await self.prepare(new_min_price=600)
        self.assertEqual(op.state, "prepared")
        result = await self.confirm(op)
        stored = await self.repo.get(op.id)
        # Then
        self.assertTrue(op.plan.promotions_skipped)
        self.assertEqual((result.state, result.plan), ("succeeded", op.plan))
        self.assertEqual(self.reads, [(0, 500), (0, 500), (1, 500), (1, 600), (1, 600), (2, 600)])
        self.assert_imports((1000, 600), (1100, 600))
        self.assertTrue(stored.minimum_receipt and stored.receipt)
        self.assertTrue(result.sent_at and result.minimum_verified_at and result.price_sent_at)
        self.assertFalse(self.promotion_calls or await self.owners())

    # Тест-кейс: D03 · Цена с акцией при подтверждении.
    # allureid: a937d308-3835-40a7-9e15-9ae6a512208b
    async def test_d03_seller_timeout(self):
        """Тест-кейс: Цена с акцией при подтверждении.

        Ожидается остановка при таймауте повторной проверки.
        """
        # Given
        op = await self.prepare(target_field="seller_price", target_price=990)
        self.assertEqual((op.plan.price, op.plan.impacts[0].action_id), (1100, 31))
        self.slow_promotions()
        # When
        result = await self.confirm(op)
        await self.post(op)
        # Then
        self.assertEqual(
            (result.state, result.issue, result.target_field), ("changed", "incomplete", "seller_price")
        )
        self.assertFalse(result.plan.promotions_skipped)
        self.assertEqual(self.calls.count(ACTIONS), 2)
        self.assertFalse(self.imports or await self.owners())

    # Тест-кейс: D04 · Сбой получения акций.
    # allureid: 3621bab5-504b-4e34-9281-9fbb4922bce0
    async def test_d04_unavailable(self):
        """Тест-кейс: Сбой получения акций.

        Ожидается блокировка после исчерпания попыток чтения.
        """
        # Given
        self.promotion_status = 503
        # When
        op = await self.blocked("unavailable", target_field="seller_price", target_price=990)
        # Then
        self.assertIsNone(op.plan)
        self.assertEqual(self.calls.count(ACTIONS), settings.ozon_request_attempts)

    # Тест-кейс: D05 · Неполные акции для СПП.
    # allureid: 01a12e9a-a6dd-4fe6-9347-0f27b294f6a6
    async def test_d05_black(self):
        """Тест-кейс: Неполные акции для СПП.

        Ожидается запрет отправки по старым коэффициентам.
        """
        # Given
        before = await self.seed_prices(T)
        self.incomplete = True
        # When
        await self.blocked("incomplete", target_field="black_price", target_price="891")
        # Then
        self.assertIn(OZON_PROMOTIONS.products_path, self.calls)
        self.assertEqual((await self.resources.prices.load((STORE,)))[0].prices, before)

    # Тест-кейс: D06 · Неполные акции для Кошелька.
    # allureid: 9d27fd7f-5bc8-4754-8b86-1cfec3b60d0e
    async def test_d06_green(self):
        """Тест-кейс: Неполные акции для Кошелька.

        Ожидается запрет отправки по старым коэффициентам.
        """
        # Given
        before = await self.seed_prices(T)
        self.incomplete = True
        # When
        await self.blocked("incomplete", target_field="green_price", target_price="801.90")
        # Then
        self.assertIn(OZON_PROMOTIONS.products_path, self.calls)
        self.assertEqual((await self.resources.prices.load((STORE,)))[0].prices, before)

    # Тест-кейс: D07 · Исключение для минимума.
    # allureid: 0255a768-f3d8-4f23-92b9-490d2fe6636f
    async def test_d07_minimum_only(self):
        """Тест-кейс: Исключение для минимума.

        Ожидается проверка акций с сохранением копеек.
        """
        # Given
        self.amounts["price"] = "1000.27"
        self.slow_promotions()
        # When
        op = await self.blocked("incomplete", target_price="1000.27", minimum_only=True, new_min_price=600)
        # Then
        self.assertEqual(op.plan.price, Decimal("1000.27"))
        self.assertEqual(self.amounts["min_price"], "500")

    # Тест-кейс: D08 · Пропуск ограничений, видимых только в акции.
    # allureid: b68e7b8f-d35f-4766-8f09-2d6c7265aa6c
    async def test_d08_denied(self):
        """Тест-кейс: Пропуск ограничений, видимых только в акции.

        Ожидается отказ с причиной из квитанции без повторного импорта.
        """
        # Given
        self.quarantine = True
        self.actions[0]["freeze_date"] = T.isoformat()
        # When
        op = await self.prepare()
        result = await self.confirm(op)
        await self.post(op)
        # Then
        self.assertEqual((result.state, result.issue), ("rejected", "rejected"))
        self.assertTrue(result.sent_at and result.plan.promotions_skipped)
        self.assertEqual((result.errors[0].code, result.errors[0].message), ("denied", "Изменение запрещено"))
        self.assertEqual(self.amounts["price"], "1000")
        self.assert_imports((1100, 500))
        self.assertFalse(self.promotion_calls or await self.owners())

    # Тест-кейс: D11 · Ручная проверка прямой цены.
    # allureid: 9d387c1d-2950-47c5-9926-134ab6d60b42
    async def test_d11_manual(self):
        """Тест-кейс: Ручная проверка прямой цены.

        Ожидается одна отправка и восстановление по свежим данным продавца.
        """
        # Given
        before = await self.seed_prices(T)
        self.replies = ["timeout"]
        op = await self.confirm(await self.prepare())
        self.assertEqual(op.state, "uncertain")
        self.assertEqual(await self.owners(), {str(op.id)})
        self.at(120)
        self.amounts["price"] = "1100"
        # When
        for action in ("check", "check", "confirm"):
            response = await self.post(op, action)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["state"], "succeeded")
        # Then
        result = await self.journal()
        self.assertEqual((result.id, result.sent_at, result.target_field), (op.id, T, "base_price"))
        self.assertTrue(result.plan.promotions_skipped)
        self.assertIsNone(result.observed.promotions)
        prices = (await self.resources.prices.load((STORE,)))[0].prices
        self.assertEqual(prices.base_price.amount, 1100)
        self.assertEqual((prices.black_price, prices.green_price), (before.black_price, before.green_price))
        self.assert_imports((1100, 500))
        self.assertFalse(await self.owners() or self.promotion_calls)

    # Тест-кейс: D12 · Фоновое восстановление прямой цены.
    # allureid: e32e8d1c-6bda-4034-b6e3-d31c2dd17c58
    async def test_d12_worker(self):
        """Тест-кейс: Фоновое восстановление прямой цены.

        Ожидается одна отправка и восстановление по свежим данным продавца.
        """
        # Given
        before = await self.seed_prices(T)
        self.replies = ["timeout"]
        op = await self.confirm(await self.prepare())
        self.assertEqual(op.state, "uncertain")
        self.assertEqual(await self.owners(), {str(op.id)})
        self.at(60)
        self.amounts["price"] = "1100"
        # When
        for _ in range(2):
            self.assertIsNone((await ozon_price_recovery.run(self.resources)).error)
            self.assertEqual((await self.journal()).state, "succeeded")
        # Then
        result = await self.journal()
        self.assertEqual((result.id, result.sent_at, result.target_field), (op.id, T, "base_price"))
        self.assertTrue(result.plan.promotions_skipped)
        self.assertIsNone(result.observed.promotions)
        prices = (await self.resources.prices.load((STORE,)))[0].prices
        self.assertEqual(prices.base_price.amount, 1100)
        self.assertEqual((prices.black_price, prices.green_price), (before.black_price, before.green_price))
        self.assert_imports((1100, 500))
        self.assertFalse(await self.owners() or self.promotion_calls)

    # Тест-кейс: D13 · Старый журнал.
    # allureid: 6be168ef-0508-45bb-b1ce-754b94cf1e5a
    async def test_d13_legacy(self):
        """Тест-кейс: Старый журнал.

        Ожидается чтение старого JSON без изменения данных и ложного предупреждения.
        """
        # Given
        op = await self.run_plan(target_field="seller_price", target_price=990)
        self.assertEqual(op.state, "succeeded")
        payload = op.model_dump(mode="json")
        payload["request"].update(target_field="base_price", target_price="1100")
        payload["plan"].pop("previous_prices")
        payload["plan"].pop("promotions_skipped", None)
        raw = json.dumps(payload)
        async with self.db.transaction(write=True) as conn:
            await conn.execute(update(JOURNAL).values(payload=raw))
        self.calls.clear()
        # When
        before = await self.journal()
        response = await self.post(op, "check")
        after = await self.journal()
        # Then
        self.assertEqual(response.status_code, 200)
        self.assertEqual(before, OzonPriceChangeView.model_validate(response.json()))
        self.assertEqual(before, after)
        self.assertEqual(
            (after.id, after.state, after.user_name, after.target_field, after.target_price),
            (op.id, "succeeded", op.user_name, "base_price", 1100),
        )
        self.assertEqual(
            (after.plan.previous_price, after.plan.price, after.plan.impacts[0].action_id), (1000, 1100, 31)
        )
        self.assertIsNone(after.plan.previous_prices)
        self.assertFalse(after.plan.promotions_skipped or self.calls or await self.owners())
        async with self.db.transaction() as conn:
            self.assertEqual((await conn.scalars(select(JOURNAL.c.payload))).all(), [raw])

    # Тест-кейс: D14 · Подмена товара.
    # allureid: 4c1423af-34e4-4aa1-b0a6-ef0bb2a3d4e8
    async def test_d14_wrong_product(self):
        """Тест-кейс: Подмена товара.

        Ожидается блокировка с причиной unavailable до отправки.
        """
        # Given
        self.product = 702
        # When
        op = await self.blocked("unavailable")
        # Then
        self.assertIsNone(op.plan)

    # Тест-кейс: D15 · Неизвестен статус архива.
    # allureid: e96dd8da-4fd7-400c-b667-ae259bc0b593
    async def test_d15_archive(self):
        """Тест-кейс: Неизвестен статус архива.

        Ожидается блокировка с причиной incomplete до отправки.
        """
        # Given
        self.identity.pop("is_autoarchived")
        # When
        op = await self.blocked("incomplete")
        # Then
        self.assertTrue(op.plan.promotions_skipped)

    # Тест-кейс: D16 · Недоступна обязательная цена.
    # allureid: 349045b8-93d6-4133-b70c-31a101d46158
    async def test_d16_unknown_old(self):
        """Тест-кейс: Недоступна обязательная цена.

        Ожидается блокировка с причиной price_unavailable до отправки.
        """
        # Given
        self.amounts.pop("old_price")
        # When
        op = await self.blocked("price_unavailable")
        # Then
        self.assertIsNone(op.plan)

    # Тест-кейс: D17 · Цена ниже минимума.
    # allureid: 00ab8819-6565-4cdc-b2b5-52d192b99a4a
    async def test_d17_below_minimum(self):
        """Тест-кейс: Цена ниже минимума.

        Ожидается блокировка с причиной min_price до отправки.
        """
        # Given
        self.amounts["marketing_seller_price"] = "1000"
        # When
        op = await self.blocked("min_price", target_price="499.49")
        # Then
        self.assertEqual(op.plan.price, 499)

    # Тест-кейс: D18 · Скидка опускает цену ниже минимума.
    # allureid: 62b20e5b-6cdb-4ce7-8f0a-1c7a6288cd4b
    async def test_d18_discount(self):
        """Тест-кейс: Скидка опускает цену ниже минимума.

        Ожидается блокировка с причиной min_price до отправки.
        """
        # Given
        minimum = 995
        # When
        op = await self.blocked("min_price", new_min_price=minimum)
        # Then
        self.assertEqual((op.plan.price, op.plan.prediction.seller_price), (1100, 990))

    # Тест-кейс: D19 · Минимум выше текущей цены.
    # allureid: 8bd94c34-185f-4bef-991d-8660efcc6b84
    async def test_d19_minimum_first(self):
        """Тест-кейс: Минимум выше текущей цены.

        Ожидается блокировка с причиной minimum_first до отправки.
        """
        # Given
        minimum = "1000.01"
        # When
        op = await self.blocked("minimum_first", target_price=1200, new_min_price=minimum)
        # Then
        self.assertEqual(op.plan.prediction.seller_price, 1080)

    # Тест-кейс: D20 · Равенство зачёркнутой цене.
    # allureid: 54feff38-8cec-4219-ba19-c12e0de52e87
    async def test_d20_old_price(self):
        """Тест-кейс: Равенство зачёркнутой цене.

        Ожидается блокировка с причиной old_price до отправки.
        """
        # Given
        target = "1599.50"
        # When
        op = await self.blocked("old_price", target_price=target)
        # Then
        self.assertEqual((op.plan.price, op.plan.old_price), (1600, 1600))

    # Тест-кейс: D21 · Равенство минимуму.
    # allureid: 003dfdb9-5a51-4f51-8e3e-1bbda2032bd8
    async def test_d21_equal_minimum(self):
        """Тест-кейс: Равенство минимуму.

        Ожидается подготовка без отправки до согласия.
        """
        # Given
        self.amounts["old_price"] = "0"
        # When
        op = await self.prepare(new_min_price=990)
        # Then
        self.assertEqual((op.state, op.issue), ("prepared", None))
        self.assertTrue(op.plan.promotions_skipped)
        self.assertEqual(
            (op.plan.price, op.plan.prediction.seller_price, op.plan.min_price, op.plan.old_price),
            (1100, 990, 990, 0),
        )
        self.assertEqual(op, await self.journal())
        self.assertFalse(self.promotion_calls or self.imports or await self.owners())

    # Тест-кейс: D22 · Смена цены между шагами.
    # allureid: 103762ef-7f17-4486-9c24-cf6cf1fff702
    async def test_d22_partial(self):
        """Тест-кейс: Смена цены между шагами.

        Ожидается остановка после подтверждённого минимума.
        """

        # Given
        async def change_price():
            if len(self.reads) == 3:
                self.amounts["price"] = "1001"

        self.on_read = change_price
        # When
        result = await self.confirm(await self.prepare(new_min_price=600))
        # Then
        self.assertEqual((result.state, result.issue), ("partial", "changed"))
        self.assertEqual(
            (result.observed.prices.price.price, result.observed.prices.price.min_price), (1001, 600)
        )
        self.assertIsNotNone(result.minimum_verified_at)
        self.assertIsNone(result.price_sent_at)
        self.assert_imports((1000, 600))
        self.assertFalse(self.promotion_calls or await self.owners())

    # Тест-кейс: D23 · Изменение условий до импорта.
    # allureid: bcea9b9d-4369-4075-9f63-af7866555e82
    async def test_d23_changed(self):
        """Тест-кейс: Изменение условий до импорта.

        Ожидается повторное согласие на изменившиеся условия.
        """
        # Given
        op = await self.prepare()
        self.amounts["min_price"] = "510"
        # When
        result = await self.confirm(op)
        await self.post(op)
        # Then
        self.assertEqual((result.state, result.issue), ("changed", "changed"))
        self.assertEqual((result.plan.min_price, result.observed.prices.price.min_price), (500, 510))
        self.assertFalse(result.sent_at or self.promotion_calls or self.imports or await self.owners())

    # Тест-кейс: D24 · Пустой список проверенных акций.
    # allureid: 755944a6-8348-45a0-8155-6c81203426cf
    async def test_d24_empty(self):
        """Тест-кейс: Пустой список проверенных акций.

        Ожидается повторная полная проверка без предупреждения о пропуске.
        """
        # Given
        self.actions = []
        # When
        op = await self.prepare(target_field="seller_price", target_price=990)
        result = await self.confirm(op)
        # Then
        self.assertEqual((op.plan.price, op.plan.impacts), (1100, ()))
        self.assertFalse(op.plan.promotions_skipped or result.plan.promotions_skipped)
        self.assertEqual(self.calls[: self.calls.index(IMPORT)].count(ACTIONS), 2)
        self.assertEqual(
            (result.target_field, result.target_price, result.state), ("seller_price", 990, "succeeded")
        )
        self.assert_imports((1100, 500))

    # Тест-кейс: D09 · SQLite, сохранность витрины.
    # allureid: 15bbae98-cd62-416d-bea3-fac574c0a867
    async def test_d09_sqlite(self):
        """Тест-кейс: SQLite, сохранность витрины.

        Ожидается обновление цен продавца и комиссии с сохранением витрины.
        """
        # Given
        await self.initial_prices()
        # When
        result = await self.confirm(await self.prepare())
        await self.db.close()
        # Then
        await self.check_saved(result, AsyncDatabase(url="", path=self.db.path))


@skipUnless(POSTGRES_URL, "CHECKSTOCK_TEST_OZON_PRICE_POSTGRES_URL is not configured")
class PostgresPrices(DirectScenario):
    async def database(self):
        target = make_url(POSTGRES_URL)
        self.assertIn(target.host, ("localhost", "127.0.0.1", "::1"))
        schema = "direct_test_" + uuid4().hex
        admin = AsyncDatabase(url=POSTGRES_URL)
        self.addAsyncCleanup(admin.close)
        async with admin.transaction(write=True) as conn:
            await conn.execute(CreateSchema(schema))

        async def cleanup():
            async with admin.transaction(write=True) as conn:
                await conn.execute(DropSchema(schema, cascade=True))

        self.addAsyncCleanup(cleanup)
        self.url = target.update_query_dict({"search_path": schema}).render_as_string(hide_password=False)
        return AsyncDatabase(url=self.url)

    # Тест-кейс: D10 · PostgreSQL, сохранность витрины.
    # allureid: 1d616719-7b09-4496-93eb-e10de3f2e871
    async def test_d10_postgres(self):
        """Тест-кейс: PostgreSQL, сохранность витрины.

        Ожидается чтение цен и метаданных с другого соединения.
        """
        # Given
        await self.initial_prices()
        # When
        result = await self.confirm(await self.prepare())
        # Then
        await self.check_saved(result, AsyncDatabase(url=self.url))
