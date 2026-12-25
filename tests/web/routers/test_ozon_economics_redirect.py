import unittest
from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy.exc import OperationalError

from app.access import auth
from app.config import settings
from app.core.constants import UI_ECONOMICS
from app.dto.identity import User
from app.dto.ozon_economics import OzonProducts, OzonProductsQuery
from app.infrastructure.feature_toggles_repository import SqlAlchemyFeatureToggleRepository
from app.infrastructure.ozon_list_cache import OzonListCache
from app.main import create_app
from tests.web.test_ozon_product_list import product

FLAG = "redirect_ozon_economics_to_react"
MAIN = "https://legacy.example.test"
UI = "https://ui.example.test"
PAGE = "/sales/unit-economics-1c/ozon"
API = UI_ECONOMICS.proxy_prefix + "/api/unit-economics-1c/ozon"
QUERY = "store=test-ozon&period_days=14"
USER_A = "feature-toggle-redirect-session-a"
USER_B = "feature-toggle-redirect-session-b"
ROUTER = "app.web.routers.ozon_economics"


class OzonEconomicsRedirectTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.config = settings.model_copy(
            update={
                "ui_origin": UI,
                "legacy_origin": MAIN,
                "economics_preview_enabled": True,
                "ozon_full_cache_enabled": False,
            }
        )
        self.enterContext(patch("app.web.middleware.settings", self.config))
        self.enterContext(patch("app.access.economics_preview.settings", self.config))
        self.enterContext(patch(f"{ROUTER}.settings", self.config))
        users = {
            token: User(id=user_id, login=login, full_name=login, created_at=datetime.now(UTC))
            for token, user_id, login in ((USER_A, 2, "a"), (USER_B, 3, "b"))
        }
        identity = SimpleNamespace(user_for_token=Mock(side_effect=lambda token: users.get(token.value)))
        app = create_app(SimpleNamespace(identity=identity))
        list_cache = OzonListCache(self.config, AsyncMock())
        self.addAsyncCleanup(list_cache.close)
        app.state.async_resources = SimpleNamespace(database=None, ozon_list_cache=list_cache)
        self.client = await self.enterAsyncContext(AsyncClient(transport=ASGITransport(app=app)))

        self.read_assignments = self.enterContext(
            patch.object(SqlAlchemyFeatureToggleRepository, "enabled_keys")
        )
        self.read_assignments.side_effect = lambda user_id: frozenset({FLAG}) if user_id == 2 else frozenset()
        self.enterContext(patch(f"{ROUTER}.accessible_stores", return_value=("test-ozon",)))
        self.enterContext(patch(f"{ROUTER}.load_products", side_effect=self._load_products))

    @staticmethod
    async def _load_products(
        resources: object, query: OzonProductsQuery, *, custom: bool, today: date
    ) -> OzonProducts:
        return OzonProducts(
            products=(product(query.stores[0], partial=False),),
            period_days=(query.period_to - query.period_from).days + 1,
            period_from=query.period_from,
            period_to=query.period_to,
            period_mode="test",
            last_complete_day=query.period_to,
        )

    async def legacy(self, path: str, user: str = USER_A) -> Response:
        return await self.client.get(MAIN + path, headers={"Cookie": f"{auth.SESSION_COOKIE}={user}"})

    async def api(self, store: str) -> Response:
        return await self.client.get(
            f"{MAIN}{API}?store={store}&period_days=14",
            headers={"Cookie": f"{auth.SESSION_COOKIE}={USER_A}", "Accept": "application/json", "Origin": UI},
        )

    def assert_html(self, response: Response, marker: str) -> None:
        self.assertEqual(response.status_code, 200, response.text[:300])
        self.assertTrue(response.headers["content-type"].startswith("text/html"))
        self.assertNotIn("location", response.headers)
        self.assertIn(marker, response.text)

    def assert_products(self, response: Response) -> None:
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.headers["content-type"].startswith("application/json"))
        self.assertNotIn("location", response.headers)
        result = OzonProducts.model_validate(response.json())
        self.assertEqual(result.period_days, 14)
        self.assertEqual([(row.store_slug, row.article) for row in result.products], [("test-ozon", "one")])

    # Тест-кейс: Персональный редирект сохраняет параметры URL.
    # allureid: 436c1bfa-465a-4b2a-b7e1-3d78d8a89296
    async def test_redirect_preserves_raw_query(self) -> None:
        """Тест-кейс: Персональный редирект сохраняет параметры URL.

        Ожидается: 302, исходный query и запрет кеширования.
        """
        # Given
        target = f"{PAGE}?{QUERY}&filter=a%2Bb&filter=x%20y"
        # When
        response = await self.legacy(target)
        # Then
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["location"], UI + target)
        self.assertEqual(response.headers["cache-control"], "private, no-store")

    # Тест-кейс: Два пользователя открывают один адрес.
    # allureid: 92577254-12b2-4c48-b297-675a21cb6b68
    async def test_assignment_uses_current_session(self) -> None:
        """Тест-кейс: Два пользователя открывают один адрес.

        Ожидается: Редирект для A и шаблон FastAPI для B.
        """
        # Given
        target = f"{PAGE}?{QUERY}"
        # When
        assigned = await self.legacy(target)
        unassigned = await self.legacy(target, USER_B)
        # Then
        self.assert_html(unassigned, "ozon-profit-prices-template")
        self.assertEqual(assigned.status_code, 302)

    # Тест-кейс: React-origin отсутствует.
    # allureid: 542a3e73-834f-415e-bfb1-43d20d02dfd7
    async def test_html_without_ui_origin(self) -> None:
        """Тест-кейс: React-origin отсутствует.

        Ожидается: Шаблон FastAPI.
        """
        # Given
        config = self.config.model_copy(update={"ui_origin": None})
        # When
        with patch(f"{ROUTER}.settings", config), patch("app.web.middleware.settings", config):
            response = await self.legacy(PAGE)
        # Then
        self.assert_html(response, "ozon-profit-prices-template")

    # Тест-кейс: Хранилище назначений недоступно.
    # allureid: 03024162-8251-4cfa-9660-42517ab4fd3f
    async def test_html_when_storage_fails(self) -> None:
        """Тест-кейс: Хранилище назначений недоступно.

        Ожидается: Шаблон FastAPI.
        """
        # Given
        self.read_assignments.side_effect = OperationalError(None, None, OSError("storage unavailable"))
        # When
        response = await self.legacy(PAGE)
        # Then
        self.assert_html(response, "ozon-profit-prices-template")
        self.read_assignments.assert_awaited_once_with(2)

    # Тест-кейс: Пользователь A открывает URL с ui=legacy.
    # allureid: ac689ed8-485a-40ad-814e-d9ffa3775db5
    async def test_explicit_legacy_view(self) -> None:
        """Тест-кейс: Пользователь A открывает URL с ui=legacy.

        Ожидается: Шаблон FastAPI при включённом флаге.
        """
        # Given
        target = f"{PAGE}?{QUERY}&ui=legacy"
        # When
        response = await self.legacy(target)
        # Then
        self.assert_html(response, "ozon-profit-prices-template")

    # Тест-кейс: Запросить данные по адресу шаблона.
    # allureid: 59729cd0-302d-4d21-a15d-988591cc1012
    async def test_data_mode_retains_json(self) -> None:
        """Тест-кейс: Запросить данные по адресу шаблона.

        Ожидается: 200 с JSON по контракту OzonProducts.
        """
        # Given
        target = f"{PAGE}?data=1&{QUERY}"
        # When
        response = await self.legacy(target)
        # Then
        self.assert_products(response)

    # Тест-кейс: Запросить данные с невалидным периодом.
    # allureid: 96ae676a-cc9a-429f-b224-05726c86489a
    async def test_data_mode_rejects_bad_period(self) -> None:
        """Тест-кейс: Запросить данные с невалидным периодом.

        Ожидается: 422 с кодом invalid_period.
        """
        # Given
        target = PAGE + "?data=1&period_days=bad"
        # When
        response = await self.legacy(target)
        # Then
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json(), {"detail": "invalid_period"})
        self.assertNotIn("location", response.headers)

    # Тест-кейс: Открыть страницу отчёта о прибыли Ozon с включённым флагом.
    # allureid: c575bf47-b359-4e0b-94d7-40836406187d
    async def test_unit_profit_report_stays_on_legacy(self) -> None:
        """Тест-кейс: Открыть страницу отчёта о прибыли Ozon с включённым флагом.

        Ожидается: Исходная HTML-страница FastAPI.
        """
        # Given
        target = PAGE + "/reports/unit-profit"
        # When
        response = await self.legacy(target)
        # Then
        self.assert_html(response, "ozon-report-manager-filter")

    # Тест-кейс: Открыть страницу отчёта о целевой цене Ozon с включённым флагом.
    # allureid: 590ece98-2cb6-4857-8e9e-a76009b777c5
    async def test_target_price_report_stays_on_legacy(self) -> None:
        """Тест-кейс: Открыть страницу отчёта о целевой цене Ozon с включённым флагом.

        Ожидается: Исходная HTML-страница FastAPI.
        """
        # Given
        target = PAGE + "/reports/target-price"
        # When
        response = await self.legacy(target)
        # Then
        self.assert_html(response, "uetp-table")

    # Тест-кейс: Открыть страницу юнит-экономики WB с включённым флагом.
    # allureid: 5d482e64-3ee5-4dae-9a79-044775925a3a
    async def test_wb_economics_stays_on_legacy(self) -> None:
        """Тест-кейс: Открыть страницу юнит-экономики WB с включённым флагом.

        Ожидается: Исходная HTML-страница FastAPI.
        """
        # Given
        target = "/sales/unit-economics-1c"
        # When
        response = await self.legacy(target)
        # Then
        self.assert_html(response, "CheckStock — Юнит-экономика 1С — Wildberries")

    # Тест-кейс: Открыть страницу юнит-экономики Яндекс Маркета с включённым флагом.
    # allureid: f309e126-c3a1-4fbf-8609-f3781951711d
    async def test_yandex_economics_stays_on_legacy(self) -> None:
        """Тест-кейс: Открыть страницу юнит-экономики Яндекс Маркета с включённым флагом.

        Ожидается: Исходная HTML-страница FastAPI.
        """
        # Given
        target = "/sales/unit-economics-1c/yandex-market"
        # When
        response = await self.legacy(target)
        # Then
        self.assert_html(response, "CheckStock — Юнит-экономика 1С — Яндекс Маркет")

    # Тест-кейс: Запросить разрешённый кабинет с UI-сессией A.
    # allureid: 21873279-fc6b-4bc7-bcd8-ea9132cc0bc8
    async def test_ui_api_returns_allowed_store_products(self) -> None:
        """Тест-кейс: Запросить разрешённый кабинет с UI-сессией A.

        Ожидается: 200 с тестовым товаром.
        """
        # Given
        store = "test-ozon"
        # When
        response = await self.api(store)
        # Then
        self.assert_products(response)

    # Тест-кейс: Запросить недоступный кабинет с UI-сессией A.
    # allureid: ea2ce6b3-ffa0-4c82-a22f-d8a075de9735
    async def test_ui_api_denies_unavailable_store(self) -> None:
        """Тест-кейс: Запросить недоступный кабинет с UI-сессией A.

        Ожидается: 403 forbidden.
        """
        # Given
        store = "test-ozon-private"
        # When
        response = await self.api(store)
        # Then
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {"detail": "forbidden"})
        self.assertNotIn("location", response.headers)
