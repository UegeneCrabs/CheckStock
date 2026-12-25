import unittest
from datetime import UTC, date, datetime
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import insert, select
from sqlalchemy.exc import OperationalError

from app.access import auth
from app.application.ozon_analytics import OzonAnalyticsService
from app.config import settings
from app.core.constants import UI_ECONOMICS
from app.core.stores import STORES
from app.dto.identity import User
from app.dto.ozon_analytics import OzonAnalyticsCommentChange, OzonAnalyticsForecastSettings
from app.dto.ozon_cabinet import OzonCabinetGoals, OzonCabinetSave, OzonCabinetUpdate
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.database import Database
from app.infrastructure.feature_toggles_orm import FeatureToggleAssignmentRecord
from app.infrastructure.feature_toggles_repository import SqlAlchemyFeatureToggleRepository
from app.infrastructure.orm import AnalyzerDailyNoteRecord, OrmBase, StockItemRecord, UserRecord
from app.infrastructure.ozon_analytics_repository import OzonAnalyticsRepository
from app.infrastructure.ozon_cabinet_repository import OzonCabinetRepository
from app.infrastructure.ozon_list_cache import OzonListCache
from app.main import create_app

MAIN = "https://legacy.example.test"
UI = "https://ui.example.test"
PAGE = "/analytics/ozon/analyzer"
API = "/api/analytics/ozon"
PROXY = UI_ECONOMICS.proxy_prefix + API
ROUTER = "app.web.routers.ozon_analytics"
LEGACY_A = "ozon-analytics-legacy-session-a"
LEGACY_B = "ozon-analytics-legacy-session-b"
UI_A = "ozon-analytics-ui-session-a"
UI_B = "ozon-analytics-ui-session-b"
NOW = datetime(2026, 12, 16, 9, tzinfo=UTC)
TODAY = "2026-12-16"
YESTERDAY = "2026-12-15"
STORE = "test-ozon"
SECOND_STORE = "test-ozon-other"
PRIVATE_STORE = "test-ozon-private"
ARTICLE = "QA / 16"
CABINET_API = "/api/unit-economics-1c/ozon/cabinets"
USER_A = User(id=2, login="a", full_name="Пользователь A", created_at=NOW)
USER_B = User(id=3, login="b", full_name="Пользователь B", created_at=NOW)


class OzonAnalyticsTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.template = Path(cls.enterClassContext(TemporaryDirectory())) / "template.sqlite"
        database = Database(cls.template)
        try:
            with database.engine.begin() as conn:
                conn.exec_driver_sql("BEGIN IMMEDIATE")
                OrmBase.metadata.create_all(conn)
                conn.execute(
                    insert(table_for(UserRecord)),
                    [
                        {
                            "id": user.id,
                            "login": user.login,
                            "full_name": user.full_name,
                            "google_email": "",
                            "password_hash": "unused",
                            "created_at": NOW.isoformat(),
                        }
                        for user in (USER_A, USER_B)
                    ],
                )
                conn.execute(
                    insert(table_for(FeatureToggleAssignmentRecord)).values(
                        feature_key="redirect_ozon_economics_to_react", user_id=USER_A.id
                    )
                )
                conn.execute(
                    insert(table_for(StockItemRecord)),
                    [
                        {
                            "marketplace": "OZON",
                            "store_slug": store,
                            "article": ARTICLE,
                            "name": f"Товар {store}",
                            "barcode": f"4601000{index}",
                            "mp_sku": str(index),
                            "mp_product_id": str(index),
                        }
                        for index, store in enumerate((STORE, SECOND_STORE, PRIVATE_STORE), 1)
                    ],
                )
        finally:
            database.dispose()

    async def asyncSetUp(self) -> None:
        config = settings.model_copy(
            update={
                "ui_origin": UI,
                "legacy_origin": MAIN,
                "economics_preview_enabled": True,
                "ozon_full_cache_enabled": False,
            }
        )
        self.config = config
        self.enterContext(patch(f"{ROUTER}.settings", config))
        self.enterContext(patch("app.web.middleware.settings", config))
        self.enterContext(patch("app.access.economics_preview.settings", config))
        test_stores = {name: STORES["rimili"] for name in (STORE, SECOND_STORE)}
        self.enterContext(patch.dict(STORES, test_stores))
        self.enterContext(patch("app.access.resources.STORES", test_stores))
        self.enterContext(
            patch(
                "app.infrastructure.ozon_analytics_repository.tokens.has_performance_credentials",
                return_value=False,
            )
        )
        path = Path(self.enterContext(TemporaryDirectory())) / "analytics.sqlite"
        copyfile(self.template, path)
        self.database = AsyncDatabase(url="", path=path)
        self.addAsyncCleanup(self.database.close)
        self.repository = OzonAnalyticsRepository(self.database, clock=lambda: NOW)
        service = OzonAnalyticsService(self.repository, clock=lambda: NOW)
        self.enterContext(patch(f"{ROUTER}.ozon_analytics_service", return_value=service))
        users = {LEGACY_A: USER_A, UI_A: USER_A, LEGACY_B: USER_B, UI_B: USER_B}
        identity = SimpleNamespace(user_for_token=lambda token: users.get(token.value))
        app = create_app(SimpleNamespace(identity=identity))
        cache = OzonListCache(config, AsyncMock())
        self.addAsyncCleanup(cache.close)
        app.state.async_resources = SimpleNamespace(
            database=self.database, ozon_list_cache=cache, inbound=None
        )
        self.client = await self.enterAsyncContext(AsyncClient(transport=ASGITransport(app=app)))

    async def legacy(self, path: str, user: str | None = LEGACY_A, *, html: bool = True) -> Response:
        headers = {"Accept": "text/html" if html else "application/json"}
        if user:
            headers["Cookie"] = f"{auth.SESSION_COOKIE}={user}"
        return await self.client.get(MAIN + path, headers=headers)

    async def ui(
        self,
        path: str,
        *,
        method: str = "GET",
        payload: dict | None = None,
        origin: str | None = UI,
        cookie: str = f"{auth.SESSION_COOKIE}={UI_A}",
    ) -> Response:
        headers = {"Accept": "application/json", "Cookie": cookie}
        if origin is not None:
            headers["Origin"] = origin
        return await self.client.request(method, MAIN + PROXY + path, headers=headers, json=payload)

    def assert_html(self, response: Response, marker: str = "Анализатор товаров") -> None:
        self.assertEqual(response.status_code, 200, response.text[:300])
        self.assertTrue(response.headers["content-type"].startswith("text/html"))
        self.assertNotIn("location", response.headers)
        self.assertIn(marker, response.text)

    def assert_error(self, response: Response, status: int, detail: str | None = None) -> None:
        self.assertEqual(response.status_code, status, response.text)
        self.assertNotIn("location", response.headers)
        if detail is not None:
            self.assertEqual(response.json(), {"detail": detail})

    def assert_ok(self, response: Response) -> dict:
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.headers["content-type"].startswith("application/json"))
        return response.json()

    @staticmethod
    def note_payload(note: str, *, store: str = STORE, article: str = ARTICLE, day: str = TODAY) -> dict:
        return {"store": store, "article": article, "day": day, "note": note}

    @staticmethod
    def forecast(revision: int, value: float = 1.5) -> dict:
        return {
            "revision": revision,
            "hourly_d_coefficients": [
                {"hour": hour, "value": {0: 0, 12: value}.get(hour)} for hour in range(24)
            ],
        }

    async def note_history(self) -> list:
        analyzer = self.assert_ok(await self.ui("/analyzer"))
        return next(row["noteHistory"] for row in analyzer["rows"] if row["store_slug"] == STORE)

    async def seed_note(self, text: str, day: str = TODAY) -> int:
        async with self.database.transaction(write=True) as conn:
            table = table_for(AnalyzerDailyNoteRecord)
            value = await conn.scalar(
                insert(table)
                .values(
                    store_slug=STORE,
                    marketplace="OZON",
                    article=ARTICLE,
                    action_date=day,
                    note=text,
                    user_id=2,
                    user_name="Пользователь A",
                    created_at=datetime.combine(date.fromisoformat(day), NOW.timetz()).isoformat(),
                )
                .returning(table.c.id)
            )
        return int(value)

    async def stored_notes(self) -> list[str]:
        async with self.database.transaction() as conn:
            return list(await conn.scalars(select(AnalyzerDailyNoteRecord.note)))

    # Тест-кейс: Назначенный пользователь перенаправляется на React.
    # allureid: 9160e06d-aa0b-45d1-8284-1298bc0fcb73
    async def test_redirect_preserves_personal_assignment_and_query(self) -> None:
        """Тест-кейс: Назначенный пользователь перенаправляется на React.

        Ожидается: 302 с исходным query, шаблон доступен без назначения.
        """
        # Given
        target = PAGE + "?week=2026-12-09&view=%D1%82%D0%B5%D1%81%D1%82&tag=a&tag=b"
        # When
        assigned = await self.legacy(target)
        unassigned = await self.legacy(target, LEGACY_B)
        # Then
        self.assertEqual(assigned.status_code, 302)
        self.assertEqual(assigned.headers["location"], UI + target)
        self.assertEqual(assigned.headers["cache-control"], "private, no-store")
        self.assert_html(unassigned)

    # Тест-кейс: Анализатор доступен при отсутствии React-origin.
    # allureid: 7b59d9cb-2b09-4af3-82da-24f0a5136773
    async def test_analyzer_html_without_ui_origin(self) -> None:
        """Тест-кейс: Анализатор доступен при отсутствии React-origin.

        Ожидается: 200 с анализатором FastAPI.
        """
        # Given
        config = self.config.model_copy(update={"ui_origin": None})
        # When
        with patch(f"{ROUTER}.settings", config), patch("app.web.middleware.settings", config):
            response = await self.legacy(PAGE)
        # Then
        self.assert_html(response)

    # Тест-кейс: Сбой чтения назначения оставляет доступным HTML анализатора.
    # allureid: 8aa78895-1274-436f-9d11-847ee44de69f
    async def test_analyzer_html_after_assignment_failure(self) -> None:
        """Тест-кейс: Сбой чтения назначения оставляет доступным HTML анализатора.

        Ожидается: 200 с анализатором FastAPI после ошибки чтения.
        """
        # Given
        failure = OperationalError(None, None, OSError("storage unavailable"))
        # When
        with patch.object(SqlAlchemyFeatureToggleRepository, "enabled_keys", side_effect=failure) as read:
            response = await self.legacy(PAGE + "?week=2026-12-09")
        # Then
        self.assert_html(response)
        read.assert_awaited_once_with(2)

    # Тест-кейс: Явный выбор версии FastAPI с включённым флагом.
    # allureid: 5b589e70-156e-405b-9b46-107ce8a6705c
    async def test_analyzer_html_with_explicit_legacy_view(self) -> None:
        """Тест-кейс: Явный выбор версии FastAPI с включённым флагом.

        Ожидается: 200 с анализатором FastAPI.
        """
        # Given
        target = PAGE + "?week=2026-12-09&ui=legacy"
        # When
        response = await self.legacy(target)
        # Then
        self.assert_html(response)

    # Тест-кейс: Вход FastAPI обязателен для HTML анализатора.
    # allureid: 772b2b6a-1633-429d-87fc-41889b73096b
    async def test_analyzer_html_requires_legacy_login(self) -> None:
        """Тест-кейс: Вход FastAPI обязателен для HTML анализатора.

        Ожидается: 303 на штатную форму входа.
        """
        # Given
        target = PAGE + "?week=2026-12-09"
        # When
        response = await self.legacy(target, None)
        # Then
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/login")

    # Тест-кейс: Соседние маршруты аналитики и отчётов Ozon остаются на FastAPI.
    # allureid: 751716cf-b96a-4df2-a91a-fe8585ec944d
    async def test_analyzer_assignment_preserves_sibling_html(self) -> None:
        """Тест-кейс: Соседние маршруты аналитики и отчётов Ozon остаются на FastAPI.

        Ожидается: 200 и исходный HTML каждого соседнего маршрута.
        """
        # Given
        pages = {
            "/analytics/ozon/ephemerides": "Эфемериды",
            "/analytics/ozon/ephemerides/comments": "История изменений",
            "/analytics/ozon/sales-api": "Продажи по API",
            "/sales/unit-economics-1c/ozon/reports/unit-profit": "ozon-report-manager-filter",
            "/sales/unit-economics-1c/ozon/reports/target-price": "uetp-table",
        }
        for path, marker in pages.items():
            with self.subTest(path=path):
                # When
                response = await self.legacy(path)
                # Then
                self.assert_html(response, marker)

    # Тест-кейс: JSON анализатора доступен через прокси.
    # allureid: f0f225ac-2d0c-4dbf-ae92-631f4a211e79
    async def test_proxy_reads_normalized_week_and_allowed_stores(self) -> None:
        """Тест-кейс: JSON анализатора доступен через прокси.

        Ожидается: Исходный JSON, где неделя нормализована, а кабинеты доступны пользователю.
        """
        # Given
        target = "/analyzer?week=2026-12-09"
        # When
        response = await self.ui(target)
        direct = await self.legacy(API + target, html=False)
        # Then
        result = self.assert_ok(response)
        self.assertEqual(result, self.assert_ok(direct))
        self.assertTrue(result["ok"])
        self.assertEqual(result["period_from"], "2026-12-07")
        self.assertEqual(result["period_to"], "2026-12-13")
        self.assertEqual(result["week"], [f"2026-12-{day:02d}" for day in range(7, 14)])
        self.assertEqual(result["today"], TODAY)
        self.assertEqual({row["store_slug"] for row in result["rows"]}, {STORE, SECOND_STORE})

    # Тест-кейс: Будущая неделя анализатора отклоняется сервером.
    # allureid: e3ebf20b-7ca0-4659-b187-ed446ab65f0c
    async def test_proxy_rejects_future_week(self) -> None:
        """Тест-кейс: Будущая неделя анализатора отклоняется сервером.

        Ожидается: 422 invalid_period.
        """
        # Given
        target = "/analyzer?week=2026-12-28"
        # When
        response = await self.ui(target)
        # Then
        self.assert_error(response, 422, "invalid_period")

    # Тест-кейс: JSON анализатора требует общую сессию.
    # allureid: 77d886a6-e9b4-474a-bc82-5b6a3b52549f
    async def test_proxy_requires_active_shared_session(self) -> None:
        """Тест-кейс: JSON анализатора требует общую сессию.

        Ожидается: 401 для чтения и записи, заметка не создаётся.
        """
        # Given
        payload = self.note_payload("Проверить поставку")
        cookies = ("", f"{auth.SESSION_COOKIE}=invalid-session", f"__Host-paketa_ui_session={LEGACY_A}")
        for cookie in cookies:
            with self.subTest(cookie=cookie):
                # When
                reading = await self.ui("/analyzer", cookie=cookie)
                writing = await self.ui("/analyzer/notes", method="POST", payload=payload, cookie=cookie)
                # Then
                self.assert_error(reading, 401)
                self.assert_error(writing, 401)
        self.assertEqual(await self.note_history(), [])

    # Тест-кейс: Настройки и заметки требуют разрешённый Origin при записи.
    # allureid: 031724e4-9db7-4163-86dc-1512b6310733
    async def test_proxy_validates_origin_for_each_write(self) -> None:
        """Тест-кейс: Настройки и заметки требуют разрешённый Origin при записи.

        Ожидается: 403 invalid_origin без изменений заметок и настроек.
        """
        # Given
        note_id = await self.seed_note("Оригинал")
        notes = await self.stored_notes()
        original = (await self.repository.forecast_settings(STORE)).model_dump(mode="json")
        operations = (
            ("POST", "/analyzer/notes", self.note_payload("Новая заметка")),
            ("PUT", f"/analyzer/notes/{note_id}", {"note": "Правка", "previous_note": "Оригинал"}),
            ("PUT", f"/settings/{STORE}", self.forecast(original["revision"])),
        )
        for origin in (None, MAIN):
            for method, path, payload in operations:
                with self.subTest(origin=origin, method=method, path=path):
                    # When
                    response = await self.ui(path, method=method, payload=payload, origin=origin)
                    # Then
                    self.assert_error(response, 403, "invalid_origin")
        self.assertEqual([item["note"] for item in await self.note_history()], notes)
        self.assertEqual(await self.stored_notes(), notes)
        self.assertEqual(self.assert_ok(await self.ui(f"/settings/{STORE}")), original)

    # Тест-кейс: Прокси закрывает соседнюю аналитику, операции и другой Host.
    # allureid: c7fad6a7-ce34-4174-9a69-467374ed5d80
    async def test_proxy_does_not_expose_other_analytics_routes(self) -> None:
        """Тест-кейс: Прокси закрывает соседнюю аналитику, операции и другой Host.

        Ожидается: 404 или отказ метода, штатный прямой JSON и сохранённые записи.
        """
        # Given
        note_id = await self.seed_note("Исходная заметка")
        comment = {
            "store": STORE,
            "article": ARTICLE,
            "week": "2026-12-14",
            "kind": "decision",
            "text": "Исходный комментарий",
            "version": 0,
        }
        initial = self.assert_ok(
            await self.client.put(
                MAIN + API + "/ephemerides/comments",
                headers={"Cookie": f"{auth.SESSION_COOKIE}={LEGACY_A}"},
                json=comment,
            )
        )["comment"]
        paths = (
            "/ephemerides",
            "/ephemerides/comments",
            "/ephemerides/comments/revisions",
            "/sales-api",
            "/analyzer/extra",
        )
        # When
        reads = [await self.ui(path) for path in paths]
        write = await self.ui(
            "/ephemerides/comments",
            method="PUT",
            payload={**comment, "version": initial["version"], "text": "Изменение"},
        )
        deletion = await self.ui(f"/analyzer/notes/{note_id}", method="DELETE")
        noncanonical_host = await self.client.get(
            UI + PROXY + "/analyzer", headers={"cookie": f"{auth.SESSION_COOKIE}={LEGACY_A}", "origin": UI}
        )
        # Then
        for response in (*reads, write, noncanonical_host):
            self.assert_error(response, 404, "not_found")
        self.assertIn(deletion.status_code, (404, 405))
        self.assertEqual(await self.stored_notes(), ["Исходная заметка"])
        key = OzonAnalyticsCommentChange.model_validate(comment)
        persisted = await self.repository.comments((STORE,), key.week, key.week)
        self.assertEqual([item.text for item in persisted], ["Исходный комментарий"])
        for path in ("/ephemerides", "/sales-api"):
            self.assertTrue(self.assert_ok(await self.legacy(API + path, html=False))["ok"])

    # Тест-кейс: Прокси отклоняет операции с закрытым кабинетом и неизвестным товаром.
    # allureid: ee78e08e-a005-487a-a6f1-d34a9022c3c1
    async def test_proxy_preserves_store_and_exact_product_access(self) -> None:
        """Тест-кейс: Прокси отклоняет операции с закрытым кабинетом и неизвестным товаром.

        Ожидается: 404 product_not_found, закрытый кабинет отсутствует в анализаторе, записей нет.
        """
        # Given
        original = await self.repository.forecast_settings(PRIVATE_STORE)
        private_settings = f"/settings/{PRIVATE_STORE}"
        # When
        reading = await self.ui(private_settings)
        writing = await self.ui(private_settings, method="PUT", payload=self.forecast(original.revision))
        created = [
            await self.ui("/analyzer/notes", method="POST", payload=payload)
            for payload in (
                self.note_payload("Недоступный кабинет", store=PRIVATE_STORE),
                self.note_payload("Неполный артикул", article="QA"),
            )
        ]
        analyzer = await self.ui("/analyzer")
        # Then
        for response in (reading, writing, *created):
            self.assert_error(response, 404, "product_not_found")
        self.assertNotIn(PRIVATE_STORE, {row["store_slug"] for row in self.assert_ok(analyzer)["rows"]})
        self.assertEqual(await self.repository.forecast_settings(PRIVATE_STORE), original)
        self.assertEqual(await self.stored_notes(), [])

    # Тест-кейс: Создание сегодняшней заметки и обновление её ID.
    # allureid: 153e2ce4-cd34-4fe4-8b68-566742657ba9
    async def test_proxy_creates_and_updates_one_note(self) -> None:
        """Тест-кейс: Создание сегодняшней заметки и обновление её ID.

        Ожидается: Один ID и точный товар, дата, исходный автор и имя второго редактора.
        """
        # Given
        payload = self.note_payload("Проверить остаток")
        # When
        created = self.assert_ok(await self.ui("/analyzer/notes", method="POST", payload=payload))
        note = created["note"]
        updated = self.assert_ok(
            await self.ui(
                f"/analyzer/notes/{note['id']}",
                method="PUT",
                payload={"note": "Остаток проверен", "previous_note": payload["note"]},
                cookie=f"{auth.SESSION_COOKIE}={UI_B}",
            )
        )
        # Then
        self.assertTrue(created["ok"] and updated["ok"])
        self.assertEqual((note["store_slug"], note["article"], note["action_date"]), (STORE, ARTICLE, TODAY))
        self.assertEqual(note["user_name"], "Пользователь A")
        self.assertEqual(updated["note"]["id"], note["id"])
        self.assertEqual(updated["note"]["updated_by"], "Пользователь B")
        history = await self.note_history()
        self.assertEqual([(item["id"], item["note"]) for item in history], [(note["id"], "Остаток проверен")])

    # Тест-кейс: Устаревший текст заметки приводит к конфликту.
    # allureid: 509b5398-4b52-410f-8a4c-3b9d04274f4c
    async def test_proxy_preserves_winning_note_on_conflict(self) -> None:
        """Тест-кейс: Устаревший текст заметки приводит к конфликту.

        Ожидается: 409 conflict и одна запись с победившим текстом и исходным ID.
        """
        # Given
        note_id = await self.seed_note("v1")
        target = f"/analyzer/notes/{note_id}"
        self.assert_ok(
            await self.ui(
                target,
                method="PUT",
                payload={"note": "v2", "previous_note": "v1"},
                cookie=f"{auth.SESSION_COOKIE}={UI_B}",
            )
        )
        # When
        stale = await self.ui(target, method="PUT", payload={"note": "v3", "previous_note": "v1"})
        # Then
        self.assert_error(stale, 409, "conflict")
        history = await self.note_history()
        self.assertEqual([(item["id"], item["note"]) for item in history], [(note_id, "v2")])

    # Тест-кейс: Вчерашняя заметка доступна только для чтения.
    # allureid: ae88f5e1-3ce8-41aa-a045-083d6e8d6e08
    async def test_proxy_reads_but_cannot_write_past_note(self) -> None:
        """Тест-кейс: Вчерашняя заметка доступна только для чтения.

        Ожидается: 422 current_day_only для обеих записей, вчерашнее значение сохранено.
        """
        # Given
        note_id = await self.seed_note("Вчера", YESTERDAY)
        # When
        created = await self.ui(
            "/analyzer/notes", method="POST", payload=self.note_payload("Новая", day=YESTERDAY)
        )
        updated = await self.ui(
            f"/analyzer/notes/{note_id}", method="PUT", payload={"note": "Правка", "previous_note": "Вчера"}
        )
        # Then
        self.assert_error(created, 422, "current_day_only")
        self.assert_error(updated, 422, "current_day_only")
        history = await self.note_history()
        self.assertEqual(
            [(item["id"], item["note"], item["can_edit"]) for item in history], [(note_id, "Вчера", False)]
        )

    # Тест-кейс: У коэффициентов общая revision с кабинетом.
    # allureid: daa51974-7b8b-4362-b9fa-1ee85247d8ee
    async def test_proxy_writes_forecast_without_changing_cabinet_sections(self) -> None:
        """Тест-кейс: У коэффициентов общая revision с кабинетом.

        Ожидается: 24 коэффициента с общей увеличенной revision и прежние остальные секции.
        """
        # Given
        await OzonCabinetRepository(self.database).save(
            OzonCabinetSave(
                store_slug=STORE,
                change=OzonCabinetUpdate(revision=0, goals=OzonCabinetGoals(target_drr_percent=21)),
                user_name="Пользователь A",
                saved_at=NOW,
            )
        )
        target = f"/settings/{STORE}"
        cabinet_path = f"{CABINET_API}/{STORE}"
        start = self.assert_ok(await self.legacy(cabinet_path, html=False))
        original = self.assert_ok(await self.ui(target))
        change = self.forecast(original["revision"])
        # When
        updated = await self.ui(target, method="PUT", payload=change)
        after = await self.ui(target)
        cabinet = await self.legacy(cabinet_path, html=False)
        # Then
        result = {**change, "revision": start["revision"] + 1}
        current = self.assert_ok(cabinet)
        self.assertEqual(self.assert_ok(updated), result)
        self.assertEqual(self.assert_ok(after), result)
        self.assertEqual(current["revision"], result["revision"])
        self.assertEqual(
            current["values"]["forecast"]["hourly_d_coefficients"], change["hourly_d_coefficients"]
        )
        for section in ("goals", "buyout", "expenses"):
            self.assertEqual(current["values"][section], start["values"][section])

    # Тест-кейс: Устаревшая revision настроек приводит к конфликту.
    # allureid: 52f3d362-333a-4a7a-a95a-b11f22c2fce8
    async def test_proxy_preserves_winning_forecast_on_conflict(self) -> None:
        """Тест-кейс: Устаревшая revision настроек приводит к конфликту.

        Ожидается: 409 conflict без изменения победивших значений.
        """
        # Given
        target = f"/settings/{STORE}"
        old = await self.repository.forecast_settings(STORE)
        winner = self.forecast(old.revision, 2)
        updated = self.assert_ok(
            await self.ui(target, method="PUT", payload=winner, cookie=f"{auth.SESSION_COOKIE}={UI_B}")
        )
        # When
        stale = await self.ui(target, method="PUT", payload=self.forecast(old.revision))
        # Then
        self.assert_error(stale, 409, "conflict")
        self.assertEqual(updated, {**winner, "revision": old.revision + 1})
        self.assertEqual(self.assert_ok(await self.ui(target)), updated)

    # Тест-кейс: Невалидный набор коэффициентов не сохраняется.
    # allureid: 6e7b8949-7dc7-4d54-9c2a-9ffed0227610
    async def test_proxy_rejects_duplicate_forecast_hours(self) -> None:
        """Тест-кейс: Невалидный набор коэффициентов не сохраняется.

        Ожидается: 422, сохранённые коэффициенты и revision прежние.
        """
        # Given
        target = f"/settings/{STORE}"
        original: OzonAnalyticsForecastSettings = await self.repository.forecast_settings(STORE)
        invalid = self.forecast(original.revision)
        invalid["hourly_d_coefficients"][13]["hour"] = 12
        # When
        response = await self.ui(target, method="PUT", payload=invalid)
        # Then
        self.assert_error(response, 422)
        self.assertIn("invalid_forecast", response.json()["detail"][0]["msg"])
        self.assertEqual(self.assert_ok(await self.ui(target)), original.model_dump(mode="json"))
