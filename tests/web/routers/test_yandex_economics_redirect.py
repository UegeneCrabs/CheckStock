import unittest
from contextlib import AsyncExitStack
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import ClassVar
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient, Response
from pydantic import SecretStr
from sqlalchemy import delete, insert
from sqlalchemy.exc import OperationalError

from app.access.auth import SESSION_COOKIE
from app.access.security import Pbkdf2PasswordService
from app.config import MIN_PBKDF2_ITERATIONS, settings
from app.container import ApplicationContainer
from app.core.constants import UI_ECONOMICS
from app.core.domain import MOSCOW_TIMEZONE
from app.core.feature_toggles import FEATURE_TOGGLES
from app.dto.identity import CreateUserCommand, PasswordHashRequest
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.async_resources import AsyncResources
from app.infrastructure.database import database_for_path
from app.infrastructure.feature_toggles_orm import FeatureToggleAssignmentRecord
from app.infrastructure.feature_toggles_repository import SqlAlchemyFeatureToggleRepository
from app.infrastructure.orm import MarketplaceStockRecord, OrmBase, StockItemRecord
from app.main import create_app
from app.repositories import unit_economics_yandex, yandex_economics
from app.yandex import economics_history, economics_shared

UI_ORIGIN = "https://ui.checkstock.test"
MAIN_ORIGIN = "https://checkstock.test"
PAGE = "/sales/unit-economics-1c/yandex-market"
API = "/api/unit-economics-1c/yandex-market"
QUERY = "period_days=14&date_from=2026-10-01&date_to=2026-10-03&tag=a%2Bb&tag=&tag=c"
TARGET = f"{PAGE}?{QUERY}"
FLAG = "redirect_yandex_economics_to_react"
FLAG_NAME = "Юнит-экономика Яндекс Маркета в React"
OZON_FLAG = "redirect_ozon_economics_to_react"
OZON_PAGE = "/sales/unit-economics-1c/ozon"
STORE = "rimili"
HIDDEN_STORE = "tris"
ARTICLE = "SKU"
HIDDEN_ARTICLE = "HIDDEN-SKU"
ADMIN_ID = 1
USER_A = 2
USER_B = 3
TODAY = datetime(2026, 10, 4, 12, tzinfo=MOSCOW_TIMEZONE)
ROUTER = "app.web.routers.unit_economics"
HTML_TITLE = "<title>CheckStock — Юнит-экономика 1С — Яндекс Маркет</title>"


class YandexEconomicsRedirectTests(unittest.IsolatedAsyncioTestCase):
    password_hash: ClassVar[str]

    @classmethod
    def setUpClass(cls) -> None:
        request = PasswordHashRequest(password=SecretStr("local-yandex-toggle-test"))
        cls.password_hash = Pbkdf2PasswordService(MIN_PBKDF2_ITERATIONS).hash(request).root

    async def asyncSetUp(self) -> None:
        path = Path(self.enterContext(TemporaryDirectory())) / "yandex-toggle.sqlite3"
        self.enterContext(patch("app.repositories.core.DB_PATH", path))
        for key, value in (("ui_origin", UI_ORIGIN), ("legacy_origin", MAIN_ORIGIN)):
            self.addCleanup(object.__setattr__, settings, key, getattr(settings, key))
            object.__setattr__(settings, key, value)
        date_mock = self.enterContext(patch(f"{ROUTER}.datetime", wraps=datetime))
        date_mock.now.return_value = TODAY
        self.database = database_for_path(path)
        self.addCleanup(self.database.dispose)
        OrmBase.metadata.create_all(self.database.engine)
        container = ApplicationContainer(lambda: path)
        self.identity = container.identity
        self.tokens = {}
        for expected_id, login in ((ADMIN_ID, "admin"), (USER_A, "a"), (USER_B, "b")):
            user_id = self.identity.create_user(
                CreateUserCommand(
                    full_name=login,
                    login=login,
                    password_hash=self.password_hash,
                    created_at=datetime.now(UTC),
                )
            )
            self.assertEqual(user_id.root, expected_id)
            self.tokens[expected_id] = self.identity.start_session(user_id).value

        with self.database.engine.begin() as connection:
            connection.execute(insert(FeatureToggleAssignmentRecord).values(feature_key=FLAG, user_id=USER_A))
            for store, article in ((STORE, ARTICLE), (HIDDEN_STORE, HIDDEN_ARTICLE)):
                product = {"store_slug": store, "marketplace": "YANDEX MARKET", "article": article}
                connection.execute(insert(StockItemRecord).values(**product, barcode="", name=article))
                connection.execute(insert(MarketplaceStockRecord).values(**product, scheme="fbo", quantity=5))

        resources = await self.enterAsyncContext(AsyncExitStack())
        app = create_app(container)
        app.state.async_resources = await resources.enter_async_context(
            AsyncResources(database=AsyncDatabase(url="", path=path))
        )
        self.client = await resources.enter_async_context(
            AsyncClient(transport=ASGITransport(app=app), follow_redirects=False)
        )

    async def _legacy(
        self,
        path: str,
        user_id: int | None = USER_A,
        *,
        payload: dict[str, object] | None = None,
        accept: str = "*/*",
    ) -> Response:
        headers = {"Accept": accept}
        if user_id is not None:
            headers["Cookie"] = f"{SESSION_COOKIE}={self.tokens[user_id]}"
        return await self.client.request(
            "GET" if payload is None else "POST", MAIN_ORIGIN + path, headers=headers, json=payload
        )

    async def _ui(self, path: str, user_id: int, *, payload: dict[str, object] | None = None) -> Response:
        return await self.client.request(
            "GET" if payload is None else "PUT",
            MAIN_ORIGIN + UI_ECONOMICS.proxy_prefix + path,
            headers={"Cookie": f"{SESSION_COOKIE}={self.tokens[user_id]}", "Origin": UI_ORIGIN},
            json=payload,
        )

    def assert_html(self, response: Response, marker: str = HTML_TITLE) -> None:
        self.assertEqual(response.status_code, 200, response.text[:300])
        self.assertTrue(response.headers["content-type"].startswith("text/html"))
        self.assertNotIn("location", response.headers)
        self.assertIn(marker, response.text)

    def assert_json(self, response: Response, status: int = 200) -> dict:
        self.assertEqual(response.status_code, status, response.text[:300])
        self.assertTrue(response.headers["content-type"].startswith("application/json"))
        self.assertNotIn("location", response.headers)
        return response.json()

    def assert_redirect(self, response: Response, target: str) -> None:
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["location"], UI_ORIGIN + target)
        self.assertEqual(response.headers["cache-control"], "private, no-store")

    # Тест-кейс: Каталог содержит отдельную фичу Яндекс Маркета.
    # allureid: cdb9368a-5c1f-471d-9969-98f456b31191
    async def test_default_flag_is_registered_and_disabled(self) -> None:
        """Тест-кейс: Чтение каталога и персональных флагов.

        Ожидается одна запись для Яндекс Маркета и false без назначения.
        """
        # Given
        admin_path = FEATURE_TOGGLES.admin_path
        personal_path = FEATURE_TOGGLES.personal_path
        with self.database.engine.begin() as connection:
            connection.execute(
                delete(FeatureToggleAssignmentRecord).where(FeatureToggleAssignmentRecord.feature_key == FLAG)
            )

        # When
        catalog = self.assert_json(await self._ui(admin_path, ADMIN_ID))
        admin_flags = self.assert_json(await self._ui(personal_path, ADMIN_ID))
        b_flags = self.assert_json(await self._ui(personal_path, USER_B))

        # Then
        entries = [item for item in catalog["toggles"] if item["key"] == FLAG]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["name"], FLAG_NAME)
        self.assertEqual(entries[0]["enabled_user_ids"], [])
        for flags in (admin_flags, b_flags):
            self.assertIn({"key": FLAG, "enabled": False}, flags["toggles"])

    # Тест-кейс: HTML-переход сохраняет исходную строку запроса.
    # allureid: eb1bf48a-52cb-4ad1-a628-b2d8d1ae2881
    async def test_redirect_preserves_raw_query(self) -> None:
        """Тест-кейс: Назначенный A открывает Яндекс Маркет с периодом.

        Ожидается 302 на настроенный React-origin с исходным query и запретом кеширования.
        """
        # Given
        target = TARGET

        # When
        response = await self._legacy(target)

        # Then
        self.assert_redirect(response, target)

    # Тест-кейс: Назначение A не меняет версию страницы у B.
    # allureid: 2e259e8f-a82f-4590-b8a6-d7b28dccb985
    async def test_unassigned_user_receives_legacy_html(self) -> None:
        """Тест-кейс: Пользователь B без назначения открывает тот же адрес.

        Ожидается HTML FastAPI для Яндекс Маркета.
        """
        # Given
        target = TARGET

        # When
        assigned = await self._legacy(target)
        response = await self._legacy(target, USER_B)

        # Then
        self.assert_html(response)
        self.assertIn(f'"productsEndpoint": "{PAGE}?data=1"', response.text)
        self.assert_redirect(assigned, target)

    # Тест-кейс: Отсутствие React-origin оставляет страницу FastAPI доступной.
    # allureid: f2337c61-aedd-43da-ba6a-0f684e87d6a6
    async def test_no_react_origin_uses_legacy(self) -> None:
        """Тест-кейс: У A есть назначение, а React-origin отсутствует.

        Ожидается HTML FastAPI для Яндекс Маркета.
        """
        # Given
        object.__setattr__(settings, "ui_origin", None)

        # When
        response = await self._legacy(TARGET)

        # Then
        self.assert_html(response)

    # Тест-кейс: Ошибка хранилища флагов оставляет страницу FastAPI доступной.
    # allureid: 345dd4d2-7b47-4c24-807f-43f172c65352
    async def test_assignment_read_failure_uses_legacy(self) -> None:
        """Тест-кейс: Назначенный A открывает страницу при ошибке чтения флагов.

        Ожидается HTML FastAPI для Яндекс Маркета.
        """
        # Given
        failure = OperationalError(None, None, OSError("test feature storage unavailable"))
        reader = self.enterContext(
            patch.object(SqlAlchemyFeatureToggleRepository, "enabled_keys", side_effect=failure)
        )

        # When
        response = await self._legacy(TARGET)

        # Then
        self.assert_html(response)
        reader.assert_awaited_once_with(USER_A)

    # Тест-кейс: ui=legacy выбирает шаблон и сохраняет период.
    # allureid: 22f0f41a-0a32-4a49-ab57-88893dd2b5dd
    async def test_explicit_legacy_uses_requested_period(self) -> None:
        """Тест-кейс: Назначенный A открывает Яндекс Маркет с ui=legacy.

        Ожидается HTML FastAPI с границами указанного периода.
        """
        # Given
        target = TARGET + "&ui=legacy"

        # When
        response = await self._legacy(target)

        # Then
        self.assert_html(response)
        self.assertIn('"periodMode": "custom"', response.text)
        self.assertIn('"periodFrom": "2026-10-01"', response.text)
        self.assertIn('"periodTo": "2026-10-03"', response.text)

    # Тест-кейс: FastAPI проверяет сессию перед выбором версии страницы.
    # allureid: ca925257-6768-4d68-9d98-90f6a53a9d00
    async def test_without_legacy_session_redirects_to_login(self) -> None:
        """Тест-кейс: Запрос HTML без действующей FastAPI-cookie.

        Ожидается штатный 303 на /login.
        """
        # Given
        target = TARGET

        # When
        response = await self._legacy(target, None, accept="text/html")

        # Then
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/login")

    # Тест-кейс: JSON-список не проверяет флаг, включая запрос с ui=legacy.
    # allureid: 4875e568-b391-44db-8a4b-d0c4221a330e
    async def test_json_list_bypasses_flag_read(self) -> None:
        """Тест-кейс: Назначенный A читает JSON с пользовательским периодом.

        Ожидается одинаковый список доступных товаров с ui=legacy и без него.
        """
        # Given
        self.enterContext(patch(f"{ROUTER}.accessible_stores", return_value=(STORE,)))
        reader = self.enterContext(
            patch.object(
                SqlAlchemyFeatureToggleRepository,
                "enabled_keys",
                side_effect=OSError("test storage unavailable"),
            )
        )
        target = f"{PAGE}?data=1&{QUERY}"

        # When
        normal = self.assert_json(await self._legacy(target))
        legacy = self.assert_json(await self._legacy(target + "&ui=legacy"))

        # Then
        self.assertEqual(normal, legacy)
        self.assertTrue(normal["ok"])
        self.assertEqual(
            [(item["store_slug"], item["article"]) for item in normal["products"]], [(STORE, ARTICLE)]
        )
        self.assertEqual(normal["period_mode"], "custom")
        self.assertEqual(normal["period_days"], 3)
        self.assertEqual(normal["period_from"], "2026-10-01")
        self.assertEqual(normal["period_to"], "2026-10-03")
        self.assertEqual(normal["last_complete_day"], "2026-10-03")
        reader.assert_not_awaited()

    # Тест-кейс: JSON возвращает товар из доступного кабинета.
    # allureid: 0a8af9ce-ec72-4e78-b56b-e73c5848015b
    async def test_json_detail_returns_requested_product(self) -> None:
        """Тест-кейс: Назначенный A запрашивает доступный SKU.

        Ожидается JSON с товаром из запрошенного кабинета.
        """
        # Given
        target = f"{PAGE}?data=1&store={STORE}&article={ARTICLE}&period_days=14"

        # When
        data = self.assert_json(await self._legacy(target))

        # Then
        self.assertTrue(data["ok"])
        self.assertEqual(data["product"]["store_slug"], STORE)
        self.assertEqual(data["product"]["article"], ARTICLE)

    # Тест-кейс: JSON сохраняет ошибку неполного диапазона.
    # allureid: 6313a806-da7b-4604-8d08-53de0c577d24
    async def test_json_rejects_incomplete_period(self) -> None:
        """Тест-кейс: Назначенный A передаёт только начало периода.

        Ожидается 400 с ошибкой о необходимости обеих дат.
        """
        # Given
        target = f"{PAGE}?data=1&date_from=2026-10-01"

        # When
        data = self.assert_json(await self._legacy(target), 400)

        # Then
        self.assertEqual(data, {"ok": False, "error": "Укажите обе даты периода"})

    # Тест-кейс: JSON запрещает доступ к товару другого кабинета.
    # allureid: 4709a1f2-3241-41dc-b81d-0a16cdce26c2
    async def test_json_rejects_inaccessible_store(self) -> None:
        """Тест-кейс: Назначенный A запрашивает SKU чужого кабинета.

        Ожидается 403 с ошибкой доступа к магазину.
        """
        # Given
        self.enterContext(patch(f"{ROUTER}.accessible_stores", return_value=(STORE,)))
        target = f"{PAGE}?data=1&store={HIDDEN_STORE}&article={HIDDEN_ARTICLE}&period_days=14"

        # When
        data = self.assert_json(await self._legacy(target), 403)

        # Then
        self.assertEqual(data, {"ok": False, "error": "Нет доступа к магазину"})

    # Тест-кейс: JSON сохраняет ошибку отсутствующего товара.
    # allureid: 6251fe10-2aa5-441a-b433-c350bacd4e5a
    async def test_json_missing_article_returns_not_found(self) -> None:
        """Тест-кейс: Назначенный A запрашивает неизвестный SKU в доступном кабинете.

        Ожидается 404 с ошибкой отсутствия товара.
        """
        # Given
        target = f"{PAGE}?data=1&store={STORE}&article=MISSING-SKU&period_days=14"

        # When
        data = self.assert_json(await self._legacy(target), 404)

        # Then
        self.assertEqual(data, {"ok": False, "error": "Товар не найден"})

    # Тест-кейс: Рекламный отчёт сохраняет своё представление.
    # allureid: f3966bd0-d9cb-4cea-9ea1-15955c9ae82e
    async def test_advertising_report_stays_on_legacy(self) -> None:
        """Тест-кейс: Назначенный A открывает рекламный отчёт Яндекс Маркета.

        Ожидается HTML рекламного отчёта.
        """
        # Given
        target = PAGE + "/reports/advertising"

        # When
        response = await self._legacy(target)

        # Then
        self.assert_html(response, "<title>CheckStock — Рекламный отчёт · Яндекс Маркет</title>")

    # Тест-кейс: Отчёт о юниточной прибыли сохраняет своё представление.
    # allureid: 867cd8e5-7e47-44ad-a217-e1a3f2833e44
    async def test_unit_profit_report_stays_on_legacy(self) -> None:
        """Тест-кейс: Назначенный A открывает отчёт о юниточной прибыли.

        Ожидается HTML отчёта о юниточной прибыли.
        """
        # Given
        target = PAGE + "/reports/unit-profit"

        # When
        response = await self._legacy(target)

        # Then
        self.assert_html(response, "<title>CheckStock — Юниточная прибыль")

    # Тест-кейс: Отчёт о целевой цене сохраняет своё представление.
    # allureid: 071ddcb1-b7d1-46e9-97e8-905ea85e090d
    async def test_target_price_report_stays_on_legacy(self) -> None:
        """Тест-кейс: Назначенный A открывает отчёт о целевой цене Яндекс Маркета.

        Ожидается HTML отчёта о целевой цене.
        """
        # Given
        target = PAGE + "/reports/target-price"

        # When
        response = await self._legacy(target)

        # Then
        self.assert_html(response, "<title>CheckStock — Целевая цена · Яндекс Маркет</title>")

    # Тест-кейс: Отчёт по СПП сохраняет своё представление.
    # allureid: f8e0758c-c096-49e2-bd42-620f8645c663
    async def test_spp_report_stays_on_legacy(self) -> None:
        """Тест-кейс: Назначенный A открывает отчёт по СПП.

        Ожидается HTML отчёта по СПП.
        """
        # Given
        target = PAGE + "/reports/spp"

        # When
        response = await self._legacy(target)

        # Then
        self.assert_html(response, "<title>CheckStock — Отчёт по СПП</title>")

    # Тест-кейс: API калькулятора возвращает результат сценария.
    # allureid: 12eed2a7-ed5b-4e63-884b-581ba09da6b7
    async def test_calculation_api_applies_scenario_price(self) -> None:
        """Тест-кейс: Назначенный A моделирует другую цену доступного товара.

        Ожидается JSON калькулятора с ценой сценария 1100.
        """
        # Given
        target = f"{API}/calculate/{STORE}/{ARTICLE}"
        scenario = {
            "scheme": "FBY",
            "mode": "calculator",
            "values": {"seller_price": 1100},
            "refresh_tariffs": False,
        }

        # When
        data = self.assert_json(await self._legacy(target, payload=scenario))

        # Then
        self.assertTrue(data["ok"])
        self.assertEqual(data["economics"]["calculator_values"]["seller_price"], 1100)

    # Тест-кейс: API истории возвращает подготовленный снимок товара.
    # allureid: 091de6ce-99f5-451c-91b6-941b9b11b689
    async def test_history_api_reads_saved_day(self) -> None:
        """Тест-кейс: Назначенный A открывает историю FBY доступного товара.

        Ожидаются приоритет COMMON, совпадение и конфликт цен FBY/FBS, различие нуля и пропуска.
        """
        # Given
        date_mock = self.enterContext(patch("app.yandex.economics_history.datetime", wraps=datetime))
        date_mock.now.return_value = TODAY
        days = ["2026-10-01", "2026-10-02", "2026-10-03"]

        def save(store, article, day, scheme, price):
            yandex_economics.save_day(
                store, article, scheme, day, {"day": day, "scheme": scheme, "inputs": {"buyer_price": price}}
            )

        for day in days:
            save(STORE, ARTICLE, day, "FBY", 900)
            save(STORE, ARTICLE, day, "FBS", 1100 if day == days[2] else 900)
        save(STORE, ARTICLE, days[0], economics_shared.SCHEME, 800)
        save(HIDDEN_STORE, ARTICLE, days[0], economics_shared.SCHEME, 400)
        save(STORE, HIDDEN_ARTICLE, days[0], economics_shared.SCHEME, 500)
        unit_economics_yandex.save_daily(STORE, "orders", [], days[1], days[1], TODAY.isoformat())
        before = yandex_economics.history(STORE, days[0], days[-1])
        audit = yandex_economics.audit(STORE, ARTICLE)
        target = f"{API}/economics-history/{STORE}/{ARTICLE}?scheme=FBY"

        # When
        series = economics_history.product_history(STORE, ARTICLE, "FBY")
        data = self.assert_json(await self._legacy(target))

        # Then
        self.assertTrue(data["ok"])
        self.assertEqual(data["scheme"], "FBY")
        self.assertEqual(data["today"], "2026-10-04")
        self.assertEqual(data["audit"], audit)
        self.assertEqual([entry["day"] for entry in data["history"]], days)
        self.assertEqual([entry["orders_count"] for entry in data["history"]], [None, 0, None])
        self.assertEqual(data["history"][0]["inputs"]["buyer_price"], 800)
        self.assertNotIn("buyer_price", data["history"][1]["inputs"])
        self.assertIsNone(data["history"][1]["inputs"]["advertising_spend"])
        chart = [point for point in data["chart"] if point["date"] in days]
        self.assertEqual([point["price_with_spp_rub"] for point in chart], [800, 900, None])
        self.assertEqual([point["orders_count"] for point in chart], [None, 0, None])
        self.assertEqual(yandex_economics.history(STORE, days[0], days[-1]), before)
        self.assertEqual(yandex_economics.audit(STORE, ARTICLE), audit)
        self.assertEqual([row.day for row in series.history], days)
        self.assertEqual(series.history[0].inputs.buyer_price, 800)
        self.assertEqual(series.history[0].result.basis, "ym_sheet_unit")
        self.assertEqual(
            [point.price_with_spp_rub for point in series.chart if point.date in days], [800, 900, None]
        )

    # Тест-кейс: API настроек возвращает сохранённые параметры кабинета.
    # allureid: 3ebec97a-5e22-4410-9783-a0b2e4fbe730
    async def test_settings_api_reads_saved_commission(self) -> None:
        """Тест-кейс: Назначенный A читает параметры кабинета.

        Ожидается JSON с параметрами FBY и сохранённой комиссией 3.
        """
        # Given
        yandex_economics.save_settings(
            STORE, "", economics_shared.SCHEME, {"company_commission_percent": 3}, 0, "test"
        )
        target = f"{API}/settings/{STORE}?scheme=FBY"

        # When
        data = self.assert_json(await self._legacy(target))

        # Then
        self.assertTrue(data["ok"])
        self.assertEqual(data["article"], "")
        self.assertEqual(data["scheme"], "FBY")
        self.assertEqual(data["revision"], 1)
        self.assertIn("origins", data)
        self.assertIn(ARTICLE, data["articles"])
        self.assertEqual(data["overrides"]["company_commission_percent"], 3)
        self.assertEqual(data["values"]["company_commission_percent"], 3)

    # Тест-кейс: API цен формирует предварительный расчёт для выбранного товара.
    # allureid: c92010fe-8b69-4c5b-bcc7-d17fd7c4bf17
    async def test_price_preview_api_returns_plan(self) -> None:
        """Тест-кейс: Назначенный A предварительно рассчитывает новую цену товара.

        Ожидается JSON с идентификатором расчёта и планом новой цены 1100.
        """
        # Given
        self.enterContext(patch("app.yandex.prices.tokens.get_api_key", return_value="local-test-key"))
        self.enterContext(patch("app.yandex.prices.resolve_business_id", return_value=123))
        self.enterContext(patch("app.yandex.prices.read_price", return_value={"value": 950}))
        scenario = {"store_slug": STORE, "article": ARTICLE, "seller_price": 1100}

        # When
        data = self.assert_json(await self._legacy(API + "/prices/preview", payload=scenario))

        # Then
        self.assertTrue(data["ok"])
        self.assertTrue(data["preview_id"])
        self.assertEqual(data["plan"]["store_slug"], STORE)
        self.assertEqual(data["plan"]["article"], ARTICLE)
        self.assertEqual(data["plan"]["price"]["value"], 1100)

    # Тест-кейс: Назначение Яндекс Маркета не меняет HTML Wildberries.
    # allureid: 142766c3-0011-4fe4-b45f-d82a765d6a4c
    async def test_wildberries_page_stays_on_legacy(self) -> None:
        """Тест-кейс: Назначенный A открывает юнит-экономику WB.

        Ожидается HTML юнит-экономики Wildberries.
        """
        # Given
        target = "/sales/unit-economics-1c"

        # When
        response = await self._legacy(target)

        # Then
        self.assert_html(response, "<title>CheckStock — Юнит-экономика 1С — Wildberries</title>")

    # Тест-кейс: Назначения Яндекс Маркета и Ozon независимы.
    # allureid: 79e5c5e0-6517-4c20-b6f4-2a6f51ccc43f
    async def test_ozon_route_keeps_independent_assignment(self) -> None:
        """Тест-кейс: Пользователь A назначен для Яндекс Маркета и открывает обе площадки.

        Ожидается переход A только для Яндекс Маркета и обратный выбор у B при наличии флага Ozon.
        """
        # Given
        ozon_configured = any(definition.key == OZON_FLAG for definition in FEATURE_TOGGLES.definitions)
        if ozon_configured:
            self.assert_json(
                await self._ui(
                    f"{FEATURE_TOGGLES.admin_path}/{OZON_FLAG}",
                    ADMIN_ID,
                    payload={"enabled_user_ids": [USER_B]},
                )
            )

        # When
        yandex = await self._legacy(PAGE)
        ozon = await self._legacy(OZON_PAGE)

        # Then
        self.assert_html(ozon, '<script src="/static/economics/ozon/page.js?')
        self.assert_redirect(yandex, PAGE)
        if ozon_configured:
            self.assert_html(await self._legacy(PAGE, USER_B))
            self.assert_redirect(await self._legacy(OZON_PAGE, USER_B), OZON_PAGE)
            for user_id, yandex_enabled in ((USER_A, True), (USER_B, False)):
                flags = self.assert_json(await self._ui(FEATURE_TOGGLES.personal_path, user_id))
                self.assertIn({"key": FLAG, "enabled": yandex_enabled}, flags["toggles"])
                self.assertIn({"key": OZON_FLAG, "enabled": not yandex_enabled}, flags["toggles"])
