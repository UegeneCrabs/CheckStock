from datetime import datetime, timedelta
from http.cookies import SimpleCookie

from httpx import Response

from app.access.auth import SESSION_COOKIE
from app.dto.identity import PasswordHashRequest, UserActiveChange, UserId, UserPasswordChange
from tests.web.routers.react_session_fixture import (
    LOGIN,
    LOGIN_A,
    LOGOUT,
    PASSWORD,
    PROFILE,
    SESSION,
    TTL,
    UI_ORIGIN,
    ReactSessionFixture,
)


class SharedAuthTests(ReactSessionFixture):
    async def read_both(self, cookie: str) -> tuple[Response, Response]:
        html = await self.client.get("/stock", headers={"accept": "text/html", "cookie": cookie})
        profile = await self.client.get(SESSION, headers={"origin": UI_ORIGIN, "cookie": cookie})
        return html, profile

    def assert_profile(self, html: Response, profile: Response) -> None:
        self.assertEqual(html.status_code, 200, html.text)
        self.assertIn("text/html", html.headers["content-type"])
        self.assertEqual(profile.status_code, 200, profile.text)
        self.assertEqual(profile.json(), PROFILE)
        self.assert_cors(profile)
        self.assertNotIn("set-cookie", profile.headers)

    def assert_revoked(self, html: Response, profile: Response) -> None:
        self.assertEqual(html.status_code, 303)
        self.assertEqual(html.headers["location"], "/login")
        self.assertEqual(profile.status_code, 401, profile.text)
        self.assertEqual(profile.json(), {"detail": "auth_required"})
        self.assert_cors(profile)
        self.assertEqual(self.session_rows(), [])

    def assert_deleted_cookie(self, response: Response) -> None:
        cookie = SimpleCookie(response.headers["set-cookie"])[SESSION_COOKIE]
        self.assertEqual(cookie["max-age"], "0")
        self.assertEqual(cookie["path"], "/")
        self.assertFalse(cookie["domain"])
        self.assertNotIn(SESSION_COOKIE, self.client.cookies)

    # Тест-кейс: формы создают одну сессию для обеих границ.
    # allureid: 3005ff4b-0f60-453f-acca-6e06653c9a73
    async def test_each_login_issues_one_host_only_cookie(self) -> None:
        """Тест-кейс: открыть обе границы из отдельной сессии каждой формы.

        Ожидается одна запись с действующим неизменным сроком.
        """
        for json_login in (False, True):
            with self.subTest(json_login=json_login):
                # Given
                client = await self.new_client(self.app)
                credentials = {"login": LOGIN_A, "password": PASSWORD}
                self.assertEqual(self.session_rows(), [])
                # When
                if json_login:
                    response = await client.post(LOGIN, headers={"origin": UI_ORIGIN}, json=credentials)
                else:
                    response = await client.post("/login", data=credentials)
                login_token = client.cookies.get(SESSION_COOKIE)
                original = self.session_rows()
                profiles = [
                    (
                        await client.get("/stock", headers={"accept": "text/html"}),
                        await client.get(SESSION, headers={"origin": UI_ORIGIN}),
                    )
                    for _ in range(2)
                ]
                after = self.session_rows()
                await client.get("/logout")
                # Then
                self.assertEqual(response.status_code, 200 if json_login else 303, response.text)
                if json_login:
                    self.assertEqual(response.json(), PROFILE)
                else:
                    self.assertEqual(response.headers["location"], "/stock")
                cookie = SimpleCookie(response.headers["set-cookie"])
                self.assertEqual(list(cookie), [SESSION_COOKIE])
                morsel = cookie[SESSION_COOKIE]
                self.assertEqual(morsel.value, login_token)
                self.assertFalse(morsel["domain"])
                self.assertTrue(morsel["httponly"])
                self.assertTrue(morsel["secure"])
                self.assertEqual(morsel["samesite"].lower(), "lax")
                self.assertEqual(morsel["path"], "/")
                self.assertEqual(int(morsel["max-age"]), TTL.total_seconds())
                [(token, user_id, expiry)] = original
                self.assertEqual(
                    (token, user_id, datetime.fromisoformat(expiry)), (morsel.value, 2, self.now + TTL)
                )
                for html, profile in profiles:
                    self.assert_profile(html, profile)
                self.assertEqual(after, original)

    # Тест-кейс: HTML-выход отзывает общую сессию.
    # allureid: bf3b8894-1676-483a-853e-83aac5b5ac6c
    async def test_html_logout_revokes_both_interfaces(self) -> None:
        """Тест-кейс: выйти через FastAPI.

        Ожидается удаление cookie и отказ обеих границ для старого токена.
        """
        # Given
        cookie = self.cookie()
        self.client.cookies.set(SESSION_COOKIE, cookie.split("=", 1)[1], domain="checkstock.test", path="/")
        before = await self.read_both(cookie)
        # When
        logout = await self.client.get("/logout")
        after = await self.read_both(cookie)
        # Then
        self.assertEqual(logout.status_code, 303)
        self.assertEqual(logout.headers["location"], "/login")
        self.assert_deleted_cookie(logout)
        self.assert_revoked(*after)
        self.assert_profile(*before)

    # Тест-кейс: повтор JSON-выхода успешен.
    # allureid: fc55b9d9-32d7-47a0-9246-547c498cc799
    async def test_json_logout_is_idempotent(self) -> None:
        """Тест-кейс: выйти из общей сессии и повторить запрос.

        Ожидается два пустых ответа 204 и отказ обеих границ для старого токена.
        """
        # Given
        cookie = self.cookie()
        self.client.cookies.set(SESSION_COOKIE, cookie.split("=", 1)[1], domain="checkstock.test", path="/")
        # When
        logout = await self.client.post(LOGOUT, headers={"origin": UI_ORIGIN})
        repeat = await self.client.post(LOGOUT, headers={"origin": UI_ORIGIN})
        after = await self.read_both(cookie)
        # Then
        for response in (logout, repeat):
            self.assertEqual(response.status_code, 204, response.text)
            self.assertEqual(response.content, b"")
            self.assertEqual(response.headers["cache-control"], "no-store")
            self.assert_cors(response)
        self.assert_deleted_cookie(logout)
        self.assert_revoked(*after)

    # Тест-кейс: проверка не продлевает общую сессию.
    # allureid: 5245d790-6aae-4484-8d77-71bd8ade16d4
    async def test_expired_session_is_rejected(self) -> None:
        """Тест-кейс: повторить чтения после истечения TTL.

        Ожидается отказ для истёкшей и удалённой сессии.
        """
        # Given
        cookie = self.cookie()
        original = self.session_rows()
        before = await self.read_both(cookie)
        self.assertEqual(self.session_rows(), original)
        # When
        self.now += TTL + timedelta(seconds=1)
        after = await self.read_both(cookie)
        # Then
        self.assert_revoked(*after)
        self.assert_profile(*before)

    # Тест-кейс: блокировка отзывает общую сессию.
    # allureid: 14240575-a3c6-4d7c-a5d3-da01bd545d6e
    async def test_disabling_user_revokes_session(self) -> None:
        """Тест-кейс: заблокировать активного пользователя с открытой сессией.

        Ожидается отказ обеих границ и отсутствие записи сессии.
        """
        # Given
        cookie = self.cookie()
        before = await self.read_both(cookie)
        # When
        self.identity.set_active(UserActiveChange(user_id=2, is_active=False))
        after = await self.read_both(cookie)
        # Then
        self.assert_revoked(*after)
        self.assertFalse(self.identity.get_user(UserId(2)).is_active)
        self.assert_profile(*before)

    # Тест-кейс: смена пароля отзывает общую сессию.
    # allureid: 69d4de5a-399a-4ea4-bbf0-8ec517276b53
    async def test_changing_password_revokes_session(self) -> None:
        """Тест-кейс: изменить пароль активного пользователя.

        Ожидается отзыв прежней сессии, учётная запись остаётся активной.
        """
        # Given
        cookie = self.cookie()
        before = await self.read_both(cookie)
        password = PasswordHashRequest(password="new-session-scenario-password")
        # When
        self.identity.update_password(
            UserPasswordChange(user_id=2, password_hash=self.container.passwords.hash(password).root)
        )
        after = await self.read_both(cookie)
        # Then
        self.assert_revoked(*after)
        self.assertTrue(self.identity.get_user(UserId(2)).is_active)
        self.assert_profile(*before)

    # Тест-кейс: ошибочный пароль возвращает безопасный JSON.
    # allureid: db9cb4ec-9160-4744-8ca5-8983d3329876
    async def test_invalid_credentials_do_not_create_session(self) -> None:
        """Тест-кейс: войти с неверным паролем.

        Ожидается читаемая React ошибка 401 без cookie и записей.
        """
        # Given
        password = "wrong-session-password"
        # When
        response = await self.client.post(
            LOGIN, headers={"origin": UI_ORIGIN}, json={"login": LOGIN_A, "password": password}
        )
        # Then
        self.assertEqual(response.status_code, 401, response.text)
        self.assertEqual(response.json(), {"detail": "invalid_credentials"})
        self.assertNotIn(LOGIN_A, response.text)
        self.assertNotIn(password, response.text)
        self.assert_cors(response)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertNotIn("set-cookie", response.headers)
        self.assertEqual(self.session_rows(), [])

    # Тест-кейс: действующая cookie FastAPI сохраняет идентичность.
    # allureid: 3df6f039-ba20-48ca-8615-8c98da911ded
    async def test_existing_primary_cookie_wins_over_retired_cookie(self) -> None:
        """Тест-кейс: проверить старый вход с дополнительной cookie другого пользователя.

        Ожидается профиль основной сессии и сохранение обеих исходных записей.
        """
        # Given
        primary = self.cookie()
        retired = self.identity.start_session(UserId(3)).value
        original = self.session_rows()
        # When
        primary_only = await self.read_both(primary)
        with_retired = await self.read_both(f"{primary}; __Host-paketa_ui_session={retired}")
        old_only = await self.client.get(
            SESSION, headers={"origin": UI_ORIGIN, "cookie": f"__Host-paketa_ui_session={retired}"}
        )
        # Then
        self.assert_profile(*primary_only)
        self.assert_profile(*with_retired)
        self.assertEqual(old_only.status_code, 401)
        self.assertEqual(old_only.json(), {"detail": "auth_required"})
        self.assertEqual(self.session_rows(), original)

    # Тест-кейс: неверный тип логина возвращает безопасную ошибку.
    # allureid: 6c35189d-1465-476a-936b-f4738d71563c
    async def test_invalid_login_dto_is_sanitized(self) -> None:
        """Тест-кейс: отправить числовой логин в JSON.

        Ожидается читаемая React ошибка 422 без входных данных и новой сессии.
        """
        # Given
        payload = {"login": 123, "password": "test-password-marker"}
        # When
        response = await self.client.post(LOGIN, headers={"origin": UI_ORIGIN}, json=payload)
        # Then
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(response.json(), {"detail": "invalid_login_input"})
        self.assertNotIn(str(payload["login"]), response.text)
        self.assertNotIn(payload["password"], response.text)
        self.assert_cors(response)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertNotIn("set-cookie", response.headers)
        self.assertEqual(self.session_rows(), [])
