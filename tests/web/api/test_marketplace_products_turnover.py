import json
import unittest
from contextlib import AsyncExitStack
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient
from sqlalchemy import insert, select, update

from app.access.auth import SESSION_COOKIE
from app.config import settings
from app.container import ApplicationContainer
from app.core.constants import UI_ECONOMICS, OrderScheme
from app.core.domain import MOSCOW_TIMEZONE
from app.dto.identity import CreateUserCommand
from app.dto.orders import OzonOrderDayState
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.async_resources import AsyncResources
from app.infrastructure.database import database_for_path
from app.infrastructure.economics_coverage_orm import economics_source_days, ozon_order_days
from app.infrastructure.orm import (
    CatalogBarcodeRecord,
    MarketplaceStockRecord,
    OrmBase,
    SalesOrderLineRecord,
    SalesSyncStateRecord,
    SessionRecord,
    StockItemRecord,
    UnitEconomicsYandexDailyMetricRecord,
    UnitEconomicsYandexLoadedDayRecord,
    UserRecord,
    WbFunnelDailyOrderRecord,
)
from app.main import create_app

ROOT = "/api/v2/marketplaces"
MARKETPLACES = {"yandex-market": "YANDEX MARKET", "ozon": "OZON", "wb": "WB"}
MAIN = "https://checkstock.test"
UI = "https://ui.checkstock.test"
YESTERDAY = datetime.now(MOSCOW_TIMEZONE).date() - timedelta(days=1)


class MarketplaceReadFixture:
    async def asyncSetUp(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "marketplaces.sqlite"
        self.async_db = AsyncDatabase(url="", path=path)
        self.enterContext(patch("app.repositories.core.DB_PATH", path))
        for setting, value in (
            ("economics_preview_enabled", True),
            ("ui_origin", UI),
            ("legacy_origin", MAIN),
        ):
            self.addCleanup(object.__setattr__, settings, setting, getattr(settings, setting))
            object.__setattr__(settings, setting, value)

        container = ApplicationContainer(lambda: path)
        self.identity = container.identity
        self.sync_db = database_for_path(path)
        self.addCleanup(self.sync_db.dispose)
        OrmBase.metadata.create_all(self.sync_db.engine)
        user = self.identity.create_user(
            CreateUserCommand(
                full_name="API v2",
                login="marketplace-read",
                password_hash="fixture",
                created_at=datetime.now(UTC),
            )
        )
        self.user_id = user
        self.main_cookie = f"{SESSION_COOKIE}={self.identity.start_session(user).value}"
        self.stores = ("trusthome", "rimili", "gogol")
        self.enterContext(patch("app.access.resources.accessible_stores", side_effect=self.allowed_stores))
        app = create_app(container)
        stack = await self.enterAsyncContext(AsyncExitStack())
        app.state.async_resources = await stack.enter_async_context(AsyncResources(database=self.async_db))
        self.client = await stack.enter_async_context(AsyncClient(transport=ASGITransport(app=app)))

    def allowed_stores(self, user, marketplace):
        return self.stores

    async def request(self, path, *, ui=False, cookie=None, method="GET", **params):
        if cookie is None:
            cookie = self.main_cookie
        prefix = MAIN + UI_ECONOMICS.proxy_prefix if ui else MAIN
        return await self.client.request(
            method,
            prefix + path,
            params=params,
            headers={"Accept": "text/html", "Cookie": cookie, "Origin": UI},
        )

    def assert_response(self, response, status=200):
        self.assertEqual(response.status_code, status, response.text[:300])
        self.assertTrue(response.headers["content-type"].startswith("application/json"))
        self.assertEqual(response.headers.get("cache-control"), "private, no-store")
        body = response.json()
        self.assertIs(body["ok"], status == 200)
        if status != 200:
            self.assertEqual(set(body), {"ok", "error"})
            self.assertTrue(body["error"])
        return body

    async def collection(self, market, resource, **params):
        result = await self.request(f"{ROOT}/{market}/{resource}", **params)
        return self.assert_response(result)["products" if resource == "products" else "turnovers"]

    async def product(self, market, store="trusthome", article="12345678", **fields):
        async with self.async_db.transaction(write=True) as conn:
            return (
                await conn.execute(
                    insert(StockItemRecord)
                    .values(
                        marketplace=MARKETPLACES[market],
                        store_slug=store,
                        article=article,
                        name=fields.pop("name", article),
                        barcode=fields.pop("barcode", ""),
                        **fields,
                    )
                    .returning(StockItemRecord.id)
                )
            ).scalar_one()

    async def order(self, store, day, article, gross, cancelled=0, scheme="fbo"):
        async with self.async_db.transaction(write=True) as conn:
            await conn.execute(
                insert(SalesOrderLineRecord).values(
                    marketplace="OZON",
                    store_slug=store,
                    order_key=f"{day}/{scheme}/{article}",
                    line_key="line",
                    article=article,
                    scheme=scheme,
                    ordered_at=f"{day}T08:30:00+03:00",
                    synced_at=f"{YESTERDAY}T18:00:00+03:00",
                    order_amount=gross,
                    cancelled_amount=cancelled,
                    quantity=2,
                    cancelled_quantity=int(cancelled > 0),
                )
            )

    async def confirm(self, store, *days):
        async with self.async_db.transaction(write=True) as conn:
            await conn.execute(
                economics_source_days.insert(),
                [
                    {
                        "marketplace": "OZON",
                        "source": "orders",
                        "store_slug": store,
                        "day": day.isoformat(),
                        "updated_at": f"{YESTERDAY}T18:00:00+03:00",
                    }
                    for day in days
                ],
            )

    async def daily_facts(self, store, article, day):
        stamp = f"{YESTERDAY}T18:00:00+03:00"
        day_text = day.isoformat()
        async with self.async_db.transaction(write=True) as conn:
            await conn.execute(
                insert(UnitEconomicsYandexDailyMetricRecord).values(
                    store_slug=store,
                    article=article,
                    day=day_text,
                    source="orders",
                    updated_at=stamp,
                    data_json=json.dumps(
                        {
                            "article": article,
                            "day": day_text,
                            "orders_count": 2,
                            "cancel_count": 1,
                            "orders_amount": 100,
                            "cancel_amount": 10,
                        }
                    ),
                )
            )
            await conn.execute(
                insert(UnitEconomicsYandexLoadedDayRecord).values(
                    store_slug=store, day=day_text, source="orders", updated_at=stamp
                )
            )
            await conn.execute(
                insert(WbFunnelDailyOrderRecord).values(
                    store_slug=store,
                    article=article,
                    day=day_text,
                    orders_count=2,
                    cancel_count=1,
                    orders_amount=300,
                    cancel_amount=30,
                    updated_at=stamp,
                    source_version=4,
                )
            )
        await self.order(store, day, article, 200, 20)
        await self.confirm(store, day)


class MarketplaceReadTests(MarketplaceReadFixture, unittest.IsolatedAsyncioTestCase):
    def schema(self, schema, document):
        while "$ref" in schema:
            schema = document["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]]
        return schema

    # Тест-кейс: OpenAPI публикует типы шести GET.
    # allureid: b171bea3-0908-44e3-b917-5cdbb853b77f
    async def test_openapi(self):
        """Тест-кейс: OpenAPI публикует типы шести GET.
        Ожидается ответ согласно контракту API v2.
        """
        # Given: сессия основного хоста.
        # When
        document = (await self.request("/openapi.json")).json()
        # Then
        for market in MARKETPLACES:
            for resource in ("products", "turnover"):
                operation = document["paths"].get(f"{ROOT}/{market}/{resource}", {}).get("get")
                self.assertIsNotNone(operation, (market, resource))
                self.assertIn("API v2", operation["tags"])
                parameters = {parameter["name"]: parameter for parameter in operation["parameters"]}
                self.assertFalse(parameters["store"]["required"])
                expected = {"store"}
                if resource == "turnover":
                    expected.update(("period_days", "date_from", "date_to"))
                    if market == "yandex-market":
                        expected.add("scope")
                self.assertEqual(set(parameters), expected)
                response = self.schema(
                    operation["responses"]["200"]["content"]["application/json"]["schema"], document
                )
                collection = "products" if resource == "products" else "turnovers"
                properties = response["properties"]
                self.assertTrue({"ok", "marketplace", collection} <= properties.keys())
                row = self.schema(properties[collection]["items"], document)["properties"]
                self.assertEqual(row["product_key"]["type"], "string")
                if resource == "products":
                    self.assertTrue(
                        {"store_slug", "article", "name", "barcode", "image_url", "mp_sku", "mp_product_id"}
                        <= row.keys()
                    )
                else:
                    self.assertTrue(
                        {"period_days", "period_from", "period_to", "period_mode", "last_complete_day"}
                        <= properties.keys()
                    )
                    coverage = self.schema(row["turnover_coverage"], document)["properties"]
                    self.assertTrue({"days", "expected_days", "complete"} <= coverage.keys())
                    self.assertEqual(
                        {variant["type"] for variant in row["turnover"]["anyOf"]}, {"number", "null"}
                    )

    # Тест-кейс: Обе штатные сессии получают одинаковые данные.
    # allureid: 341eac0d-59ad-429b-a24c-ee9f8c490562
    async def test_sessions(self):
        """Тест-кейс: Обе штатные сессии получают одинаковые данные.
        Ожидается ответ согласно контракту API v2.
        """
        # Given
        for market in MARKETPLACES:
            await self.product(market)
        await self.daily_facts("trusthome", "12345678", YESTERDAY)
        # When / Then
        for market in MARKETPLACES:
            for resource in ("products", "turnover"):
                path = f"{ROOT}/{market}/{resource}"
                direct = self.assert_response(await self.request(path, store="trusthome"))
                proxy = self.assert_response(await self.request(path, ui=True, store="trusthome"))
                self.assertEqual(direct, proxy)
                self.assertEqual(direct["marketplace"], market)
                collection = "products" if resource == "products" else "turnovers"
                self.assertEqual([row["store_slug"] for row in direct[collection]], ["trusthome"])
                if resource == "turnover":
                    self.assertIsNotNone(direct[collection][0]["turnover"])

    # Тест-кейс: Запросы с отсутствующей или чужой cookie отклоняются.
    # allureid: 761866eb-42a7-4531-9499-ee3d7f37a981
    async def test_requires_correct_session(self):
        """Тест-кейс: Запросы с отсутствующей или чужой cookie отклоняются.
        Ожидается ответ согласно контракту API v2.
        """
        # Given
        for market in MARKETPLACES:
            await self.product(market)
        disabled = self.identity.create_user(
            CreateUserCommand(
                full_name="Отключённый пользователь",
                login="disabled-fixture",
                password_hash="fixture",
                created_at=datetime.now(UTC),
            )
        )
        expired = self.identity.start_session(self.user_id).value
        inactive = self.identity.start_session(disabled).value
        retired = self.main_cookie.replace(SESSION_COOKIE, "__Host-paketa_ui_session", 1)
        async with self.async_db.transaction(write=True) as conn:
            await conn.execute(
                update(SessionRecord)
                .where(SessionRecord.token == expired)
                .values(expires_at="2000-01-01T00:00:00+00:00")
            )
            await conn.execute(update(UserRecord).where(UserRecord.id == disabled.root).values(is_active=0))
        # When / Then
        for market in MARKETPLACES:
            for resource in ("products", "turnover"):
                path = f"{ROOT}/{market}/{resource}"
                for ui in (False, True):
                    for cookie in (
                        "",
                        retired,
                        f"{SESSION_COOKIE}={expired}",
                        f"{SESSION_COOKIE}={inactive}",
                    ):
                        reply = await self.request(path, ui=ui, cookie=cookie)
                        self.assert_response(reply, 401)
                        self.assertNotIn("location", reply.headers)

    # Тест-кейс: Доступ ограничен разрешёнными кабинетами.
    # allureid: f1465feb-2216-4546-bedc-7604bf1662cf
    async def test_store_scope(self):
        """Тест-кейс: Доступ ограничен разрешёнными кабинетами.
        Ожидается ответ согласно контракту API v2.
        """
        # Given
        for market in MARKETPLACES:
            for store in ("trusthome", "rimili", "tris"):
                await self.product(market, store, name=store)
        # When / Then
        for market in MARKETPLACES:
            for resource in ("products", "turnover"):
                path = f"{ROOT}/{market}/{resource}"
                self.assertCountEqual(
                    [row["store_slug"] for row in await self.collection(market, resource)],
                    ["trusthome", "rimili"],
                )
                self.assertEqual(
                    [row["store_slug"] for row in await self.collection(market, resource, store="rimili")],
                    ["rimili"],
                )
                for ui in (False, True):
                    self.assert_response(await self.request(path, ui=ui, store="tris"), 403)

    # Тест-кейс: Пустой доступный кабинет даёт пустые коллекции.
    # allureid: 51ed5856-3c40-4604-a683-3f19c4e6ccd8
    async def test_empty_store(self):
        """Тест-кейс: Пустой доступный кабинет даёт пустые коллекции.
        Ожидается ответ согласно контракту API v2.
        """
        # Given: кабинет gogol доступен и в нём нет карточек.
        # When / Then
        for market in MARKETPLACES:
            for resource in ("products", "turnover"):
                self.assertEqual(await self.collection(market, resource, store="gogol"), [])

    # Тест-кейс: Ozon учитывает доступ preview.
    # allureid: 14c3d7b9-aff9-43ae-96c6-b689783d97cd
    async def test_ozon_preview(self):
        """Тест-кейс: Ozon учитывает доступ preview.
        Ожидается ответ согласно контракту API v2.
        """
        # Given
        await self.product("ozon")
        # When / Then
        for enabled in (False, True):
            object.__setattr__(settings, "economics_preview_enabled", enabled)
            for ui in (False, True):
                for resource in ("products", "turnover"):
                    reply = await self.request(f"{ROOT}/ozon/{resource}", ui=ui)
                    self.assert_response(reply, 200 if enabled else 404)

    # Тест-кейс: React-прокси пропускает конкретные пути GET.
    # allureid: c2adec57-5c08-4fd7-84e2-743d2cf6169a
    async def test_get_only_proxy(self):
        """Тест-кейс: React-прокси пропускает конкретные пути GET.
        Ожидается ответ согласно контракту API v2.
        """
        # Given: действующая React-сессия.
        # When / Then
        for market in MARKETPLACES:
            for resource in ("products", "turnover"):
                path = f"{ROOT}/{market}/{resource}"
                self.assert_response(await self.request(path, ui=True))
                rejected = [await self.request(path + suffix, ui=True) for suffix in ("/", "-extra")]
                rejected.extend(
                    [
                        await self.request(path, ui=True, method=method)
                        for method in ("HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")
                    ]
                )
                rejected.append(
                    await self.client.get(
                        UI + UI_ECONOMICS.proxy_prefix + path,
                        headers={"Origin": UI, "Cookie": self.main_cookie},
                    )
                )
                for response in rejected:
                    self.assertEqual(response.status_code, 404)
                    self.assertEqual(response.headers.get("cache-control"), "no-store")
                    self.assertNotIn("location", response.headers)

    # Тест-кейс: Каталог Ozon сохраняет полный артикул и первичный баркод.
    # allureid: 742a6e66-03cb-4f19-9523-2ff477f48bef
    async def test_ozon_catalog(self):
        """Тест-кейс: Каталог Ozon сохраняет полный артикул и первичный баркод.
        Ожидается ответ согласно контракту API v2.
        """
        # Given
        article = "A  mix/1"
        product_id = await self.product(
            "ozon", article=article, barcode="4600000000001", mp_sku="7001", mp_product_id="8001"
        )
        await self.product("ozon", "rimili", article)
        await self.product("ozon", article="SYS", is_service=1)
        await self.product("ozon", article="Quiet")
        async with self.async_db.transaction(write=True) as conn:
            await conn.execute(
                insert(CatalogBarcodeRecord).values(stock_item_id=product_id, barcode="4600000000002")
            )
        # When
        rows = {(row["store_slug"], row["article"]): row for row in await self.collection("ozon", "products")}
        # Then
        self.assertEqual(rows.keys(), {("trusthome", article), ("rimili", article), ("trusthome", "Quiet")})
        self.assertEqual(rows["trusthome", article]["product_key"], article)
        self.assertEqual(rows["trusthome", article]["barcode"], "4600000000001")
        self.assertEqual(rows["trusthome", article]["mp_sku"], "7001")
        self.assertEqual(rows["trusthome", article]["mp_product_id"], "8001")
        self.assertIsNone(rows["rimili", article]["barcode"])
        self.assertIsNone(rows["rimili", article]["image_url"])

    # Тест-кейс: Пресеты заканчиваются вчера по Москве.
    # allureid: 29b197fa-c6af-4a14-9ed3-abda10363910
    async def test_presets(self):
        """Тест-кейс: Пресеты заканчиваются вчера по Москве.
        Ожидается ответ согласно контракту API v2.
        """
        # Given
        midnight = datetime.combine(
            YESTERDAY + timedelta(days=1), datetime.min.time(), tzinfo=MOSCOW_TIMEZONE
        ) + timedelta(minutes=30)
        clock = self.enterContext(patch("app.web.routers.marketplace_read.datetime"))
        clock.now.side_effect = lambda zone: midnight.astimezone(zone)
        # When / Then
        for market in MARKETPLACES:
            for requested, days in (
                ({}, 7),
                ({"period_days": 14}, 14),
                ({"period_days": 30}, 30),
                ({"period_days": 90}, 7),
            ):
                reply = await self.request(f"{ROOT}/{market}/turnover", **requested)
                data = self.assert_response(reply)
                self.assertEqual(data["period_mode"], "preset")
                self.assertEqual(data["period_days"], days)
                self.assertEqual(data["last_complete_day"], YESTERDAY.isoformat())
                self.assertEqual(data["period_to"], YESTERDAY.isoformat())
                self.assertEqual(data["period_from"], (YESTERDAY - timedelta(days=days - 1)).isoformat())

    # Тест-кейс: Явный диапазон имеет приоритет над пресетом.
    # allureid: a92d7ef6-3b7f-49d5-bfca-9282832c0451
    async def test_custom_dates(self):
        """Тест-кейс: Явный диапазон имеет приоритет над пресетом.
        Ожидается ответ согласно контракту API v2.
        """
        # Given
        day = YESTERDAY.isoformat()
        # When / Then
        for market in MARKETPLACES:
            reply = await self.request(
                f"{ROOT}/{market}/turnover", date_from=day, date_to=day, period_days=30
            )
            data = self.assert_response(reply)
            self.assertEqual(
                (data["period_mode"], data["period_days"], data["period_from"], data["period_to"]),
                ("custom", 1, day, day),
            )

    # Тест-кейс: Недостающая граница даёт HTTP 400.
    # allureid: a671db90-5ddb-4fb8-a86f-058745c34c33
    async def test_requires_both_dates(self):
        """Тест-кейс: Недостающая граница даёт HTTP 400.
        Ожидается ответ согласно контракту API v2.
        """
        # Given
        day = YESTERDAY.isoformat()
        # When / Then
        for market in MARKETPLACES:
            for param in ("date_from", "date_to"):
                self.assert_response(await self.request(f"{ROOT}/{market}/turnover", **{param: day}), 400)

    # Тест-кейс: Неверный формат даты даёт HTTP 400.
    # allureid: 12679ce5-829e-4198-a9a0-154d5acbea98
    async def test_invalid_date_format(self):
        """Тест-кейс: Неверный формат даты даёт HTTP 400.
        Ожидается ответ согласно контракту API v2.
        """
        # Given
        day = YESTERDAY.isoformat()
        # When / Then
        for market in MARKETPLACES:
            self.assert_response(
                await self.request(f"{ROOT}/{market}/turnover", date_from="20261001", date_to=day), 400
            )

    # Тест-кейс: Обратный диапазон даёт HTTP 400.
    # allureid: 16496f36-87cc-4034-92a5-e8c6aba81a3e
    async def test_reversed_range(self):
        """Тест-кейс: Обратный диапазон даёт HTTP 400.
        Ожидается ответ согласно контракту API v2.
        """
        # Given
        previous = YESTERDAY - timedelta(days=1)
        # When / Then
        for market in MARKETPLACES:
            self.assert_response(
                await self.request(f"{ROOT}/{market}/turnover", date_from=YESTERDAY, date_to=previous), 400
            )

    # Тест-кейс: Период с незавершённым днём даёт HTTP 400.
    # allureid: 72e55fdd-02c8-42d6-aec6-8dd27993fef5
    async def test_today_rejected(self):
        """Тест-кейс: Период с незавершённым днём даёт HTTP 400.
        Ожидается ответ согласно контракту API v2.
        """
        # Given
        today = YESTERDAY + timedelta(days=1)
        # When / Then
        for market in MARKETPLACES:
            self.assert_response(
                await self.request(f"{ROOT}/{market}/turnover", date_from=YESTERDAY, date_to=today), 400
            )

    # Тест-кейс: Разрешены 366 включительных дней.
    # allureid: 2ab9f2e0-24bd-4999-8278-619ccefd7834
    async def test_longest_range(self):
        """Тест-кейс: Разрешены 366 включительных дней.
        Ожидается ответ согласно контракту API v2.
        """
        # Given
        last_allowed = YESTERDAY - timedelta(days=365)
        # When / Then
        for market in MARKETPLACES:
            path = f"{ROOT}/{market}/turnover"
            accepted = self.assert_response(
                await self.request(path, date_from=last_allowed, date_to=YESTERDAY)
            )
            self.assertEqual(accepted["period_days"], 366)
            self.assert_response(
                await self.request(path, date_from=last_allowed - timedelta(days=1), date_to=YESTERDAY), 400
            )

    # Тест-кейс: ТО Ozon объединяет FBO и FBS и отражает частичные дни.
    # allureid: 24bad27c-c614-4718-90e4-a836236603c5
    async def test_ozon_amounts(self):
        """Тест-кейс: ТО Ozon объединяет FBO и FBS и отражает частичные дни.
        Ожидается ответ согласно контракту API v2.
        """
        # Given
        first, second = YESTERDAY - timedelta(days=2), YESTERDAY - timedelta(days=1)
        article = "A  mix/1"
        for store in ("trusthome", "rimili"):
            await self.product("ozon", store, article)
        await self.confirm("trusthome", first)
        await self.confirm("rimili", first, second, YESTERDAY)
        await self.order("trusthome", first, article, 120.50, 20.25)
        await self.order("trusthome", first, article, 65.25, 5.10, "fbs")
        await self.order("trusthome", second, article, 81.30, 6.10)
        await self.order("trusthome", YESTERDAY + timedelta(days=1), article, 900)
        await self.order("trusthome", first, "ONLY-ORDER", 500)
        await self.order("rimili", first, article, 80, 5, "fbs")
        # When
        rows = {
            row["store_slug"]: row
            for row in await self.collection("ozon", "turnover", date_from=first, date_to=YESTERDAY)
        }
        # Then
        self.assertEqual(rows.keys(), {"trusthome", "rimili"})
        self.assertEqual(rows["trusthome"]["turnover"], 235.60)
        self.assertEqual(rows["trusthome"]["product_key"], article)
        self.assertEqual(rows["trusthome"]["turnover_coverage"]["partial_dates"], [second.isoformat()])
        self.assertEqual(rows["trusthome"]["turnover_coverage"]["missing_dates"], [YESTERDAY.isoformat()])
        self.assertEqual(rows["rimili"]["turnover"], 75)
        self.assertTrue(rows["rimili"]["turnover_coverage"]["complete"])

    # Тест-кейс: ТО Ozon различает ноль, пропуск и устаревшие факты.
    # allureid: 31700b3f-35a0-49a9-9a64-f3b6bf1283e2
    async def test_ozon_coverage(self):
        """Тест-кейс: ТО Ozon различает ноль, пропуск и устаревшие факты.
        Ожидается ответ согласно контракту API v2.
        """
        # Given
        self.stores = ("trusthome", "rimili", "gogol", "tris")
        for store in self.stores:
            await self.product("ozon", store, "A")
        await self.confirm("trusthome", YESTERDAY)
        await self.confirm("rimili", YESTERDAY)
        await self.order("rimili", YESTERDAY, "A", 140, 40)
        async with self.async_db.transaction(write=True) as conn:
            for scheme in (OrderScheme.FBO, OrderScheme.FBS):
                state = OzonOrderDayState(
                    store_slug="tris",
                    scheme=scheme,
                    day=YESTERDAY,
                    listed=True,
                    finalized=True,
                    ok=True,
                    attempted_at=datetime.now(UTC),
                )
                await conn.execute(
                    ozon_order_days.insert().values(
                        store_slug="tris",
                        scheme=scheme,
                        day=YESTERDAY.isoformat(),
                        payload=state.model_dump_json(),
                    )
                )
            await conn.execute(
                insert(SalesSyncStateRecord).values(
                    store_slug="rimili", marketplace="OZON", last_attempt_at=YESTERDAY.isoformat(), ok=0
                )
            )
        # When
        rows = {
            row["store_slug"]: row
            for row in await self.collection("ozon", "turnover", date_from=YESTERDAY, date_to=YESTERDAY)
        }
        # Then
        self.assertEqual(rows["trusthome"]["turnover"], 0)
        self.assertTrue(rows["trusthome"]["turnover_coverage"]["complete"])
        self.assertEqual(rows["tris"]["turnover"], 0)
        self.assertTrue(rows["tris"]["turnover_coverage"]["complete"])
        self.assertIsNone(rows["gogol"]["turnover"])
        self.assertEqual(rows["gogol"]["turnover_coverage"]["missing_dates"], [YESTERDAY.isoformat()])
        self.assertEqual(rows["rimili"]["turnover"], 100)
        self.assertTrue(rows["rimili"]["turnover_coverage"]["stale"])
        self.assertFalse(rows["rimili"]["turnover_coverage"]["complete"])

    # Тест-кейс: ТО читает факты без вызова тяжёлых сервисов и изменения данных.
    # allureid: b621e833-86d2-45f7-9ae7-ebc86f79e139
    async def test_turnover_does_not_run_calculation_or_mutate_facts(self):
        """Тест-кейс: Общие маршруты используют сохранённые факты.
        Ожидаются суммы за вычетом отмен и сохранение фактов и маркеров.
        """
        # Given
        article = "12345678"
        for market in MARKETPLACES:
            await self.product(market, article=article)
        await self.daily_facts("trusthome", article, YESTERDAY)

        async def snapshot():
            async with self.async_db.transaction() as conn:
                return [
                    (await conn.execute(select(table))).all()
                    for table in (
                        StockItemRecord,
                        UnitEconomicsYandexDailyMetricRecord,
                        UnitEconomicsYandexLoadedDayRecord,
                        SalesOrderLineRecord,
                        WbFunnelDailyOrderRecord,
                        economics_source_days,
                    )
                ]

        before = await snapshot()
        forbidden = AssertionError("Full calculations and external API are outside the read contract")
        # When
        with (
            patch("app.economics.yandex.calculations._load_products", side_effect=forbidden),
            patch("app.web.routers.unit_economics.load_wb_calculator_products", side_effect=forbidden),
            patch(
                "app.infrastructure.ozon_economics_repository.OzonEconomicsRepository.metrics",
                side_effect=forbidden,
            ),
            patch("app.ozon.async_api.AsyncSellerApi", side_effect=forbidden),
        ):
            selection = {"date_from": YESTERDAY, "date_to": YESTERDAY}
            values = {
                market: await self.collection(market, "turnover", **selection) for market in MARKETPLACES
            }
            scoped = await self.collection("yandex-market", "turnover", scope="unit_economics", **selection)
        # Then
        self.assertEqual([rows[0]["turnover"] for rows in values.values()], [90, 180, 270])
        self.assertEqual(scoped, values["yandex-market"])
        self.assertEqual(await snapshot(), before)

    # Тест-кейс: Действующие чтения доступны вместе с общими маршрутами.
    # allureid: 051e272c-ef4c-4229-b4c3-a8c091bb026b
    async def test_existing_read_routes(self):
        """Тест-кейс: Сохранение старых каталогов, остатков и расчётов.
        Ожидаются действующие формы пакетных и адресных ответов.
        """
        # Given
        article = "12345678"
        quiet = "A  quiet/1"
        for market in MARKETPLACES:
            await self.product(market, article=article)
        await self.product("yandex-market", article=quiet)
        await self.daily_facts("trusthome", article, YESTERDAY)
        async with self.async_db.transaction(write=True) as conn:
            for market in MARKETPLACES.values():
                await conn.execute(
                    insert(MarketplaceStockRecord).values(
                        store_slug="trusthome",
                        marketplace=market,
                        article=article,
                        scheme="fbo",
                        quantity=5,
                    )
                )
        ym_base = "/api/v2/sales/unit-economics-1c/yandex-market"
        ozon_base = "/api/unit-economics-1c/ozon"
        period = {"date_from": YESTERDAY, "date_to": YESTERDAY}
        # When
        ym_products = self.assert_response(await self.request(ym_base, store="trusthome"))["products"]
        ym_stock = self.assert_response(await self.request(ym_base + "/stock", store="trusthome"))["stock"]
        ym_calculations = self.assert_response(
            await self.request(ym_base + "/calculations", store="trusthome", **period)
        )["calculations"]
        ym_quiet = self.assert_response(
            await self.request(ym_base + "/calculations", store="trusthome", article=quiet, **period)
        )["calculations"]
        ym_missing = await self.request(
            ym_base + "/calculations", store="trusthome", article="missing", **period
        )
        ozon_catalog = [
            await self.request(ozon_base + "/catalog", stock=mode) for mode in ("working", "in_stock")
        ]
        ozon_metrics = await self.request(ozon_base + "/metrics", store="trusthome", **period)
        wb_bulk = await self.request("/sales/unit-economics-1c", data=1, **period)
        wb_detail = await self.request(
            "/sales/unit-economics-1c", data=1, store="trusthome", article=article, **period
        )
        # Then
        self.assertEqual({row["article"] for row in ym_products}, {article, quiet})
        self.assertIn(article, {row["article"] for row in ym_stock})
        self.assertEqual([row["article"] for row in ym_calculations], [article])
        self.assertIn("ym_economics", ym_quiet[0])
        self.assert_response(ym_missing, 404)
        for response in (*ozon_catalog, ozon_metrics, wb_bulk, wb_detail):
            self.assertEqual(response.status_code, 200, response.text[:300])
        self.assertTrue(
            all(
                any(row["article"] == article for row in response.json()["products"])
                for response in ozon_catalog
            )
        )
        self.assertEqual(wb_bulk.json()["period_days"], 1)
        self.assertEqual(wb_detail.json()["product"]["article"], article)
