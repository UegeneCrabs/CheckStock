import unittest
from collections.abc import Awaitable, Callable, Sequence
from contextlib import AsyncExitStack
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import ClassVar
from unittest.mock import patch
from urllib.parse import urlsplit

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from pydantic import SecretStr
from sqlalchemy import insert, select, update
from sqlalchemy.exc import OperationalError

import app.container as container_module
from app.access.auth import SESSION_COOKIE
from app.access.security import Pbkdf2PasswordService
from app.application.identity import IdentityService
from app.config import MIN_PBKDF2_ITERATIONS, settings
from app.container import ApplicationContainer
from app.core.constants import UI_AUTH, UI_ECONOMICS
from app.core.feature_toggles import FEATURE_TOGGLES, FeatureToggleDefinition
from app.dto.identity import CreateUserCommand, PasswordHashRequest, UserActiveChange, UserId
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_resources import AsyncResources
from app.infrastructure.database import database_for_path
from app.infrastructure.feature_toggles_orm import FeatureToggleAssignmentRecord
from app.infrastructure.orm import OrmBase, SessionRecord, UserRecord
from app.main import create_app

UI_ORIGIN = "https://ui.checkstock.test"
MAIN_ORIGIN = "https://checkstock.test"
PERSONAL = "/api/ui/feature-toggles"
ADMIN = "/api/admin/feature-toggles"
ALPHA = f"{ADMIN}/alpha"
PROXY = UI_ECONOMICS.proxy_prefix
PASSWORD = "feature-toggle-test-password"
USERS = (
    (1, "Администратор", "admin", True),
    (2, "Пользователь A", "a", True),
    (3, "Пользователь B", "b", True),
    (4, "Пользователь 4", "inactive", False),
)
USER_VIEWS = [
    {"id": user_id, "full_name": name, "login": login, "is_active": active}
    for user_id, name, login, active in USERS
]
ALPHA_VIEW = {"key": "alpha", "name": "Alpha", "description": "Описание Alpha", "page": "Остатки"}
FAULT = "private SQL diagnostic feature-toggle test"


class FeatureToggleHttpTests(unittest.IsolatedAsyncioTestCase):
    password_hash: ClassVar[str]

    @classmethod
    def setUpClass(cls) -> None:
        request = PasswordHashRequest(password=SecretStr(PASSWORD))
        cls.password_hash = Pbkdf2PasswordService(MIN_PBKDF2_ITERATIONS).hash(request).root

    async def asyncSetUp(self) -> None:
        self.path = Path(self.enterContext(TemporaryDirectory())) / "feature-toggles-http.sqlite3"
        self.database = database_for_path(self.path)
        self.addCleanup(self.database.dispose)
        ui_settings = settings.model_copy(update={"ui_origin": UI_ORIGIN, "legacy_origin": MAIN_ORIGIN})
        self.enterContext(patch("app.web.middleware.settings", ui_settings))
        self.enterContext(patch("app.web.session_cookie.settings", ui_settings))
        self._use_definitions(FeatureToggleDefinition(**ALPHA_VIEW))

        resources = await self.enterAsyncContext(AsyncExitStack())
        application = await self._application(resources)
        self.identity: IdentityService = application.state.container.identity
        self.assignment_table = table_for(FeatureToggleAssignmentRecord)
        tables = [table_for(UserRecord), table_for(SessionRecord), self.assignment_table]
        OrmBase.metadata.create_all(self.database.engine, tables=tables)
        now = datetime.now(UTC)
        for expected_id, name, login, active in USERS:
            user = self.identity.create_user(
                CreateUserCommand(
                    full_name=name,
                    login=login,
                    google_email=f"{login}@example.test",
                    password_hash=self.password_hash,
                    created_at=now,
                )
            )
            self.assertEqual(user.root, expected_id)
            if not active:
                self.identity.set_active(UserActiveChange(user_id=expected_id, is_active=False))
        self._seed_assignments(2)
        self.client = await resources.enter_async_context(self._client(application))

    def _use_definitions(self, *definitions: FeatureToggleDefinition) -> None:
        config = replace(FEATURE_TOGGLES, definitions=definitions)
        self.enterContext(patch.object(container_module, "FEATURE_TOGGLES", config))

    async def _application(self, resources: AsyncExitStack) -> FastAPI:
        application = create_app(ApplicationContainer(lambda: self.path))
        database = AsyncDatabase(url="", path=self.path)
        application.state.async_resources = await resources.enter_async_context(
            AsyncResources(database=database)
        )
        return application

    @staticmethod
    def _client(application: FastAPI) -> AsyncClient:
        return AsyncClient(
            transport=ASGITransport(app=application),
            base_url=MAIN_ORIGIN,
            follow_redirects=False,
        )

    def _seed_assignments(self, user_id: int) -> None:
        with self.database.engine.begin() as connection:
            connection.execute(insert(self.assignment_table).values(feature_key="alpha", user_id=user_id))

    def _clear_assignments(self) -> None:
        with self.database.engine.begin() as connection:
            connection.execute(
                self.assignment_table.delete().where(self.assignment_table.c.feature_key == "alpha")
            )

    def _assert_assignments(self, expected: list[int]) -> None:
        table = self.assignment_table
        with self.database.engine.connect() as connection:
            actual: Sequence[int] = connection.scalars(
                select(table.c.user_id).where(table.c.feature_key == "alpha").order_by(table.c.user_id)
            ).all()
        self.assertEqual(actual, expected)

    def _token(self, user_id: int = 1) -> str:
        return self.identity.start_session(UserId(user_id)).value

    def _set_expired(self, token: str) -> None:
        with self.database.engine.begin() as connection:
            connection.execute(
                update(SessionRecord)
                .where(SessionRecord.token == token)
                .values(expires_at=(datetime.now(UTC) - timedelta(days=1)).isoformat())
            )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        client: AsyncClient | None = None,
        token: str = "",
        cookie_name: str = SESSION_COOKIE,
        origin: tuple[str, ...] = (UI_ORIGIN,),
        host: tuple[str, ...] = (),
        destination: str = MAIN_ORIGIN,
        payload: object = None,
        content: str | bytes | None = None,
        form: dict[str, str] | None = None,
    ) -> Response:
        cookie = f"{cookie_name}={token}" if token else ""
        headers = [("Accept", "application/json"), ("Cookie", cookie)]
        headers.extend(("Origin", value) for value in origin)
        headers.extend(("Host", value) for value in host)
        if content is not None:
            headers.append(("Content-Type", "application/json"))
        return await (client or self.client).request(
            method,
            destination + path,
            headers=headers,
            json=payload,
            content=content,
            data=form,
        )

    async def _login_ui(self, login: str) -> str:
        response = await self._request(
            "POST", UI_AUTH.login_path, payload={"login": login, "password": PASSWORD}
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.cookies[SESSION_COOKIE]

    async def _login_main(self) -> str:
        response = await self._request(
            "POST",
            "/login",
            destination=MAIN_ORIGIN,
            form={"login": "admin", "password": PASSWORD},
        )
        self.assertEqual(response.status_code, 303, response.text)
        return response.cookies[SESSION_COOKIE]

    def _assert_response(self, response: Response, status: int, cache_control: str) -> None:
        self.assertEqual(response.status_code, status, response.text)
        self.assertEqual(response.headers.get("Cache-Control"), cache_control)
        self.assertIn("application/json", response.headers["Content-Type"])

    def _assert_no_catalog(self, response: Response) -> None:
        body = response.json()
        self.assertIsInstance(body, dict)
        self.assertNotIn("users", body)
        self.assertNotIn("toggles", body)

    def _assert_personal(self, response: Response, enabled: bool) -> None:
        self._assert_response(response, 200, "private, no-store")
        body = response.json()
        self.assertEqual(body, {"toggles": [{"key": "alpha", "enabled": enabled}]})
        self.assertIs(body["toggles"][0]["enabled"], enabled)

    # Тест-кейс: персональные флаги из сессии обычного пользователя.
    # allureid: 5cd213f2-dc41-404b-9639-b5c1ad204b3a
    async def test_personal_uses_logged_in_user(self) -> None:
        """Тест-кейс: получить alpha после входа A.

        Ожидается 200 и персональное значение true.
        """
        # Given
        token = await self._login_ui("a")
        # When
        response = await self._request("GET", PERSONAL, token=token)
        # Then
        self._assert_personal(response, True)

    # Тест-кейс: администратор читает безопасный каталог.
    # allureid: 0f9916f3-8c5f-4713-a67b-a427942eb835
    async def test_admin_list_contains_only_safe_user_fields(self) -> None:
        """Тест-кейс: запросить административный каталог от ID 1.

        Ожидается 200, назначения и только публичные поля пользователей.
        """
        # Given
        token = await self._login_ui("admin")
        # When
        response = await self._request("GET", PROXY + ADMIN, token=token)
        # Then
        self._assert_response(response, 200, "private, no-store")
        catalog = response.json()
        self.assertEqual(set(catalog), {"users", "toggles"})
        self.assertCountEqual(catalog["users"], USER_VIEWS)
        for user in catalog["users"]:
            self.assertIs(type(user["is_active"]), bool)
        self.assertEqual(catalog["toggles"], [{**ALPHA_VIEW, "enabled_user_ids": [2]}])

    # Тест-кейс: администратор фиксирует назначение.
    # allureid: d17acbce-f29b-4469-b523-1c5d16031748
    async def test_admin_replaces_assignments_with_matching_origin(self) -> None:
        """Тест-кейс: сохранить alpha=[2] от ID 1.

        Ожидается 200, определение alpha и записанное назначение.
        """
        # Given
        token = await self._login_ui("admin")
        self._clear_assignments()
        # When
        response = await self._request("PUT", PROXY + ALPHA, token=token, payload={"enabled_user_ids": [2]})
        # Then
        self._assert_response(response, 200, "private, no-store")
        self.assertEqual(response.json(), {**ALPHA_VIEW, "enabled_user_ids": [2]})
        self._assert_assignments([2])

    # Тест-кейс: обычный пользователь не читает административный каталог.
    # allureid: 68e6e004-b237-4f2b-92f2-a0754f2e979b
    async def test_admin_list_forbids_ordinary_user(self) -> None:
        """Тест-кейс: прочитать административный каталог с сессией A.

        Ожидается 403 без административных данных.
        """
        # Given
        token = await self._login_ui("a")
        # When
        response = await self._request("GET", ADMIN, token=token)
        # Then
        self._assert_response(response, 403, "private, no-store")
        self._assert_no_catalog(response)

    # Тест-кейс: обычный пользователь не меняет назначения.
    # allureid: c6733097-496d-4739-84a9-7ba3ae63d1df
    async def test_admin_write_forbids_ordinary_user(self) -> None:
        """Тест-кейс: убрать назначение alpha с сессией A.

        Ожидается 403 и прежний список назначений.
        """
        # Given
        token = await self._login_ui("a")
        # When
        response = await self._request("PUT", ALPHA, token=token, payload={"enabled_user_ids": []})
        # Then
        self._assert_response(response, 403, "private, no-store")
        self._assert_no_catalog(response)
        self._assert_assignments([2])

    # Тест-кейс: после реактивации флаг читается только с новой сессией.
    # allureid: c992d6fb-6dd2-41bf-82c8-a5b0dac5fb48
    async def test_reactivation_preserves_assignment_and_requires_fresh_login(self) -> None:
        """Тест-кейс: деактивировать и реактивировать A с назначенным alpha.

        Ожидается 401 для прежней cookie и alpha:true после нового входа.
        """
        # Given
        old_token = await self._login_ui("a")
        self.identity.set_active(UserActiveChange(user_id=2, is_active=False))
        self.identity.set_active(UserActiveChange(user_id=2, is_active=True))
        new_token = await self._login_ui("a")
        # When
        old_response = await self._request("GET", PERSONAL, token=old_token)
        new_response = await self._request("GET", PERSONAL, token=new_token)
        # Then
        self._assert_response(old_response, 401, "no-store")
        self._assert_personal(new_response, True)

    # Тест-кейс: чтение по прямому и проксированному UI-пути.
    async def _personal_ui_path(self, path: str) -> None:
        """Тест-кейс: прочитать персональные флаги с Origin React на основном хосте.

        Ожидается 200, верный alpha и запрет кеширования.
        """
        # Given
        token = self._token(2)
        # When
        response = await self._request("GET", path, token=token)
        # Then
        self._assert_personal(response, True)

    def _assert_rejected_with_unchanged_assignments(
        self, response: Response, status: int, cache_control: str
    ) -> None:
        self._assert_response(response, status, cache_control)
        self._assert_no_catalog(response)
        self._assert_assignments([2])

    # Тест-кейс: прежняя React-cookie не даёт прав на запись.
    # allureid: 99a64aa5-30e1-4aaf-b7e8-b062dc54d512
    async def test_retired_ui_cookie_cannot_authorize_write(self) -> None:
        """Тест-кейс: отправить прежнюю React-cookie на канонический Host с точным Origin.

        Ожидается 401 и прежний список назначений.
        """
        # Given
        token = self._token()
        # When
        response = await self._request(
            "PUT",
            ALPHA,
            token=token,
            cookie_name="__Host-paketa_ui_session",
            payload={"enabled_user_ids": []},
        )
        # Then
        self._assert_rejected_with_unchanged_assignments(response, 401, "no-store")

    # Тест-кейс: запись назначения требует точный Origin React.
    # allureid: 18103167-f361-49bd-8332-c1f17d77060d
    async def test_main_origin_cannot_access_direct_admin_write(self) -> None:
        """Тест-кейс: писать по прямому пути с Origin основного сайта.

        Ожидается 403 и прежний список назначений.
        """
        # Given
        token = await self._login_main()
        # When
        response = await self._request(
            "PUT",
            ALPHA,
            token=token,
            cookie_name=SESSION_COOKIE,
            origin=(MAIN_ORIGIN,),
            destination=MAIN_ORIGIN,
            payload={"enabled_user_ids": []},
        )
        # Then
        self._assert_rejected_with_unchanged_assignments(response, 403, "no-store")

    # Тест-кейс: маршрут React API закрыт на хосте поддомена.
    # allureid: fcac2912-a01e-4d20-b33e-d7d19b7e90c2
    async def test_ui_host_cannot_access_proxied_admin_list(self) -> None:
        """Тест-кейс: запрашивать каталог через proxy на чужом хосте.

        Ожидается 404 и отсутствие данных.
        """
        # Given
        token = self._token()
        # When
        response = await self._request("GET", PROXY + ADMIN, token=token, destination=UI_ORIGIN)
        # Then
        self._assert_response(response, 404, "no-store")
        self._assert_no_catalog(response)

    # Тест-кейс: запись с двумя заголовками Host.
    # allureid: 2a5a4425-8a01-4b5a-803e-dc0b6ac7fb83
    async def test_duplicate_host_blocks_write(self) -> None:
        """Тест-кейс: два Host с действующей React-cookie.

        Ожидается 404 и прежний список назначений.
        """
        # Given
        token = self._token()
        hosts = (urlsplit(UI_ORIGIN).netloc, urlsplit(MAIN_ORIGIN).netloc)
        # When
        response = await self._request(
            "PUT", ALPHA, token=token, host=hosts, payload={"enabled_user_ids": []}
        )
        # Then
        self._assert_rejected_with_unchanged_assignments(response, 404, "no-store")

    # Тест-кейс: неверный набор заголовков Origin при сохранении.
    async def _assert_origin_denied(self, origin: tuple[str, ...]) -> None:
        """Тест-кейс: вызвать запись с неправильным Origin и действующей React-cookie.

        Ожидается 403 и прежний список назначений.
        """
        # Given
        token = self._token()
        # When
        response = await self._request(
            "PUT", ALPHA, token=token, origin=origin, payload={"enabled_user_ids": []}
        )
        # Then
        self._assert_rejected_with_unchanged_assignments(response, 403, "no-store")

    # Тест-кейс: в URL записи присутствует лишний сегмент.
    # allureid: 73963ac3-616b-46c6-94a6-f8a7f677b460
    async def test_extra_path_segment_is_rejected(self) -> None:
        """Тест-кейс: вызвать сохранение по ALPHA/extra.

        Ожидается 404 и прежний список назначений.
        """
        # Given
        token = self._token()
        # When
        response = await self._request("PUT", ALPHA + "/extra", token=token, payload={"enabled_user_ids": []})
        # Then
        self._assert_rejected_with_unchanged_assignments(response, 404, "no-store")

    # Тест-кейс: пустой реестр оставляет безопасный список пользователей.
    # allureid: aa70602d-ad82-4bc5-89cf-1d04fde5981e
    async def test_empty_registry_returns_users_and_no_toggles(self) -> None:
        """Тест-кейс: запросить каталог при нуле определений.

        Ожидается 200, пользователи и пустой список флагов.
        """
        # Given
        token = self._token()
        self._use_definitions()
        # When
        response = await self._request("GET", ADMIN, token=token)
        # Then
        self._assert_response(response, 200, "private, no-store")
        self.assertEqual(response.json()["toggles"], [])
        self.assertCountEqual(response.json()["users"], USER_VIEWS)

    # Тест-кейс: query не определяет личность получателя флага.
    # allureid: 3aa3c58b-66fa-488f-99b6-4a45def5cf54
    async def test_query_cannot_read_other_users_toggles(self) -> None:
        """Тест-кейс: B запрашивает ?user_id=2, alpha назначен только A.

        Ожидается 200 с alpha:false для текущей сессии.
        """
        # Given
        token = self._token(3)
        # When
        response = await self._request("GET", PERSONAL + "?user_id=2", token=token)
        # Then
        self._assert_personal(response, False)

    # Тест-кейс: неизвестный ключ зарегистрированного формата.
    # allureid: dd40fd05-2b64-45dd-b381-afcc7a302a0c
    async def test_unknown_feature_key_returns_404(self) -> None:
        """Тест-кейс: попытаться сохранить отсутствующий в реестре ключ.

        Ожидается 404 и прежний список назначений.
        """
        # Given
        token = self._token()
        # When
        response = await self._request(
            "PUT", f"{ADMIN}/missing", token=token, payload={"enabled_user_ids": [3]}
        )
        # Then
        self._assert_rejected_with_unchanged_assignments(response, 404, "private, no-store")

    # Тест-кейс: неверный формат ключа.
    # allureid: c05da2d9-23fc-44c5-956f-9a7156dec32e
    async def test_invalid_key_format_returns_422(self) -> None:
        """Тест-кейс: попытаться сохранить ключ UPPER.

        Ожидается 422 и прежний список назначений.
        """
        # Given
        token = self._token()
        # When
        response = await self._request(
            "PUT", f"{ADMIN}/UPPER", token=token, payload={"enabled_user_ids": [3]}
        )
        # Then
        self._assert_rejected_with_unchanged_assignments(response, 422, "private, no-store")

    # Тест-кейс: синтаксически невалидный JSON.
    # allureid: 31052d7d-3b77-4866-b0f6-58133b90c293
    async def test_malformed_json_is_rejected(self) -> None:
        """Тест-кейс: отправить незаконченный JSON как application/json.

        Ожидается 422 и прежний список назначений.
        """
        # Given
        token = self._token()
        # When
        response = await self._request("PUT", ALPHA, token=token, content="{")
        # Then
        self._assert_rejected_with_unchanged_assignments(response, 422, "private, no-store")

    # Тест-кейс: невалидный UTF‑8 в теле JSON.
    # allureid: 8e07859b-5063-45f9-8699-db71bcbd0a42
    async def test_invalid_json_encoding_is_rejected(self) -> None:
        """Тест-кейс: отправить JSON со строкой в недопустимой кодировке.

        Ожидается JSON 422 и прежний список назначений.
        """
        # Given
        token = self._token()
        content = b'{"enabled_user_ids":["\xff"]}'
        # When
        response = await self._request("PUT", ALPHA, token=token, content=content)
        # Then
        self._assert_rejected_with_unchanged_assignments(response, 422, "private, no-store")

    # Тест-кейс: неподдерживаемый метод на разрешённом пути.
    # allureid: 2094e17c-ba84-4e97-94d9-a1a0831c0c68
    async def test_unsupported_method_returns_405(self) -> None:
        """Тест-кейс: вызвать POST на разрешённом пути записи.

        Ожидается 405 и прежний список назначений.
        """
        # Given
        token = self._token()
        # When
        response = await self._request("POST", ALPHA, token=token, payload={"enabled_user_ids": []})
        # Then
        self._assert_rejected_with_unchanged_assignments(response, 405, "private, no-store")

    # Тест-кейс: отказ SQL не раскрывает детали и целиком откатывает замену.
    # allureid: 8a04b2f0-2d17-482d-8e81-d6240d790196
    async def test_storage_failure_is_sanitized_and_preserves_assignments(self) -> None:
        """Тест-кейс: БД прерывает вставку при записи ожидаемого пользователя.

        Ожидается обобщённый JSON 500, приватный кеш и прежний список.
        """
        # Given
        token = self._token()
        with self.database.engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TRIGGER reject_test_assignment BEFORE INSERT ON feature_toggle_users "
                f"WHEN NEW.user_id = 3 BEGIN SELECT RAISE(ABORT, '{FAULT}'); END"
            )
        # When
        response = await self._request("PUT", ALPHA, token=token, payload={"enabled_user_ids": [3]})
        # Then
        self.assertNotIn(FAULT, response.text)
        self.assertNotIn("feature_toggle_users", response.text)
        self.assertNotIn("traceback", response.text.lower())
        self._assert_rejected_with_unchanged_assignments(response, 500, "private, no-store")

        with patch.object(AsyncDatabase, "transaction", side_effect=TimeoutError(FAULT)):
            unavailable = await self._request("PUT", ALPHA, token=token, payload={"enabled_user_ids": [3]})
        self.assertNotIn(FAULT, unavailable.text)
        self._assert_rejected_with_unchanged_assignments(unavailable, 500, "private, no-store")

    # Тест-кейс: отказ БД при поиске пользователя по UI-сессии.
    # allureid: c3531f77-66f2-4701-812d-90e7ce771c1d
    async def test_session_storage_failure_is_sanitized(self) -> None:
        """Тест-кейс: запись прерывается при обращении к хранилищу сессий.

        Ожидается обобщённый JSON 500, запрет кеширования и прежний список.
        """
        # Given
        token = self._token()
        failure = OperationalError(None, None, RuntimeError(FAULT))
        # When
        with patch.object(self.identity, "user_for_token", side_effect=failure):
            response = await self._request(
                "PUT", PROXY + ALPHA, token=token, payload={"enabled_user_ids": [3]}
            )
        # Then
        self._assert_rejected_with_unchanged_assignments(response, 500, "no-store")
        self.assertEqual(response.json(), {"detail": "feature_toggle_storage_error"})

    # Тест-кейс: статус валидации для тела запроса.
    async def _assert_invalid_payload(self, payload: object) -> None:
        """Тест-кейс: послать некорректное тело с действующей сессией ID 1.

        Ожидается 422 и прежний список назначений.
        """
        # Given
        token = self._token()
        # When
        response = await self._request("PUT", ALPHA, token=token, payload=payload)
        # Then
        self._assert_rejected_with_unchanged_assignments(response, 422, "private, no-store")

    # Тест-кейс: изоляция и сохранение назначений в новом приложении.
    # allureid: 86f0b22d-1224-4b23-bacd-745f1af7a8ec
    async def test_full_cycle_across_new_application(self) -> None:
        """Тест-кейс: включить alpha для A, открыть ту же БД новой сборкой и снять alpha.

        Ожидается true для A, false для B и false для A после снятия.
        """
        # Given
        admin = await self._login_ui("admin")
        user_a = await self._login_ui("a")
        user_b = await self._login_ui("b")
        self._clear_assignments()
        # When
        written = await self._request("PUT", ALPHA, token=admin, payload={"enabled_user_ids": [2]})
        self._assert_response(written, 200, "private, no-store")
        async with AsyncExitStack() as resources:
            replacement = await self._application(resources)
            client = await resources.enter_async_context(self._client(replacement))
            enabled = await self._request("GET", PERSONAL, client=client, token=user_a)
            isolated = await self._request("GET", PERSONAL, client=client, token=user_b)
            removed = await self._request(
                "PUT", ALPHA, client=client, token=admin, payload={"enabled_user_ids": []}
            )
            disabled = await self._request("GET", PERSONAL, client=client, token=user_a)
        # Then
        self._assert_personal(enabled, True)
        self._assert_personal(isolated, False)
        self._assert_response(removed, 200, "private, no-store")
        self._assert_personal(disabled, False)
        self._assert_assignments([])

    # Тест-кейс: запрос без действующей UI-сессии не раскрывает флаги и не меняет назначений.
    async def _assert_session_denied(self, method: str, path: str, session: str) -> None:
        """Тест-кейс: запросить маршрут флагов с заданным состоянием сессии.

        Ожидается 401, отсутствие данных, запрет кеширования и сохранённое назначение.
        """
        # Given
        if session == "missing":
            token = ""
        elif session == "unknown":
            token = "unknown-session-token-for-feature-toggles"
        elif session == "inactive":
            token = self._token(4)
        else:
            token = await self._login_ui("admin")
            if session == "expired":
                self._set_expired(token)
            elif session == "revoked":
                logout = await self._request("POST", UI_AUTH.logout_path, token=token)
                self.assertEqual(logout.status_code, 204, logout.text)
        # When
        payload: object = {"enabled_user_ids": []} if method == "PUT" else None
        response = await self._request(method, path, token=token, payload=payload)
        # Then
        self._assert_rejected_with_unchanged_assignments(response, 401, "no-store")


def _session_test(
    method: str, path: str, session: str
) -> Callable[[FeatureToggleHttpTests], Awaitable[None]]:
    async def test(self: FeatureToggleHttpTests) -> None:
        await self._assert_session_denied(method, path, session)

    test.__doc__ = FeatureToggleHttpTests._assert_session_denied.__doc__
    return test


SESSION_CASES = (
    # allureid: 25a76177-bd0f-43fd-aeaa-c6ed1122a11a
    ("personal_missing_session", "GET", PERSONAL, "missing"),
    # allureid: 7742b547-f862-44cb-935c-29ec9ed973ce
    ("personal_unknown_session", "GET", PERSONAL, "unknown"),
    # allureid: 417806ea-4603-412b-8670-e0dad50aab09
    ("personal_expired_session", "GET", PERSONAL, "expired"),
    # allureid: 590262ad-2fe1-4f50-9e6e-90d3e20e11d2
    ("personal_revoked_session", "GET", PERSONAL, "revoked"),
    # allureid: e27b4c82-23e1-4820-89dd-57b63a4f30b1
    ("personal_inactive_session", "GET", PERSONAL, "inactive"),
    # allureid: 4b79d4d5-4173-43ee-a60e-b1c72ac28231
    ("admin_get_missing_session", "GET", ADMIN, "missing"),
    # allureid: b5ca7b5a-b4fc-4a1f-a616-ffa325c888b6
    ("admin_get_unknown_session", "GET", ADMIN, "unknown"),
    # allureid: 6bd288d4-9414-4538-be50-05bdd0c6adf1
    ("admin_get_expired_session", "GET", ADMIN, "expired"),
    # allureid: 15ec97b9-909d-4e07-884f-9d993d7174cf
    ("admin_get_revoked_session", "GET", ADMIN, "revoked"),
    # allureid: a9c2efc5-f229-43a2-9dd0-58c51c8d3fe9
    ("admin_get_inactive_session", "GET", ADMIN, "inactive"),
    # allureid: 629a72d2-753f-48ea-b05a-54f7542b74ea
    ("admin_put_missing_session", "PUT", ALPHA, "missing"),
    # allureid: e20b4a11-1255-4a12-bc20-0e3ef5b49f4b
    ("admin_put_unknown_session", "PUT", ALPHA, "unknown"),
    # allureid: 98402fb4-c908-49bb-a073-074f953a9c89
    ("admin_put_expired_session", "PUT", ALPHA, "expired"),
    # allureid: 6d4f5486-549d-473f-88e4-e5625de19525
    ("admin_put_revoked_session", "PUT", ALPHA, "revoked"),
    # allureid: a17e2e80-38d2-42dd-8528-6f7290dbe036
    ("admin_put_inactive_session", "PUT", ALPHA, "inactive"),
)


def _value_test[T](
    check: Callable[[FeatureToggleHttpTests, T], Awaitable[None]], value: T
) -> Callable[[FeatureToggleHttpTests], Awaitable[None]]:
    async def test(self: FeatureToggleHttpTests) -> None:
        await check(self, value)

    test.__doc__ = check.__doc__
    return test


PERSONAL_PATH_CASES = (
    # allureid: cd929d4d-936a-4ad0-b977-cef699f71e18
    ("direct_ui_path", PERSONAL),
    # allureid: 37b12060-dd89-447c-9431-edbbbb3b1af3
    ("proxied_ui_path", PROXY + PERSONAL),
)

ORIGIN_CASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    # allureid: a279e321-32b2-462e-b15f-1549e06364c4
    ("missing_origin", ()),
    # allureid: d1254727-4061-4ca1-99d7-de92c1032652
    ("foreign_origin", (MAIN_ORIGIN,)),
    # allureid: 920cc579-caec-47c2-b8b3-06210adc4502
    ("duplicate_origin", (UI_ORIGIN, MAIN_ORIGIN)),
)

INVALID_WRITE_CASES: tuple[tuple[str, dict[str, object]], ...] = (
    # allureid: db4db5bb-fd3b-4c8d-933a-b12b67b2031a
    ("unknown_user_id", {"enabled_user_ids": [3, 9999]}),
    # allureid: cac1a53a-2ec2-41bd-ac7a-bc16d365eea2
    ("oversized_user_id", {"enabled_user_ids": [1208925819614629174706176]}),
    # allureid: 633f2677-9e36-4e93-be57-b11975426f9d
    ("string_user_id", {"enabled_user_ids": ["2"]}),
    # allureid: ac0c8da1-8fc4-4845-abbc-3c510fffb3f6
    ("boolean_user_id", {"enabled_user_ids": [True]}),
    # allureid: 21402d62-12b0-4056-b07b-d6e8ef60c61a
    ("fractional_user_id", {"enabled_user_ids": [2.5]}),
    # allureid: 3b17e910-daaa-4424-aa88-d5aba30c051f
    ("zero_user_id", {"enabled_user_ids": [0]}),
    # allureid: e0718c99-65bc-4e43-aab6-22a134ab9583
    ("negative_user_id", {"enabled_user_ids": [-2]}),
    # allureid: fe8875d0-daa3-40ff-842a-0bbd9dac6d4e
    ("duplicate_user_id", {"enabled_user_ids": [2, 2]}),
    # allureid: 3d48d626-2563-4da9-9f3e-244e770ccdd8
    ("null_user_id", {"enabled_user_ids": [None]}),
    # allureid: c1c518a3-b5d0-4d6c-bf40-db6a5890e831
    ("null_user_id_list", {"enabled_user_ids": None}),
    # allureid: 52231cb2-5048-417a-8f67-f3d7181d2dc6
    ("missing_user_ids", {}),
    # allureid: a3655c77-3e77-4177-9178-99e3c6391db4
    ("extra_body_field", {"enabled_user_ids": [2], "user_id": 3}),
    # allureid: 2db9e6ed-4a0c-4a51-93c1-6c8283c83324
    ("scalar_user_ids", {"enabled_user_ids": 2}),
)


for case_name, case_method, case_path, case_session in SESSION_CASES:
    setattr(FeatureToggleHttpTests, f"test_{case_name}", _session_test(case_method, case_path, case_session))

for case_name, case_path in PERSONAL_PATH_CASES:
    setattr(
        FeatureToggleHttpTests,
        f"test_{case_name}",
        _value_test(FeatureToggleHttpTests._personal_ui_path, case_path),
    )

for case_name, case_origins in ORIGIN_CASES:
    setattr(
        FeatureToggleHttpTests,
        f"test_{case_name}",
        _value_test(FeatureToggleHttpTests._assert_origin_denied, case_origins),
    )

for case_name, case_payload in INVALID_WRITE_CASES:
    setattr(
        FeatureToggleHttpTests,
        f"test_{case_name}",
        _value_test(FeatureToggleHttpTests._assert_invalid_payload, case_payload),
    )
