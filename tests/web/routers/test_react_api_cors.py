from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from urllib.parse import urlsplit
from uuid import UUID

from httpx import Response
from sqlalchemy import insert, select

from app.agents.access import create_credential, save_credentials
from app.config import settings
from app.core.constants import MARKETPLACE_READ_API, OZON_ANALYTICS, UI_ECONOMICS, YANDEX_ECONOMICS_API
from app.core.domain import MOSCOW_TIMEZONE
from app.core.feature_toggles import FEATURE_TOGGLES
from app.infrastructure.feature_toggles_orm import FeatureToggleAssignmentRecord
from app.infrastructure.orm import AnalyzerDailyNoteRecord, ProductCommentRecord, StockItemRecord
from tests.web.routers.react_session_fixture import (
    API_ORIGIN,
    LOGIN,
    LOGOUT,
    PROFILE,
    SESSION,
    UI_ORIGIN,
    ReactSessionFixture,
)

PROXY = UI_ECONOMICS.proxy_prefix
OZON = PROXY + UI_ECONOMICS.ozon_path
NOTES = PROXY + OZON_ANALYTICS.analyzer_notes_api
PERSONAL = PROXY + FEATURE_TOGGLES.personal_path
ADMIN = PROXY + FEATURE_TOGGLES.admin_path
KEY = "redirect_ozon_economics_to_react"
ASSIGN = f"{ADMIN}/{KEY}"
OUTSIDE_ORIGIN = "https://outside.checkstock.test"
STORE = "rimili"
ARTICLE = "QA-cors-1"
VERSION = "x-ozon-report-version"
PUBLISHED = "x-ozon-report-published-at"
YANDEX_COMMENTS = "/api/unit-economics-1c/product-comments/YANDEX%20MARKET"
PROXY_COMMENTS = PROXY + YANDEX_COMMENTS
COMMENT = {"store_slug": STORE, "article": ARTICLE, "text": "План"}


class ReactApiCorsTests(ReactSessionFixture):
    async def preflight(
        self,
        path: str,
        method: str,
        *,
        origin: str = UI_ORIGIN,
        headers: str = "content-type",
        host: str | None = None,
    ) -> Response:
        request = {
            "origin": origin,
            "access-control-request-method": method,
            "access-control-request-headers": headers,
        }
        if host is not None:
            request["host"] = host
        return await self.client.options(path, headers=request)

    def assert_preflight(self, response: Response, method: str, header: str = "content-type") -> None:
        self.assertIn(response.status_code, (200, 204), response.text)
        self.assert_cors(response)
        self.assertIn(
            method, {name.strip() for name in response.headers["access-control-allow-methods"].split(",")}
        )
        self.assertIn(
            header,
            {name.strip().lower() for name in response.headers["access-control-allow-headers"].split(",")},
        )
        self.assertNotIn("set-cookie", response.headers)

    def assignment_ids(self) -> list[int]:
        with self.database.engine.connect() as connection:
            return list(connection.scalars(select(FeatureToggleAssignmentRecord.user_id)))

    def note_ids(self) -> list[int]:
        with self.database.engine.connect() as connection:
            return list(connection.scalars(select(AnalyzerDailyNoteRecord.id)))

    def seed_products(self) -> None:
        with self.database.engine.begin() as connection:
            for marketplace in ("OZON", "YANDEX MARKET"):
                connection.execute(
                    insert(StockItemRecord).values(
                        marketplace=marketplace,
                        store_slug=STORE,
                        article=ARTICLE,
                        name="Тестовый товар CORS",
                        barcode="46010001",
                        mp_sku="16",
                        mp_product_id="16",
                    )
                )

    # Тест-кейс: React читает разрешённые ответы и заголовки публикации.
    # allureid: a3a3596b-0375-49ef-9450-a93c549bd5c8
    async def test_allowed_reads_and_ozon_publication(self) -> None:
        """Тест-кейс: запросить предметные маршруты с сессией и без неё.

        Ожидается HTTPS CORS для React с прежними данными, заголовками и ограничениями кеширования.
        """
        # Given
        self.seed_products()
        with self.database.engine.begin() as connection:
            connection.execute(insert(FeatureToggleAssignmentRecord).values(feature_key=KEY, user_id=2))
        headers = {"origin": UI_ORIGIN, "cookie": self.cookie(), "accept": "application/json"}
        metrics = OZON + "/metrics"
        paths = (
            SESSION,
            PROXY + "/api/ui/context",
            PERSONAL,
            OZON + "/catalog",
            metrics,
            PROXY + YANDEX_ECONOMICS_API.catalog,
            PROXY + MARKETPLACE_READ_API.yandex_products,
            PROXY + MARKETPLACE_READ_API.yandex_turnover + "?scope=unit_economics&period_days=7",
            PROXY + OZON_ANALYTICS.analyzer_api + "?week=2026-10-26",
        )
        # When
        responses = [await self.client.get(path, headers=headers) for path in paths]
        anonymous = [
            await self.client.get(path, headers={"origin": UI_ORIGIN, "accept": "application/json"})
            for path in (SESSION, PROXY + YANDEX_ECONOMICS_API.catalog)
        ]
        preflight = await self.preflight(metrics, "GET", headers=VERSION)
        # Then
        for path, response in zip(paths, responses, strict=True):
            with self.subTest(path=path):
                self.assertEqual(response.status_code, 200, response.text)
                self.assert_cors(response)
                self.assertEqual(
                    response.headers["cache-control"], "no-store" if path == SESSION else "private, no-store"
                )
        for response in anonymous:
            self.assertEqual(response.status_code, 401, response.text)
            self.assertIn("application/json", response.headers["content-type"])
            self.assert_cors(response)
        self.assertEqual(anonymous[0].json(), {"detail": "auth_required"})
        self.assertEqual(anonymous[0].headers["cache-control"], "no-store")
        self.assertEqual(anonymous[1].headers["cache-control"], "private, no-store")
        self.assert_preflight(preflight, "GET", VERSION)
        profile, context, personal, catalog, report, yandex, products, turnover, analyzer = responses
        self.assertEqual(profile.json(), PROFILE)
        self.assertEqual(context.json()["user"]["id"], PROFILE["id"])
        self.assertIn(STORE, {row["slug"] for row in context.json()["stores"]})
        self.assertIn({"key": KEY, "enabled": True}, personal.json()["toggles"])
        self.assertIn(ARTICLE, catalog.text)
        self.assertIn(ARTICLE, report.text)
        self.assertIn(ARTICLE, yandex.text)
        self.assertIn(ARTICLE, products.text)
        self.assertIn("2026-10-26", analyzer.text)
        self.assertEqual(turnover.json()["period_days"], 7)
        self.assertIsInstance(turnover.json()["turnovers"], list)
        version = report.headers[VERSION]
        self.assertEqual(UUID(version).version, 4)
        published = datetime.fromisoformat(report.headers[PUBLISHED])
        selected = await self.client.get(metrics, headers=headers | {VERSION: version})
        self.assertEqual(selected.status_code, 200, selected.text)
        self.assert_cors(selected)
        self.assertEqual(selected.headers[VERSION], version)
        self.assertEqual(datetime.fromisoformat(selected.headers[PUBLISHED]), published)
        self.assertIsNotNone(published.utcoffset())
        self.assertIn("accept-encoding", selected.headers["vary"].lower())
        exposed = {
            name.strip().lower() for name in selected.headers["access-control-expose-headers"].split(",")
        }
        self.assertTrue({VERSION, PUBLISHED} <= exposed)

    # Тест-кейс: разрешённые записи получают preflight без сессии.
    # allureid: 56ad241a-1169-41d5-a30c-2df70b83f817
    async def test_preflight_for_supported_writes(self) -> None:
        """Тест-кейс: предварительно разрешить JSON вход, выход и предметные записи.

        Ожидается успешный CORS без cookie и изменений данных.
        """
        # Given
        self.seed_products()
        paths = (
            (LOGIN, "POST"),
            (LOGOUT, "POST"),
            (NOTES, "POST"),
            (ASSIGN, "PUT"),
            (PROXY + UI_ECONOMICS.comments_path, "PUT"),
        )
        # When
        responses = [await self.preflight(path, method) for path, method in paths]
        # Then
        for (path, method), response in zip(paths, responses, strict=True):
            with self.subTest(path=path):
                self.assert_preflight(response, method)
        self.assertEqual(self.session_rows(), [])
        self.assertEqual(self.assignment_ids(), [])
        self.assertEqual(self.note_ids(), [])

    # Тест-кейс: посторонний Origin не получает credentialed CORS.
    # allureid: b67d908b-8ef4-4adb-bee3-713842199454
    async def test_foreign_origin_cannot_read_or_preflight(self) -> None:
        """Тест-кейс: сравнить запросы с точного и постороннего origin.

        Ожидается разрешение только точной настройке React.
        """
        # Given
        cookie = self.cookie()
        before = self.session_rows()
        # When
        profile = await self.client.get(SESSION, headers={"origin": UI_ORIGIN, "cookie": cookie})
        control = await self.preflight(LOGIN, "POST")
        foreign = await self.client.get(SESSION, headers={"origin": OUTSIDE_ORIGIN, "cookie": cookie})
        denied = await self.preflight(LOGIN, "POST", origin=OUTSIDE_ORIGIN)
        # Then
        self.assert_cors(profile)
        self.assert_preflight(control, "POST")
        self.assert_no_cors(foreign)
        self.assert_no_cors(denied)
        self.assertNotIn("set-cookie", denied.headers)
        self.assertEqual(self.session_rows(), before)

    # Тест-кейс: другой Host не открывает React API.
    # allureid: 81de6f42-9b2a-4aa6-9325-b149c79d19b5
    async def test_noncanonical_host_cannot_use_react_api(self) -> None:
        """Тест-кейс: повторить разрешённые запросы на хосте UI.

        Ожидается доступ к профилю и preflight только на каноническом хосте.
        """
        # Given
        headers = {"origin": UI_ORIGIN, "cookie": self.cookie()}
        ui_host = urlsplit(UI_ORIGIN).netloc
        api_host = urlsplit(API_ORIGIN).netloc
        # When
        profile = await self.client.get(SESSION, headers=headers)
        control = await self.preflight(LOGIN, "POST")
        foreign = await self.client.get(SESSION, headers=headers | {"host": ui_host})
        denied = await self.preflight(LOGIN, "POST", host=ui_host)
        wrong_port = await self.client.get(SESSION, headers=headers | {"host": f"{api_host}:8443"})
        repeated_host = await self.client.get(
            SESSION, headers=[*headers.items(), ("host", api_host), ("host", ui_host)]
        )
        # Then
        self.assert_cors(profile)
        self.assert_preflight(control, "POST")
        for response in (foreign, denied, wrong_port, repeated_host):
            self.assertEqual(response.status_code, 404, response.text)
            self.assert_no_cors(response)

    # Тест-кейс: CORS не распространяется на HTML и API агентов.
    # allureid: b3d0972c-25f6-47b2-978a-aaa47c510896
    async def test_other_surfaces_preserve_access_without_cors(self) -> None:
        """Тест-кейс: сравнить профили React, административный HTML и API агентов.

        Ожидается независимый действующий доступ и CORS только для React API.
        """
        # Given
        cookie = self.cookie()
        token, record = create_credential(2, datetime.now(UTC) + timedelta(days=1))
        save_credentials(self.path.with_suffix(".json"), [record])
        integrations = "/admin/integrations"
        agent = "/api/agent/v1/stores"
        # When
        html = await self.client.get(integrations, headers={"cookie": cookie, "accept": "text/html"})
        html_cross = await self.client.get(
            integrations, headers={"cookie": cookie, "origin": UI_ORIGIN, "accept": "text/html"}
        )
        cookie_only = await self.client.get(agent, headers={"cookie": cookie, "origin": UI_ORIGIN})
        bearer = await self.client.get(agent, headers={"authorization": f"Bearer {token}"})
        unknown = await self.client.get(SESSION + "-extra", headers={"cookie": cookie, "origin": UI_ORIGIN})
        control = await self.client.get(SESSION, headers={"cookie": cookie, "origin": UI_ORIGIN})
        disabled = settings.model_copy(update={"ui_origin": None})
        with patch("app.web.middleware.settings", disabled):
            legacy_only = await self.client.get(
                integrations, headers={"cookie": cookie, "accept": "text/html"}
            )
            unavailable = await self.client.get(SESSION, headers={"cookie": cookie, "origin": UI_ORIGIN})
        # Then
        self.assertEqual(html.status_code, 200, html.text)
        self.assertIn("text/html", html.headers["content-type"])
        self.assertEqual(cookie_only.status_code, 401, cookie_only.text)
        self.assertEqual(cookie_only.headers["www-authenticate"], "Bearer")
        self.assertEqual(bearer.status_code, 200, bearer.text)
        self.assertIn(STORE, {row["slug"] for row in bearer.json()})
        self.assertEqual(unknown.status_code, 404, unknown.text)
        self.assertEqual(legacy_only.status_code, 200, legacy_only.text)
        self.assertEqual(unavailable.status_code, 404, unavailable.text)
        for response in (html_cross, cookie_only, bearer, unknown, legacy_only, unavailable):
            self.assert_no_cors(response)
        self.assert_cors(control)

    # Тест-кейс: путь чтения не разрешает preflight записи.
    # allureid: 09acac09-07ff-4dc2-bd6e-607362dce76d
    async def test_unlisted_method_is_not_allowed(self) -> None:
        """Тест-кейс: запросить CORS для POST по адресу профиля.

        Ожидается отказ для POST и доступ к тому же профилю через GET.
        """
        # Given
        headers = {"origin": UI_ORIGIN, "cookie": self.cookie()}
        before = self.session_rows()
        # When
        denied = await self.preflight(SESSION, "POST")
        unsupported = await self.client.post(SESSION, headers=headers)
        profile = await self.client.get(SESSION, headers=headers)
        # Then
        self.assert_no_cors(denied)
        self.assertEqual(unsupported.status_code, 405, unsupported.text)
        self.assert_no_cors(unsupported)
        self.assertEqual(profile.status_code, 200, profile.text)
        self.assertEqual(profile.json(), PROFILE)
        self.assert_cors(profile)
        self.assertEqual(self.session_rows(), before)

    # Тест-кейс: заголовок вне контракта не разрешается.
    # allureid: 1156ff53-39f6-478e-a5d9-afe458432a02
    async def test_unlisted_request_header_is_not_allowed(self) -> None:
        """Тест-кейс: предварительно запросить вход с заголовком вне перечня.

        Ожидается отказ при добавлении неподдерживаемого заголовка.
        """
        # Given
        outside = "content-type, x-checkstock-outside-contract"
        # When
        control = await self.preflight(LOGIN, "POST")
        denied = await self.preflight(LOGIN, "POST", headers=outside)
        # Then
        self.assert_preflight(control, "POST")
        self.assert_no_cors(denied)
        self.assertNotIn("set-cookie", denied.headers)
        self.assertEqual(self.session_rows(), [])

    # Тест-кейс: точный Origin обязателен при фактической записи.
    # allureid: f2318c2b-d75a-4798-97d6-3267aca6e900
    async def test_write_and_logout_reject_missing_foreign_and_duplicate_origin(self) -> None:
        """Тест-кейс: передать сессию при записи с недопустимым набором Origin.

        Ожидается 403 без записи примечания, удаления cookie и отзыва сессии.
        """
        # Given
        self.seed_products()
        cookie = self.cookie()
        before = self.session_rows()
        note = {
            "store": STORE,
            "article": ARTICLE,
            "day": datetime.now(MOSCOW_TIMEZONE).date().isoformat(),
            "note": "Примечание CORS",
        }
        # When
        responses = []
        for origins in ((), (OUTSIDE_ORIGIN,), (UI_ORIGIN, OUTSIDE_ORIGIN)):
            headers = [("cookie", cookie), *(("origin", origin) for origin in origins)]
            responses.append(await self.client.post(NOTES, headers=headers, json=note))
            responses.append(await self.client.post(LOGOUT, headers=headers))
        profile = await self.client.get(SESSION, headers={"origin": UI_ORIGIN, "cookie": cookie})
        # Then
        for response in responses:
            self.assertEqual(response.status_code, 403, response.text)
            self.assertEqual(response.json(), {"detail": "invalid_origin"})
            self.assertEqual(response.headers["cache-control"], "no-store")
            self.assertNotIn("set-cookie", response.headers)
            self.assert_no_cors(response)
        self.assertEqual(self.note_ids(), [])
        self.assertEqual(self.session_rows(), before)
        self.assertEqual(profile.status_code, 200, profile.text)
        self.assertEqual(profile.json(), PROFILE)

    # Тест-кейс: разрешённый Origin не заменяет проверку прав.
    # allureid: e2108c9b-0fdb-4608-bbdf-b0ff804ad95d
    async def test_allowed_feature_write_preserves_permission_checks(self) -> None:
        """Тест-кейс: отправить назначение от администратора и обычного пользователя.

        Ожидается изменение только от администратора и читаемый отказ для сотрудника.
        """
        # Given
        admin = {"origin": UI_ORIGIN, "cookie": self.cookie(1)}
        user = {"origin": UI_ORIGIN, "cookie": self.cookie()}
        # When
        listing = await self.client.get(ADMIN, headers=admin)
        saved = await self.client.put(ASSIGN, headers=admin, json={"enabled_user_ids": [2]})
        personal_before = await self.client.get(PERSONAL, headers=user)
        denied = await self.client.put(ASSIGN, headers=user, json={"enabled_user_ids": []})
        personal_after = await self.client.get(PERSONAL, headers=user)
        # Then
        for response in (listing, saved, denied, personal_before, personal_after):
            self.assert_cors(response)
            self.assertEqual(response.headers["cache-control"], "private, no-store")
        self.assertEqual(listing.status_code, 200, listing.text)
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["enabled_user_ids"], [2])
        self.assertEqual(denied.status_code, 403, denied.text)
        self.assertEqual(denied.json(), {"detail": "forbidden"})
        self.assertEqual(self.assignment_ids(), [2])
        self.assertEqual(personal_before.json(), personal_after.json())
        self.assertIn({"key": KEY, "enabled": True}, personal_after.json()["toggles"])

    def seed_comments(self) -> None:
        self.seed_products()
        with self.database.engine.begin() as connection:
            for store, article in (
                (STORE, "SKU-02"),
                ("south", ARTICLE),
                ("hidden", ARTICLE),
                (STORE, f"{ARTICLE} / XL"),
            ):
                connection.execute(
                    insert(StockItemRecord).values(
                        marketplace="YANDEX MARKET",
                        store_slug=store,
                        article=article,
                        name="Тестовый товар",
                        barcode="",
                    )
                )
            for marketplace, store, article, message in (
                ("YANDEX MARKET", STORE, ARTICLE, "План"),
                ("YANDEX MARKET", "south", ARTICLE, "Юг"),
                ("YANDEX MARKET", "hidden", ARTICLE, "Скрытый"),
                ("YANDEX MARKET", STORE, f"{ARTICLE} / XL", "Размер"),
                ("OZON", STORE, ARTICLE, "Озон"),
            ):
                connection.execute(
                    insert(ProductCommentRecord).values(
                        marketplace=marketplace, store_slug=store, article=article, text=message
                    )
                )

    def comment_headers(self) -> dict[str, str]:
        self.enterContext(
            patch("app.web.routers.product_comments.accessible_stores", return_value=(STORE, "south"))
        )
        self.seed_comments()
        return {"origin": UI_ORIGIN, "cookie": self.cookie(), "accept": "application/json"}

    def comment_texts(self) -> dict[tuple[str, str, str], str]:
        with self.database.engine.connect() as connection:
            return {
                (row.marketplace, row.store_slug, row.article): row.text
                for row in connection.execute(select(ProductCommentRecord))
            }

    # Тест-кейс: чтение комментариев разрешённых магазинов.
    # allureid: 420d4da7-c39e-4637-881e-2965b9356793
    async def test_yandex_comments_read(self) -> None:
        """Тест-кейс: чтение комментариев разрешённых магазинов.

        Ожидается, что GET возвращает записи Яндекса из доступной области.
        """
        # Given
        headers = self.comment_headers()
        # When
        response = await self.client.get(PROXY_COMMENTS, headers=headers)
        # Then
        self.assertEqual(response.status_code, 200, response.text)
        self.assert_cors(response)
        self.assertEqual(response.headers["cache-control"], "private, no-store")
        self.assertEqual(
            {(row["store_slug"], row["article"]): row["text"] for row in response.json()["comments"]},
            {(STORE, ARTICLE): "План", ("south", ARTICLE): "Юг", (STORE, f"{ARTICLE} / XL"): "Размер"},
        )

    # Тест-кейс: замена записи по точному ключу.
    # allureid: 374eabd0-834c-45ce-9c40-970c0a319e43
    async def test_yandex_comments_replace(self) -> None:
        """Тест-кейс: замена записи по точному ключу.

        Ожидается, что каждый PUT возвращает сохранённый текст и меняет только одну запись.
        """
        # Given
        headers = self.comment_headers()
        before = self.comment_texts()
        # When
        first = await self.client.put(PROXY_COMMENTS, headers=headers, json=COMMENT | {"text": "Первый"})
        second = await self.client.put(
            PROXY_COMMENTS, headers=headers, json=COMMENT | {"text": "Второй\r\nПлан"}
        )
        read = await self.client.get(PROXY_COMMENTS, headers=headers)
        # Then
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json(), COMMENT | {"text": "Первый"})
        self.assertEqual(second.status_code, 200, second.text)
        saved = COMMENT | {"text": "Второй\nПлан"}
        self.assertEqual(second.json(), saved)
        self.assertEqual(read.status_code, 200, read.text)
        self.assertEqual(
            [
                row
                for row in read.json()["comments"]
                if row["article"] == ARTICLE and row["store_slug"] == STORE
            ],
            [saved],
        )
        self.assertEqual(self.comment_texts(), before | {("YANDEX MARKET", STORE, ARTICLE): saved["text"]})

    # Тест-кейс: preflight записи комментария.
    # allureid: 220af1f6-bf68-4d43-9d5a-ca96eff5d1c0
    async def test_yandex_comments_preflight(self) -> None:
        """Тест-кейс: preflight записи комментария.

        Ожидается, что точный Origin получает 204 без создания сессии.
        """
        # Given
        self.seed_comments()
        before = self.comment_texts()
        # When
        response = await self.preflight(PROXY_COMMENTS, "PUT")
        # Then
        self.assertEqual(response.status_code, 204, response.text)
        self.assert_preflight(response, "PUT")
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(
            {value.strip().lower() for value in response.headers["vary"].split(",")},
            {"origin", "access-control-request-method", "access-control-request-headers"},
        )
        self.assertEqual(self.session_rows(), [])
        self.assertEqual(self.comment_texts(), before)

    # Тест-кейс: неподдерживаемые методы комментариев.
    # allureid: c40f15ab-2313-4973-866f-1c535ed13a94
    async def test_yandex_comments_unsupported_methods(self) -> None:
        """Тест-кейс: неподдерживаемые методы комментариев.

        Ожидается, что POST и DELETE получают 404 без CORS.
        """
        # Given
        headers = self.comment_headers()
        before = self.comment_texts()
        # When
        responses = [
            await self.client.post(PROXY_COMMENTS, headers=headers, json=COMMENT),
            await self.preflight(PROXY_COMMENTS, "POST"),
        ]
        read = await self.client.get(PROXY_COMMENTS, headers=headers)
        # Then
        self.assertEqual(read.status_code, 200, read.text)
        self.assertIn(COMMENT, read.json()["comments"])
        for response in responses:
            self.assertEqual(response.status_code, 404, response.text)
            self.assertEqual(response.json(), {"detail": "not_found"})
            self.assert_no_cors(response)
        self.assertEqual(self.comment_texts(), before)

    # Тест-кейс: импорт комментариев через прокси.
    # allureid: 44c0a341-edc6-4670-b321-31543adb15d7
    async def test_yandex_comments_import_outside_proxy(self) -> None:
        """Тест-кейс: импорт комментариев через прокси.

        Ожидается, что POST импорта получает 404 без CORS.
        """
        # Given
        headers = self.comment_headers()
        before = self.comment_texts()
        new = COMMENT | {"article": "SKU-02"}
        # When
        response = await self.client.post(
            PROXY_COMMENTS + "/import", headers=headers, json={"comments": [new]}
        )
        read = await self.client.get(PROXY_COMMENTS, headers=headers)
        # Then
        self.assertEqual(read.status_code, 200, read.text)
        self.assertNotIn(new["article"], {row["article"] for row in read.json()["comments"]})
        self.assertEqual(response.status_code, 404, response.text)
        self.assertEqual(response.json(), {"detail": "not_found"})
        self.assert_no_cors(response)
        self.assertEqual(self.comment_texts(), before)

    # Тест-кейс: запись с постороннего Origin.
    # allureid: ca0481bc-414d-44dc-8d43-f0f2bb0d5675
    async def test_yandex_comments_foreign_origin(self) -> None:
        """Тест-кейс: запись с постороннего Origin.

        Ожидается, что preflight и PUT получают 403 без CORS.
        """
        # Given
        headers = self.comment_headers() | {"origin": OUTSIDE_ORIGIN}
        before = self.comment_texts()
        # When
        preflight = await self.preflight(PROXY_COMMENTS, "PUT", origin=OUTSIDE_ORIGIN)
        response = await self.client.put(PROXY_COMMENTS, headers=headers, json=COMMENT | {"text": "Новый"})
        # Then
        self.assertEqual(preflight.status_code, 403, preflight.text)
        self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(response.json(), {"detail": "invalid_origin"})
        self.assert_no_cors(preflight)
        self.assert_no_cors(response)
        self.assertEqual(self.comment_texts(), before)

    # Тест-кейс: чтение и запись с истёкшей сессией.
    # allureid: 164291a8-8ef9-4716-8d11-03c45cc91b20
    async def test_yandex_comments_expired_session(self) -> None:
        """Тест-кейс: чтение и запись с истёкшей сессией.

        Ожидается, что оба запроса получают JSON 401 с CORS.
        """
        # Given
        headers = self.comment_headers()
        before = self.comment_texts()
        self.now += timedelta(days=90)
        # When
        read = await self.client.get(PROXY_COMMENTS, headers=headers)
        write = await self.client.put(PROXY_COMMENTS, headers=headers, json=COMMENT | {"text": "Новый"})
        # Then
        for response in (read, write):
            self.assertEqual(response.status_code, 401, response.text)
            self.assertEqual(response.json(), {"ok": False, "error": "Требуется вход в систему"})
            self.assert_cors(response)
        self.assertEqual(self.comment_texts(), before)

    # Тест-кейс: запись в недоступный магазин.
    # allureid: 926488b2-7c6e-4adb-b14c-af7c2dd04aae
    async def test_yandex_comments_inaccessible_store(self) -> None:
        """Тест-кейс: запись в недоступный магазин.

        Ожидается, что PUT получает 403 и оставляет запись прежней.
        """
        # Given
        headers = self.comment_headers()
        before = self.comment_texts()
        # When
        response = await self.client.put(
            PROXY_COMMENTS, headers=headers, json=COMMENT | {"store_slug": "hidden", "text": "Новый"}
        )
        # Then
        self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(response.json(), {"detail": "forbidden"})
        self.assertEqual(self.comment_texts(), before)

    # Тест-кейс: запись для отсутствующего товара.
    # allureid: e1f09e99-da71-43d0-be7d-4cef88fc3547
    async def test_yandex_comments_missing_article(self) -> None:
        """Тест-кейс: запись для отсутствующего товара.

        Ожидается, что PUT получает 404 и запись не появляется.
        """
        # Given
        headers = self.comment_headers()
        before = self.comment_texts()
        # When
        response = await self.client.put(
            PROXY_COMMENTS, headers=headers, json=COMMENT | {"article": "MISSING-01"}
        )
        read = await self.client.get(PROXY_COMMENTS, headers=headers)
        # Then
        self.assertEqual(response.status_code, 404, response.text)
        self.assertEqual(response.json(), {"detail": "not_found"})
        self.assertEqual(read.status_code, 200, read.text)
        self.assertNotIn("MISSING-01", {row["article"] for row in read.json()["comments"]})
        self.assertEqual(self.comment_texts(), before)

    # Тест-кейс: запись текста длиннее лимита.
    # allureid: dbd99c52-cd69-4a7e-af68-5b960c2d9bf3
    async def test_yandex_comments_text_limit(self) -> None:
        """Тест-кейс: запись текста длиннее лимита.

        Ожидается, что PUT получает 422 с ошибкой поля text и оставляет запись прежней.
        """
        # Given
        headers = self.comment_headers()
        before = self.comment_texts()
        # When
        response = await self.client.put(PROXY_COMMENTS, headers=headers, json=COMMENT | {"text": "а" * 481})
        # Then
        self.assertEqual(response.status_code, 422, response.text)
        self.assertIn("text", response.json()["detail"][0]["loc"])
        self.assertEqual(self.comment_texts(), before)

    # Тест-кейс: очистка комментария и последующий импорт.
    # allureid: d8550198-27ae-4574-80c6-4771c47ef007
    async def test_yandex_comments_clear_and_import(self) -> None:
        """Тест-кейс: очистка комментария и последующий импорт.

        Ожидается, что пустая строка сохраняется в обоих чтениях и защищена от импорта.
        """
        # Given
        headers = self.comment_headers()
        legacy_headers = {"cookie": headers["cookie"], "accept": "application/json"}
        cleared = COMMENT | {"text": ""}
        # When
        write = await self.client.put(PROXY_COMMENTS, headers=headers, json=cleared)
        imported = await self.client.post(
            YANDEX_COMMENTS + "/import", headers=legacy_headers, json={"comments": [COMMENT]}
        )
        reads = [
            await self.client.get(PROXY_COMMENTS, headers=headers),
            await self.client.get(YANDEX_COMMENTS, headers=legacy_headers),
        ]
        # Then
        self.assertEqual(write.status_code, 200, write.text)
        self.assertEqual(write.json(), cleared)
        self.assertEqual(imported.status_code, 200, imported.text)
        self.assertEqual(imported.json(), {"accepted": []})
        for read in reads:
            self.assertEqual(read.status_code, 200, read.text)
            self.assertIn(cleared, read.json()["comments"])

    # Тест-кейс: preflight с неподдерживаемым заголовком.
    # allureid: c203c7e2-d2d3-43f9-a6d5-211e28a84902
    async def test_yandex_comments_preflight_unsupported_header(self) -> None:
        """Тест-кейс: preflight с неподдерживаемым заголовком.

        Ожидается, что preflight получает 403 без CORS.
        """
        # Given
        self.seed_comments()
        before = self.comment_texts()
        # When
        response = await self.preflight(
            PROXY_COMMENTS, "PUT", headers="content-type, x-checkstock-outside-contract"
        )
        # Then
        self.assertEqual(response.status_code, 403, response.text)
        self.assert_no_cors(response)
        self.assertNotIn("set-cookie", response.headers)
        self.assertEqual(self.comment_texts(), before)
