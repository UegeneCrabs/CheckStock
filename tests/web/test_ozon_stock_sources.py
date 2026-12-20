import asyncio
from datetime import timedelta
from uuid import UUID

from tests.web.ozon_stock_fixture import BASE, FIELDS, StockTableCase
from tests.web.ozon_stock_sources import Balances, seed


class StockSourcesTests(StockTableCase):
    def assert_demand(self, stock, orders=42, average=2, *, missing=(), compact=False):
        self.assertEqual(stock["period_days"], 21)
        self.assertEqual(stock["orders_21d"], orders)
        self.assertEqual(stock["average_daily_orders"], average)
        coverage = stock["coverage"]
        self.assertEqual(coverage["days"], 21 - len(missing))
        self.assertEqual(coverage["expected_days"], 21)
        self.assertIs(coverage["complete"], not missing)
        self.assertIs(coverage["stale"], False)
        if not compact:
            dates = [(self.day - timedelta(days=i)).isoformat() for i in range(20, -1, -1)]
            self.assertEqual(coverage["dates"], [day for day in dates if day not in missing])
            self.assertEqual(coverage["missing_dates"], list(missing))

    def assert_identity(self, response, store="trusthome"):
        (product,) = response.json()["products"]
        self.assertEqual((product["store_slug"], product["article"]), (store, "X"))

    def assert_supply(self, stock, *, partial=False, state="awaiting_acceptance"):
        self.assertIs(stock["inbound_partial"], partial)
        self.assertEqual(stock["inbound_state"], state)

    def assert_locations(self, stock):
        self.assertCountEqual(
            stock["fulfillment_locations"],
            [{"name": "Север", "quantity": 1}, {"name": "Юг", "quantity": 2}],
        )

    # Тест-кейс: состав полной строки.
    # allureid: 97d278a2-8539-4572-bce9-5f14b5648352
    async def test_full_stock(self):
        """Тест-кейс: остатки трёх схем, ФФ, заказы после отмен и поставка.
        Ожидается 21 шт. на 10,5 дня и отдельно 7 шт. на приёмке.
        """
        # Given
        await seed(self.db, self.day, self.now)

        # When
        response = await self.get()

        # Then
        stock = self.assert_stock(response)
        self.assert_identity(response)
        self.assert_demand(stock)
        self.assert_locations(stock)
        self.assert_supply(stock)

    # Тест-кейс: окно заказов по Москве.
    # allureid: e6c537b8-9314-433c-8ad1-94caea09c42b
    async def test_moscow_window(self):
        """Тест-кейс: заказы по обе стороны полуночи D−20 и сегодня.
        Ожидается 42 заказа за один и тот же 21 день при смене периода экономики.
        """
        # Given
        await seed(self.db, self.day, self.now, boundaries=True)

        # When
        reports = [(period, await self.get(period_days=period)) for period in (7, 14)]

        # Then
        for period, response in reports:
            with self.subTest(period=period):
                self.assert_demand(self.assert_stock(response))
                self.assert_identity(response)
                self.assertEqual(
                    response.json()["period_from"], (self.day - timedelta(days=period)).isoformat()
                )
                self.assertEqual(response.json()["period_to"], (self.day - timedelta(days=1)).isoformat())

    # Тест-кейс: неполное покрытие заказов.
    # allureid: 56b3fde5-c75e-476a-a316-a991b3864636
    async def test_missing_order_day(self):
        """Тест-кейс: отсутствует подтверждение FBS за D−8.
        Ожидается пропуск одной даты, неизвестные заказы, среднее и запас в днях.
        """
        # Given
        await seed(self.db, self.day, self.now, missing=True)

        # When
        response = await self.get()

        # Then
        stock = self.assert_stock(response, (21, 8, 10, 3, None, 7))
        self.assert_demand(stock, None, None, missing=((self.day - timedelta(days=8)).isoformat(),))

    # Тест-кейс: нет заказов при полном покрытии.
    # allureid: 611b1a37-83f2-47d7-b25e-f9c5764a2715
    async def test_zero_demand(self):
        """Тест-кейс: все единицы отменены, поставок нет.
        Ожидается подтверждённый числовой ноль для спроса, дней и количества в пути.
        """
        # Given
        await seed(self.db, self.day, self.now, cancelled=True)

        # When
        response = await self.get()

        # Then
        stock = self.assert_stock(response, (21, 8, 10, 3, 0, 0))
        self.assert_demand(stock, 0, 0)
        self.assert_supply(stock)
        for key in ("orders_21d", "average_daily_orders", "days", "inbound"):
            self.assertIn(type(stock[key]), (int, float))

    # Тест-кейс: частичный остаток.
    # allureid: 9fd753d3-3a1e-4e08-bea5-773b5e8ac0b2
    async def test_partial_balance(self):
        """Тест-кейс: карточка новее подтверждения, известны только FBO и ФФ.
        Ожидается сумма 13 и 6,5 дня при неизвестном FBS.
        """
        # Given
        balances = Balances(schemes=(("fbo", 10),), newer_card=True)
        await seed(self.db, self.day, self.now, balances=balances)

        # When
        response = await self.get()

        # Then
        stock = self.assert_stock(response, (13, None, 10, 3, 6.5, 7))
        self.assert_demand(stock)

    # Тест-кейс: все источники остатка неизвестны.
    # allureid: 9f179c47-12b9-4a29-a2ed-509e42ef6d71
    async def test_unconfirmed_empty_registers(self):
        """Тест-кейс: после обновления карточки остатки ещё не подтверждены.
        Ожидается рабочий товар с неизвестным запасом, известным спросом и поставкой.
        """
        # Given
        balances = Balances(schemes=(), locations=(), newer_card=True)
        await seed(self.db, self.day, self.now, balances=balances)

        # When
        response = await self.get(stock="all")

        # Then
        stock = self.assert_stock(response, (None, None, None, None, None, 7))
        self.assertIs(response.json()["products"][0]["stock_paused"], False)
        self.assertEqual(stock["fulfillment_locations"], [])
        self.assert_demand(stock)
        self.assert_supply(stock)

    # Тест-кейс: приостановка и отбор.
    # allureid: b7cf3313-2292-488c-b36c-e43786e1674c
    async def test_confirmed_empty_registers(self):
        """Тест-кейс: товар без остатков с подтверждением на момент обновления карточки.
        Ожидается приостановка и четыре нулевых количества только в двух выборках.
        """
        # Given
        await seed(self.db, self.day, self.now, balances=Balances(schemes=(), locations=()))

        # When
        reports = {
            mode: await self.get(stock=mode) for mode in ("all", "out_of_stock", "working", "in_stock")
        }

        # Then
        for mode, response in reports.items():
            with self.subTest(mode=mode):
                self.assertEqual(response.status_code, 200)
                if mode in ("working", "in_stock"):
                    self.assertEqual(response.json()["products"], [])
                    continue
                stock = self.assert_stock(response, (0, 0, 0, 0, None, None))
                self.assert_identity(response)
                self.assertIs(response.json()["products"][0]["stock_paused"], True)
                self.assertEqual(stock["fulfillment_locations"], [])
                self.assertEqual(stock["period_days"], 21)
                for key in ("orders_21d", "average_daily_orders", "coverage"):
                    self.assertIsNone(stock[key])
                self.assert_supply(stock, partial=True, state="unavailable")

    # Тест-кейс: известная часть поставки.
    # allureid: 484d9804-cf5f-4152-9e3a-8e8660e8f26d
    async def test_ambiguous_inbound(self):
        """Тест-кейс: общая часть артикула без штрихкода и отдельная точная поставка.
        Ожидается 7 шт. только для первой позиции, обе суммы неполные.
        """
        # Given
        await seed(self.db, self.day, self.now, ambiguous=True)

        # When
        response = await self.get()

        # Then
        self.assertEqual(response.status_code, 200)
        products = response.json()["products"]
        self.assertCountEqual([row["article"] for row in products], ["X / 1", "X / 2"])
        stocks = {row["article"]: row["stock"] for row in products}
        self.assertEqual(tuple(stocks["X / 1"][field] for field in FIELDS), BASE)
        self.assertIsNone(stocks["X / 2"]["inbound"])
        for stock in stocks.values():
            self.assert_supply(stock, partial=True)

    # Тест-кейс: нет свежего снимка поставок.
    # allureid: 3521f041-42ff-4d57-9fd0-c4cafa69d51d
    async def test_stale_inbound(self):
        """Тест-кейс: успешный снимок поставок на секунду старше предела свежести.
        Ожидается недоступное поступление при известных остатках и спросе.
        """
        # Given
        await seed(self.db, self.day, self.now, stale=True)

        # When
        response = await self.get()

        # Then
        stock = self.assert_stock(response, (21, 8, 10, 3, 10.5, None))
        self.assert_supply(stock, partial=True, state="unavailable")
        self.assert_demand(stock)

    # Тест-кейс: один артикул в двух кабинетах.
    # allureid: f5e3ace9-368f-431b-8122-dfc860b2ad66
    async def test_same_article_different_stores(self):
        """Тест-кейс: общий артикул X с разными остатками и складами.
        Ожидается независимый расчёт по каждому кабинету.
        """
        # Given
        self.stores = ("trusthome", "tris")
        for store in self.stores:
            await seed(self.db, self.day, self.now, store)

        # When
        response = await self.get()

        # Then
        self.assertEqual(response.status_code, 200)
        products = response.json()["products"]
        self.assertCountEqual(
            [(p["store_slug"], p["article"]) for p in products], [("trusthome", "X"), ("tris", "X")]
        )
        stocks = {row["store_slug"]: row["stock"] for row in products}
        first, second = stocks["trusthome"], stocks["tris"]
        self.assertEqual(tuple(first[key] for key in FIELDS), BASE)
        self.assertEqual(tuple(second[key] for key in FIELDS), (12, 4, 6, 2, 4, 1))
        self.assert_demand(first)
        self.assert_demand(second, 63, 3)
        self.assert_locations(first)
        self.assertEqual(second["fulfillment_locations"], [{"name": "Запад", "quantity": 2}])
        self.assert_supply(first)
        self.assert_supply(second)

    # Тест-кейс: недоступный магазин.
    # allureid: 630dc600-6110-4a1f-8bc7-e15cabf18912
    async def test_denied_store_and_publication(self):
        """Тест-кейс: чтение чужого кабинета при известной опубликованной версии.
        Ожидается отказ 403 на таблице, запросе версии и канале событий.
        """
        # Given
        self.stores = ("trusthome", "tris")
        for store in self.stores:
            await seed(self.db, self.day, self.now, store)
        allowed = await self.get(store="tris")
        self.assert_stock(allowed, (12, 4, 6, 2, 4, 1))
        self.assert_identity(allowed, "tris")
        version = str(UUID(allowed.headers["X-Ozon-Report-Version"]))
        published = allowed.headers["X-Ozon-Report-Published-At"]

        # When
        self.stores = ("trusthome",)
        async with asyncio.timeout(5):
            denied = (
                await self.get(store="tris"),
                await self.get(store="tris", headers={"X-Ozon-Report-Version": version}),
                await self.get("/table-version", store="tris", view="full"),
                await self.get("/table-events", store="tris", view="full"),
            )

        # Then
        for response in denied:
            with self.subTest(url=response.url):
                self.assertEqual(response.status_code, 403)
                self.assertNotIn("X-Ozon-Report-Version", response.headers)
                self.assertNotIn("X-Ozon-Report-Published-At", response.headers)
                for value in (version, published, "published_at", "data:", "products", "tris", "Запад"):
                    self.assertNotIn(value, response.text)

    # Тест-кейс: нули Ozon у работающего товара.
    # allureid: 0c11ef7d-e9ef-43dc-a0c0-e2cf038d7617
    async def test_known_zero_with_fulfillment(self):
        """Тест-кейс: нет запасов Ozon, склад ФФ не пуст.
        Ожидается рабочий товар с числовыми нулями Ozon и запасом на 1,5 дня.
        """
        # Given
        balances = Balances(schemes=(), locations=(("Север", 3),))
        await seed(self.db, self.day, self.now, balances=balances)

        # When
        response = await self.get()

        # Then
        stock = self.assert_stock(response, (3, 0, 0, 3, 1.5, 7))
        self.assertIs(response.json()["products"][0]["stock_paused"], False)
        for key in ("fbo", "fbs"):
            self.assertIs(type(stock[key]), int)
        self.assertEqual(stock["fulfillment_locations"], [{"name": "Север", "quantity": 3}])
        self.assert_demand(stock)

    # Тест-кейс: совместимость представлений.
    # allureid: da5752a2-32eb-4677-a8bc-22a8af4b924d
    async def test_projections(self):
        """Тест-кейс: полный отчёт, метрики и список продуктов.
        Ожидается одинаковый набор значений и признаков полноты во всех проекциях.
        """
        # Given
        await seed(self.db, self.day, self.now)

        # When
        reports = {path: await self.get(path, store="trusthome") for path in ("", "/metrics", "/products")}

        # Then
        for path, response in reports.items():
            with self.subTest(path=path):
                stock = self.assert_stock(response)
                self.assert_identity(response)
                self.assert_demand(stock, compact=path == "/products")
                self.assert_supply(stock)
                self.assert_locations(stock)
