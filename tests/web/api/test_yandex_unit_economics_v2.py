import asyncio
import json
import unittest
from contextlib import AsyncExitStack
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import insert, update

from app.access.auth import SESSION_COOKIE
from app.config import settings
from app.container import ApplicationContainer
from app.core.constants import UI_AUTH, UI_ECONOMICS
from app.core.domain import MOSCOW_TIMEZONE
from app.core.stores import StoreSlug
from app.dto.identity import CreateUserCommand, User
from app.dto.unit_economics_1c import WbEconomicsPageQuery
from app.economics.yandex import read_api
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.async_resources import AsyncResources
from app.infrastructure.database import database_for_path
from app.infrastructure.feature_toggles_orm import FeatureToggleAssignmentRecord
from app.infrastructure.orm import MarketplaceStockRecord, OrmBase, SessionRecord, StockItemRecord, UserRecord
from app.main import create_app
from app.repositories import unit_economics_yandex as metrics
from app.web.routers.unit_economics import sales_unit_economics_1c
from tests.web.api.yandex_unit_economics_data_cases import YandexEconomicsDataCases

BASE = "/api/v2/sales/unit-economics-1c/yandex-market"
LEGACY = "/sales/unit-economics-1c/yandex-market"
STOCK = BASE + "/stock"
CALCULATIONS = BASE + "/calculations"
COLLECTIONS = {BASE: "products", STOCK: "stock", CALCULATIONS: "calculations"}
MAIN_ORIGIN = "https://checkstock.test"
UI_ORIGIN = "https://ui.checkstock.test"
STORE = "rimili"
SECOND_STORE = "trusthome"
HIDDEN = "tris"
EMPTY = "gogol"
MARKETPLACE = "YANDEX MARKET"
FLAG = "redirect_yandex_economics_to_react"
TODAY = datetime(2026, 10, 4, 12, tzinfo=MOSCOW_TIMEZONE)


class YandexUnitEconomicsV2Tests(YandexEconomicsDataCases, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        path = Path(self.enterContext(TemporaryDirectory())) / "yandex-v2.sqlite3"
        self.enterContext(patch("app.repositories.core.DB_PATH", path))
        self.addCleanup(object.__setattr__, settings, "ui_origin", settings.ui_origin)
        object.__setattr__(settings, "ui_origin", UI_ORIGIN)
        self.now = TODAY
        for module in ("app.web.routers.unit_economics", "app.web.api.yandex_unit_economics"):
            clock = self.enterContext(patch(module + ".datetime", wraps=datetime))
            clock.now.side_effect = lambda tz: self.now.astimezone(tz)
        self.database = database_for_path(path)
        self.addCleanup(self.database.dispose)
        OrmBase.metadata.create_all(self.database.engine)
        container = ApplicationContainer(lambda: path)
        self.identity = container.identity
        user = container.identity.create_user(
            CreateUserCommand(
                full_name="ЯМ API v2",
                login="yandex-v2",
                password_hash="local-fixture-password-hash",
                created_at=datetime.now(UTC),
            )
        )
        self.user_id = user.root
        self.user = container.identity.get_user(user)
        self.assertIsNotNone(self.user)
        self.main_token = container.identity.start_session(user).value
        self.ui_token = container.identity.start_session(user).value
        self.main_cookie = f"{SESSION_COOKIE}={self.main_token}"
        self.ui_cookie = f"{UI_AUTH.secure_cookie}={self.ui_token}"
        self.stores = (STORE, SECOND_STORE, EMPTY)
        self.enterContext(
            patch("app.web.routers.unit_economics.accessible_stores", side_effect=self.accessible)
        )
        self.enterContext(
            patch("app.web.api.yandex_unit_economics.accessible_stores", side_effect=self.accessible)
        )
        for index, store in enumerate((STORE, SECOND_STORE, HIDDEN), start=5):
            self.add_product(store, "SKU", index, name=f"Товар {store}")

        app = create_app(container)
        resources = await self.enterAsyncContext(AsyncExitStack())
        app.state.async_resources = await resources.enter_async_context(
            AsyncResources(database=AsyncDatabase(url="", path=path))
        )
        self.client = await resources.enter_async_context(AsyncClient(transport=ASGITransport(app=app)))

    def accessible(self, user: object, marketplace: str) -> tuple[str, ...]:
        return (STORE,) if marketplace == "WB" else self.stores

    def add_product(self, store: str, article: str, quantity: int = 0, *, name: str = "") -> None:
        key = {"store_slug": store, "marketplace": MARKETPLACE, "article": article}
        with self.database.engine.begin() as conn:
            conn.execute(insert(StockItemRecord).values(**key, barcode="", name=name or article))
            conn.execute(insert(MarketplaceStockRecord).values(**key, scheme="fbo", quantity=quantity))

    async def request(
        self,
        path: str,
        params: dict[str, str] | None = None,
        *,
        method: str = "GET",
        origin: str = MAIN_ORIGIN,
        cookie: str | None = None,
        accept: str = "*/*",
    ) -> Response:
        headers = {"Accept": accept, "Origin": UI_ORIGIN}
        if cookie != "":
            headers["Cookie"] = cookie if cookie is not None else self.main_cookie
        return await self.client.request(method, origin + path, params=params, headers=headers)

    def assert_contract(self, response: Response, status: int = 200) -> dict:
        self.assertEqual(response.status_code, status, response.text[:500])
        self.assertTrue(response.headers["content-type"].startswith("application/json"))
        self.assertEqual(response.headers.get("cache-control"), "private, no-store")
        body = response.json()
        self.assertIs(body["ok"], status == 200)
        if status != 200:
            self.assertEqual(set(body), {"ok", "error"})
            self.assertTrue(body["error"])
        return body

    async def get_collection(self, path: str, **params: str) -> list[dict]:
        return self.assert_contract(await self.request(path, params))[COLLECTIONS[path]]

    # Тест-кейс: OpenAPI описывает три GET и собственные DTO.
    # allureid: 9dacc10f-0bf8-4a42-a3d3-5fdd38ab43eb
    async def test_openapi(self) -> None:
        """Тест-кейс: Схема API v2.
        Ожидается описание коллекций, параметров и штатных ошибок.
        """
        # Given: приложение с действующей сессией.
        # When: читаем схему приложения.
        schema = (await self.request("/openapi.json")).json()
        # Then: каждый метод описывает свой ответ и параметры.
        coverage = schema["components"]["schemas"]["YandexCompactCoverage"]["properties"]
        missing = coverage["missing_parameters"]
        self.assertEqual(missing["type"], "object")
        self.assertEqual(missing.get("propertyNames"), {"format": "date"})
        codes = missing["additionalProperties"]
        self.assertEqual((codes["type"], codes["items"]["type"]), ("array", "string"))
        self.assertEqual(coverage["unavailable_dates"]["items"]["format"], "date")
        for path, collection in COLLECTIONS.items():
            with self.subTest(path=path):
                endpoint = schema["paths"].get(path, {})
                self.assertEqual(set(endpoint), {"get"})
                operation = endpoint["get"]
                expected = {"store", "article"}
                if path == CALCULATIONS:
                    expected |= {"period_days", "date_from", "date_to"}
                self.assertEqual({item["name"] for item in operation["parameters"]}, expected)
                responses = operation["responses"]
                for status in ("200", "400", "401", "403", "404"):
                    ref = responses[status]["content"]["application/json"]["schema"]["$ref"]
                    fields = schema["components"]["schemas"][ref.split("/")[-1]]["properties"]
                    self.assertIn("ok", fields)
                    self.assertIn(collection if status == "200" else "error", fields)

                def properties(ref: str) -> dict:
                    return schema["components"]["schemas"][ref.split("/")[-1]]["properties"]

                payload = properties(responses["200"]["content"]["application/json"]["schema"]["$ref"])
                items = payload[collection]["items"]
                rows = items.get("anyOf", [items])
                expected_fields = {
                    BASE: {"name", "price_check", "tag_data", "is_new"},
                    STOCK: {"fbs", "fbo", "fulfillment", "total", "sellable", "inbound", "inbound_partial"},
                    CALCULATIONS: {"price", "current_economics", "economics_7d", "advertising", "stock"},
                }
                for row in rows:
                    self.assertLessEqual(
                        {"store_slug", "article"} | expected_fields[path], properties(row["$ref"]).keys()
                    )
                if path == CALCULATIONS:
                    self.assertLessEqual(
                        {"period_days", "period_from", "period_to", "period_mode", "last_complete_day"},
                        payload.keys(),
                    )
                self.assertNotIn("target_json", str(schema["components"]["schemas"].get("YandexPrices")))

    # Тест-кейс: На основном хосте три GET доступны независимо от флага.
    # allureid: 42132fb4-0b5c-4744-81ad-be0e4e1c1fa8
    async def test_direct(self) -> None:
        """Тест-кейс: FastAPI-сессия для v2.
        Ожидается сохранённый товар независимо от назначения флага.
        """
        # Given: сессия FastAPI и товар с остатком.
        for flag in (False, True):
            if flag:
                with self.database.engine.begin() as conn:
                    conn.execute(
                        insert(FeatureToggleAssignmentRecord).values(feature_key=FLAG, user_id=self.user_id)
                    )
            # When: запрашиваем адресный ответ каждого метода.
            for path in COLLECTIONS:
                rows = await self.get_collection(path, store=STORE, article="SKU")
                # Then: получаем ровно один запрошенный ключ.
                self.assertEqual([(row["store_slug"], row["article"]) for row in rows], [(STORE, "SKU")])

    # Тест-кейс: Точные прокси-пути читаются с React-сессией.
    # allureid: 326f48a3-47c9-4f83-8b5d-d96a2672053c
    async def test_proxy(self) -> None:
        """Тест-кейс: React-сессия для v2.
        Ожидается успешный JSON через три точных прокси-пути.
        """
        # Given: React-сессия и выключенный флаг.
        for path, key in COLLECTIONS.items():
            # When: читаем коллекцию через прокси.
            response = await self.request(
                UI_ECONOMICS.proxy_prefix + path,
                {"store": STORE, "article": "SKU"},
                origin=UI_ORIGIN,
                cookie=self.ui_cookie,
            )
            # Then: прокси возвращает коллекцию выбранного товара.
            self.assertEqual(self.assert_contract(response)[key][0]["article"], "SKU")

    def assert_rejected_sources(self) -> None:
        for function in (
            "app.db.get_catalog_items",
            "app.db.get_stock_items",
            "app.economics.yandex.calculations.load_products",
        ):
            self.enterContext(patch(function, side_effect=AssertionError(f"Unexpected read: {function}")))

    async def check_sessions(self, *, mode: str) -> None:
        self.assert_rejected_sources()
        for accept in ("*/*", "text/html", "application/json"):
            for path in COLLECTIONS:
                for proxy in (False, True):
                    origin = UI_ORIGIN if proxy else MAIN_ORIGIN
                    url = UI_ECONOMICS.proxy_prefix + path if proxy else path
                    cookie = "" if mode == "missing" else self.ui_cookie if proxy else self.main_cookie
                    if mode == "opposite":
                        cookie = self.main_cookie if proxy else self.ui_cookie
                    response = await self.request(
                        url, {"article": ""}, origin=origin, cookie=cookie, accept=accept
                    )
                    self.assert_contract(response, 401)
                    self.assertNotIn("location", response.headers)

    async def check_proxy_rejection(
        self, paths: tuple[str, ...], *, origin: str = UI_ORIGIN, methods: tuple[str, ...] = ("GET",)
    ) -> None:
        for path in paths:
            for method in methods:
                response = await self.request(
                    UI_ECONOMICS.proxy_prefix + path, method=method, origin=origin, cookie=self.ui_cookie
                )
                self.assertEqual(response.status_code, 404)
                self.assertNotIn("location", response.headers)

    async def check_invalid_key(self, *queries: dict[str, str]) -> None:
        self.assert_rejected_sources()
        for path in COLLECTIONS:
            for params in queries:
                self.assert_contract(await self.request(path, params), 400)

    async def check_period(self, query: dict[str, str], days: int, start: str, mode: str) -> None:
        first = date.fromisoformat(start)
        last = date(2026, 10, 3)
        order_amounts = {first - timedelta(days=1): 900, first: 13, last: 30, last + timedelta(days=1): 800}
        for day, amount in order_amounts.items():
            key = day.isoformat()
            metrics.save_daily(
                STORE,
                "orders",
                [{"article": "SKU", "day": key, "orders_count": 1, "orders_amount": amount}],
                key,
                key,
                TODAY.isoformat(),
            )
        response = await self.request(CALCULATIONS, {"store": STORE, **query})
        body = self.assert_contract(response)
        self.assertEqual(body["period_from"], start)
        self.assertEqual(body["period_to"], "2026-10-03")
        self.assertEqual(body["period_days"], days)
        self.assertEqual(body["period_mode"], mode)
        self.assertEqual(body["last_complete_day"], "2026-10-03")
        self.assertEqual(body["calculations"][0]["economics_7d"]["turnover"], 30 if days == 1 else 43)

    async def check_invalid_period(self, query: dict[str, str]) -> None:
        self.assert_rejected_sources()
        response = await self.request(CALCULATIONS, {"store": STORE, **query})
        self.assert_contract(response, 400)

    # Тест-кейс: Недоступный прокси на основном хосте.
    # allureid: 42829ccb-66b6-4368-9371-89e693f21679
    async def test_wrong_proxy_host(self) -> None:
        """Тест-кейс: Недоступный прокси на основном хосте.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        self.assert_rejected_sources()
        await self.check_proxy_rejection(tuple(COLLECTIONS), origin=MAIN_ORIGIN)

    # Тест-кейс: Отказ для соседних путей.
    # allureid: 757101d4-e527-4616-b816-629e8948cf08
    async def test_adjacent_proxy_paths(self) -> None:
        """Тест-кейс: Отказ для соседних путей.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        self.assert_rejected_sources()
        await self.check_proxy_rejection(
            tuple(BASE + suffix for suffix in ("/stock/", "/stocking", "/calculations/extra"))
        )

    # Тест-кейс: Отказ для методов кроме GET.
    # allureid: d4981932-5863-4128-a6cf-a0a643054ddd
    async def test_proxy_read_only(self) -> None:
        """Тест-кейс: Отказ для методов кроме GET.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        self.assert_rejected_sources()
        await self.check_proxy_rejection(
            tuple(COLLECTIONS), methods=("POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")
        )

    # Тест-кейс: Приоритет проверки сессии.
    # allureid: 4950add6-145c-47ac-8992-7de683229651
    async def test_missing_sessions(self) -> None:
        """Тест-кейс: Приоритет проверки сессии.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_sessions(mode="missing")

    # Тест-кейс: Отказ для истёкшей сессии.
    # allureid: cc238a95-b832-4a6b-a58c-4eeef3a8a322
    async def test_expired_sessions(self) -> None:
        """Тест-кейс: Отказ для истёкшей сессии.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        with self.database.engine.begin() as conn:
            conn.execute(update(SessionRecord).values(expires_at="2000-01-01T00:00:00+00:00"))
        await self.check_sessions(mode="active")

    # Тест-кейс: Отказ для неактивного пользователя.
    # allureid: 814a3d25-5c25-46fd-956d-502b732d26ff
    async def test_inactive_user(self) -> None:
        """Тест-кейс: Отказ для неактивного пользователя.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        with self.database.engine.begin() as conn:
            conn.execute(update(UserRecord).where(UserRecord.id == self.user_id).values(is_active=0))
        await self.check_sessions(mode="active")

    # Тест-кейс: Отказ для cookie другого хоста.
    # allureid: 0618ab46-23da-4c85-9480-2f2d2253a9bb
    async def test_opposite_host_cookies(self) -> None:
        """Тест-кейс: Отказ для cookie другого хоста.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_sessions(mode="opposite")

    # Тест-кейс: Адресация кабинета и SKU со специальными символами.
    # allureid: 031cf9b9-5b98-42b1-85a6-e7075ac5f4e7
    async def test_compound_key(self) -> None:
        """Тест-кейс: Адресация кабинета и SKU со специальными символами.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        article = "АрТ / X+1"
        for store in (STORE, SECOND_STORE, HIDDEN):
            self.add_product(store, article, 3, name=store)
        self.add_product(STORE, article.lower(), 1)
        for path in COLLECTIONS:
            rows = await self.get_collection(path)
            self.assertEqual(
                {(p["store_slug"], p["article"]) for p in rows if p["article"] != "SKU"},
                {(STORE, article), (SECOND_STORE, article), (STORE, article.lower())},
            )
            store_rows = await self.get_collection(path, store=" RIMILI ")
            self.assertTrue(store_rows)
            self.assertTrue(all(p["store_slug"] == STORE for p in store_rows))
            selected = await self.get_collection(path, store=" RIMILI ", article=f" {article} ")
            self.assertEqual([(p["store_slug"], p["article"]) for p in selected], [(STORE, article)])

    # Тест-кейс: Ошибка при артикуле без магазина.
    # allureid: c1db4dc6-2194-4ad0-9f4d-93c54561836b
    async def test_article_requires_store(self) -> None:
        """Тест-кейс: Ошибка при артикуле без магазина.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_invalid_key({"article": "SKU"})

    # Тест-кейс: Ошибка при пустом магазине.
    # allureid: 332e2b60-c418-4950-ac15-19c6f8806080
    async def test_empty_store(self) -> None:
        """Тест-кейс: Ошибка при пустом магазине.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_invalid_key({"store": ""}, {"store": "  "})

    # Тест-кейс: Ошибка при пустом артикуле.
    # allureid: 84776bb7-0073-4013-8e52-eebd487393dc
    async def test_empty_article(self) -> None:
        """Тест-кейс: Ошибка при пустом артикуле.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_invalid_key({"store": STORE, "article": ""}, {"store": STORE, "article": "  "})

    # Тест-кейс: Отказ для недоступного магазина.
    # allureid: 42ac2c1a-c0d8-46bb-bee0-bae424ae8004
    async def test_forbidden_store(self) -> None:
        """Тест-кейс: Отказ для недоступного магазина.
        Ожидается ответ по контракту сценария.
        """
        # Given: в реестре есть кабинеты A и недоступный ему кабинет.
        self.assertIsInstance(StoreSlug(STORE), StoreSlug)
        self.assertIsInstance(StoreSlug(HIDDEN), StoreSlug)
        for invalid in ("", "SKU", "unknown"):
            with self.subTest(slug=invalid), self.assertRaises(ValueError):
                StoreSlug(invalid)
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        self.assert_rejected_sources()
        for path in COLLECTIONS:
            for store in (HIDDEN, "unknown"):
                for params in ({"store": store}, {"store": store, "article": "SKU"}):
                    self.assert_contract(await self.request(path, params), 403)

    # Тест-кейс: Параллельные расчёты одинакового SKU с разными правами.
    # allureid: 35280d85-041f-4c69-8bd3-004ea212bc2a
    async def test_calculations_isolate_concurrent_sessions(self) -> None:
        """Тест-кейс: Две сессии с одним общим кабинетом и запрещённый адресный запрос.
        Ожидается паритет с последовательными ответами и отказ до предметных чтений.
        """
        # Given
        other = self.identity.create_user(
            CreateUserCommand(
                full_name="Второй пользователь ЯМ",
                login="yandex-v2-other",
                password_hash="local-fixture-password-hash",
                created_at=TODAY,
            )
        )
        other_cookie = f"{SESSION_COOKIE}={self.identity.start_session(other).value}"
        allowed = {self.user_id: (STORE, SECOND_STORE), other.root: (SECOND_STORE, HIDDEN)}
        expected_prices = {}
        for i, store in enumerate((STORE, SECOND_STORE, HIDDEN), start=1):
            expected_prices[store] = 1000 * i
            self._source_1c(store=store, purchase_price=100 * i)
            self._storefront(store=store, seller_price=expected_prices[store])
            self._save_orders(
                store,
                "2026-10-01",
                {"article": "SKU", "day": "2026-10-01", "orders_count": 1, "orders_amount": 200 * i},
            )

        def access(user: User, _marketplace: str) -> tuple[str, ...]:
            return allowed[user.id]

        self.enterContext(patch("app.web.api.yandex_unit_economics.accessible_stores", side_effect=access))
        sequential = [
            self.assert_contract(await self.request(CALCULATIONS, cookie=cookie))
            for cookie in (self.main_cookie, other_cookie)
        ]
        barrier = Barrier(2, timeout=10)
        read_history = metrics.get_calculation_history

        def overlap(store: str, *args, **kwargs):
            if store == SECOND_STORE:
                barrier.wait()
            return read_history(store, *args, **kwargs)

        # When
        with (
            patch.object(metrics, "get_calculation_history", side_effect=overlap),
            patch.object(read_api, "read_calculations", wraps=read_api.read_calculations) as read,
        ):
            first, second, forbidden = await asyncio.gather(
                self.request(CALCULATIONS),
                self.request(CALCULATIONS, cookie=other_cookie),
                self.request(CALCULATIONS, {"store": STORE, "article": "SKU"}, cookie=other_cookie),
            )

        # Then
        self.assert_contract(forbidden, 403)
        self.assertCountEqual(
            [(call.args[0], call.args[1]) for call in read.call_args_list],
            [((STORE, SECOND_STORE), None), ((SECOND_STORE, HIDDEN), None)],
        )
        for response, fixture, stores in zip((first, second), sequential, allowed.values(), strict=True):
            body = self.assert_contract(response)
            self.assertEqual(body, fixture)
            self.assertEqual(
                {(row["store_slug"], row["article"]) for row in body["calculations"]},
                {(store, "SKU") for store in stores},
            )
            self.assertEqual(
                {row["store_slug"]: row["price"]["current"] for row in body["calculations"]},
                {store: expected_prices[store] for store in stores},
            )

    # Тест-кейс: Отказ для неизвестного и архивного артикула.
    # allureid: 15c7a1ea-55f2-4420-aeac-d5dddaf5ecfa
    async def test_missing_or_archived_article(self) -> None:
        """Тест-кейс: Отказ для неизвестного и архивного артикула.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        self.add_product(SECOND_STORE, "MISSING", 1)
        self.add_product(STORE, "ARCH", 1)
        metrics.save_snapshot(
            STORE, "archive", [{"article": "ARCH"}], "2026-10-03", "2026-10-03", TODAY.isoformat()
        )
        for path in COLLECTIONS:
            self.assertTrue(await self.get_collection(path, store=STORE, article="SKU"))
            for article in ("MISSING", "ARCH"):
                self.assert_contract(await self.request(path, {"store": STORE, "article": article}), 404)

    # Тест-кейс: Успешная пустая выборка.
    # allureid: 681da7e3-79be-4028-8099-b44773c23761
    async def test_empty_packet(self) -> None:
        """Тест-кейс: Успешная пустая выборка.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        for path in COLLECTIONS:
            self.assertEqual(await self.get_collection(path, store=EMPTY), [])
        self.stores = ()
        for path in COLLECTIONS:
            self.assertEqual(await self.get_collection(path), [])

    # Тест-кейс: Период по умолчанию.
    # allureid: 962c660e-4bc2-46ea-88e6-132affc5ea36
    async def test_default_period(self) -> None:
        """Тест-кейс: Период по умолчанию.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_period({}, 7, "2026-09-27", "preset")

    # Тест-кейс: Пресет на семь дней.
    # allureid: 3c272882-1d9f-44b0-a274-caa937d3ce8c
    async def test_seven_days(self) -> None:
        """Тест-кейс: Пресет на семь дней.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_period({"period_days": "7"}, 7, "2026-09-27", "preset")

    # Тест-кейс: Пресет на 14 дней.
    # allureid: af731302-cf51-47bf-b7df-a90dabbab579
    async def test_fourteen_days(self) -> None:
        """Тест-кейс: Пресет на 14 дней.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_period({"period_days": "14"}, 14, "2026-09-20", "preset")

    # Тест-кейс: Пресет на 30 дней.
    # allureid: d472593b-08ca-47e2-bc4f-ebc2c103394e
    async def test_thirty_days(self) -> None:
        """Тест-кейс: Пресет на 30 дней.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_period({"period_days": "30"}, 30, "2026-09-04", "preset")

    # Тест-кейс: Нечисловой пресет.
    # allureid: d5d4521f-3e81-49b0-b136-2e1938e3951a
    async def test_nonnumeric_preset(self) -> None:
        """Тест-кейс: Нечисловой пресет.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_period({"period_days": "abc"}, 7, "2026-09-27", "preset")

    # Тест-кейс: Неподдерживаемый пресет.
    # allureid: 9cf50a50-66d8-43ff-be9c-2ae5c7a32381
    async def test_unsupported_preset(self) -> None:
        """Тест-кейс: Неподдерживаемый пресет.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_period({"period_days": "15"}, 7, "2026-09-27", "preset")

    # Тест-кейс: Однодневный период.
    # allureid: 97fb06e6-7987-441a-8ccf-dd8736f17753
    async def test_one_day(self) -> None:
        """Тест-кейс: Однодневный период.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_period(
            {"period_days": "14", "date_from": "2026-10-03", "date_to": "2026-10-03"},
            1,
            "2026-10-03",
            "custom",
        )
        response = await self.request(
            CALCULATIONS,
            {"store": STORE, "article": "SKU", "date_from": "0001-01-01", "date_to": "0001-01-01"},
        )
        self.assertEqual(self.assert_contract(response)["period_from"], "0001-01-01")

    # Тест-кейс: Максимальный период.
    # allureid: 3ac92e22-c45a-4640-9af2-74102719e2a1
    async def test_maximum_days(self) -> None:
        """Тест-кейс: Максимальный период.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_period(
            {"period_days": "14", "date_from": "2025-10-03", "date_to": "2026-10-03"},
            366,
            "2025-10-03",
            "custom",
        )

    # Тест-кейс: Превышение максимальной длительности.
    # allureid: dbd390e4-6e8b-4643-a5cb-ac9a12525c53
    async def test_too_many_days(self) -> None:
        """Тест-кейс: Превышение максимальной длительности.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_invalid_period({"date_from": "2025-10-02", "date_to": "2026-10-03"})

    # Тест-кейс: Только дата начала.
    # allureid: 757d6167-0e7f-4bd9-a3fb-5fc7ebdc221f
    async def test_date_from_only(self) -> None:
        """Тест-кейс: Только дата начала.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_invalid_period({"date_from": "2026-10-01"})

    # Тест-кейс: Только дата окончания.
    # allureid: 2a7dfd2b-8daa-47eb-b9f1-d595f3d6da81
    async def test_date_to_only(self) -> None:
        """Тест-кейс: Только дата окончания.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_invalid_period({"date_to": "2026-10-03"})

    # Тест-кейс: Неверный формат даты.
    # allureid: 415ed398-a237-4eef-888a-abc0bcc302d6
    async def test_invalid_format(self) -> None:
        """Тест-кейс: Неверный формат даты.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_invalid_period({"date_from": "03.10.2026", "date_to": "2026-10-03"})

    # Тест-кейс: Даты в обратном порядке.
    # allureid: f8c12fb1-7435-40f5-8ef3-938622e0edb8
    async def test_reversed_dates(self) -> None:
        """Тест-кейс: Даты в обратном порядке.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_invalid_period({"date_from": "2026-10-03", "date_to": "2026-10-02"})

    # Тест-кейс: Диапазон заканчивается текущим днём.
    # allureid: 7e639624-ba11-42df-ad22-6276308f0cf9
    async def test_unfinished_day(self) -> None:
        """Тест-кейс: Диапазон заканчивается текущим днём.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        await self.check_invalid_period({"date_from": "2026-10-03", "date_to": "2026-10-04"})

    # Тест-кейс: Смена завершённого дня в полночь по Москве.
    # allureid: 7db96abd-65cc-42b2-beba-7688b87df367
    async def test_moscow_midnight(self) -> None:
        """Тест-кейс: Смена завершённого дня в полночь по Москве.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        for when, code, last in (("20:59:59", 400, "2026-10-02"), ("21:00:00", 200, "2026-10-03")):
            self.now = datetime.fromisoformat(f"2026-10-03T{when}+00:00")
            body = self.assert_contract(await self.request(CALCULATIONS, {"store": EMPTY}))
            self.assertEqual(body["last_complete_day"], last)
            response = await self.request(
                CALCULATIONS, {"store": EMPTY, "date_from": "2026-10-03", "date_to": "2026-10-03"}
            )
            self.assert_contract(response, code)

    # Тест-кейс: Приоритет проверки периода перед магазином.
    # allureid: fa719ae1-078f-475d-ac01-52388e0ccff3
    async def test_period_before_store(self) -> None:
        """Тест-кейс: Приоритет проверки периода перед магазином.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        self.assert_rejected_sources()
        self.assert_contract(
            await self.request(CALCULATIONS, {"store": HIDDEN, "date_from": "2026-10-01"}), 400
        )
        self.assert_contract(await self.request(CALCULATIONS, {"store": HIDDEN}), 403)

    # Тест-кейс: Старый HTML сохраняет адрес JSON.
    # allureid: 9cd98da9-eb46-4a02-a535-6f2b830b8dfa
    async def test_legacy_products_endpoint(self) -> None:
        """Тест-кейс: Старый HTML сохраняет адрес JSON.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        with self.database.engine.begin() as conn:
            conn.execute(insert(FeatureToggleAssignmentRecord).values(feature_key=FLAG, user_id=self.user_id))
        html = await self.request(LEGACY, {"ui": "legacy", "period_days": "14"})
        self.assertEqual(html.status_code, 200)
        self.assertIn(LEGACY + "?data=1", html.text)
        response = await self.request(LEGACY, {"data": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("products", response.json())

    # Тест-кейс: Совместимость пресета и собственных дат WB.
    # allureid: c2a41b9b-35d7-4c22-9712-c8b047e05bf9
    async def test_wb_period_compatibility(self) -> None:
        """Тест-кейс: Совместимость пресета и собственных дат WB.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        with patch("app.web.routers.unit_economics.load_wb_calculator_products", return_value=([], [])) as wb:
            fallback = await self.request(
                "/sales/unit-economics-1c", {"data": "1", "period_days": "unsupported"}
            )
            custom = await self.request(
                "/sales/unit-economics-1c",
                {"data": "1", "period_days": "14", "date_from": "2026-10-02", "date_to": "2026-10-03"},
            )
            report = await sales_unit_economics_1c(
                WbEconomicsPageQuery(
                    data="1", period_days="14", date_from="2026-10-02", date_to="2026-10-03"
                ),
                user=self.user,
            )
        self.assertEqual(wb.call_count, 3)
        self.assertEqual(fallback.status_code, 200)
        self.assertEqual(custom.status_code, 200)
        self.assertEqual(report.status_code, 200)
        self.assertEqual(json.loads(report.body), custom.json())
        for response, days, mode, start in (
            (fallback, 7, "preset", "2026-09-27"),
            (custom, 2, "custom", "2026-10-02"),
        ):
            data = response.json()
            self.assertIn("products", data)
            self.assertEqual(
                (data["period_days"], data["period_mode"], data["period_from"], data["period_to"]),
                (days, mode, start, "2026-10-03"),
            )

    # Тест-кейс: Совместимость ошибки неполной пары дат WB.
    # allureid: 14cffe5d-0105-407c-b363-3fd89ef519ab
    async def test_wb_incomplete_date(self) -> None:
        """Тест-кейс: Совместимость ошибки неполной пары дат WB.
        Ожидается ответ по контракту сценария.
        """
        # Given: HTTP-приложение с изолированной базой.
        # When: выполняем запросы с параметрами сценария.
        # Then: проверяем результаты по контракту.
        with patch(
            "app.web.routers.unit_economics.load_wb_calculator_products",
            side_effect=AssertionError("Unexpected read"),
        ):
            response = await self.request(
                "/sales/unit-economics-1c", {"data": "1", "date_from": "2026-10-01"}
            )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"ok": False, "error": "Укажите обе даты периода"})
