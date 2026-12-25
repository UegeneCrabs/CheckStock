import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import select

from app.access.auth import SESSION_COOKIE, SESSION_TTL_DAYS
from app.config import settings
from app.container import ApplicationContainer
from app.core.stores import STORES
from app.dto.identity import CreateUserCommand, PasswordHashRequest, UserId
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.async_resources import AsyncResources
from app.infrastructure.database import database_for_path
from app.infrastructure.orm import OrmBase, SessionRecord
from app.main import create_app

API_ORIGIN = "https://checkstock.test"
UI_ORIGIN = "https://ui.checkstock.test"
LOGIN = "/api/auth/login"
SESSION = "/api/auth/session"
LOGOUT = "/api/auth/logout"
PASSWORD = "session-scenario-test-password"
LOGIN_A = "test-staff-a"
PROFILE = {"id": 2, "full_name": "Сотрудник A", "first_store_slug": next(iter(STORES))}
TTL = timedelta(days=SESSION_TTL_DAYS)


class ReactSessionFixture(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.path = Path(self.enterContext(TemporaryDirectory())) / "react-session.sqlite3"
        self.database = database_for_path(self.path)
        self.addCleanup(self.database.dispose)
        OrmBase.metadata.create_all(self.database.engine)
        self.now = datetime(2026, 11, 1, 10, tzinfo=UTC)
        scenario_settings = settings.model_copy(
            update={
                "ui_origin": UI_ORIGIN,
                "legacy_origin": API_ORIGIN,
                "session_cookie_secure": True,
                "agent_tokens_path": self.path.with_suffix(".json"),
                "economics_preview_enabled": True,
                "ozon_full_cache_enabled": True,
                "ozon_json_gzip": True,
                "json_gzip_min_bytes": 1,
            }
        )
        for module in (
            "app.main",
            "app.web.middleware",
            "app.web.session_cookie",
            "app.web.routers.agent_analytics",
            "app.access.economics_preview",
            "app.infrastructure.async_resources",
        ):
            self.enterContext(patch(f"{module}.settings", scenario_settings))
        self.enterContext(patch("app.repositories.core.DB_PATH", self.path))
        self.enterContext(
            patch(
                "app.infrastructure.ozon_analytics_repository.tokens.has_performance_credentials",
                return_value=False,
            )
        )
        self.container = ApplicationContainer(lambda: self.path)
        self.identity = self.container.identity
        self.password_hash = self.container.passwords.hash(PasswordHashRequest(password=PASSWORD)).root
        self.enterContext(patch.object(self.identity, "_clock", lambda: self.now))
        for login, name in (
            ("admin", "Администратор"),
            (LOGIN_A, PROFILE["full_name"]),
            ("test-staff-b", "Сотрудник B"),
        ):
            self.identity.create_user(
                CreateUserCommand(
                    login=login, full_name=name, password_hash=self.password_hash, created_at=self.now
                )
            )
        self.app = create_app(self.container)
        self.app.state.async_resources = await self.enterAsyncContext(
            AsyncResources(database=AsyncDatabase(url="", path=self.path))
        )
        self.client = await self.new_client(self.app)

    async def new_client(self, app: FastAPI) -> AsyncClient:
        return await self.enterAsyncContext(
            AsyncClient(transport=ASGITransport(app=app), base_url=API_ORIGIN, follow_redirects=False)
        )

    def session_rows(self) -> list[tuple[str, int, str]]:
        with self.database.engine.connect() as connection:
            return [
                (row.token, row.user_id, row.expires_at)
                for row in connection.execute(
                    select(SessionRecord.token, SessionRecord.user_id, SessionRecord.expires_at).order_by(
                        SessionRecord.user_id
                    )
                )
            ]

    def cookie(self, user_id: int = 2) -> str:
        return f"{SESSION_COOKIE}={self.identity.start_session(UserId(user_id)).value}"

    def assert_cors(self, response: Response) -> None:
        self.assertEqual(response.headers.get("access-control-allow-origin"), UI_ORIGIN, response.text)
        self.assertEqual(response.headers.get("access-control-allow-credentials"), "true")
        self.assertIn("origin", {item.strip().lower() for item in response.headers["vary"].split(",")})

    def assert_no_cors(self, response: Response) -> None:
        self.assertNotIn("access-control-allow-origin", response.headers)
        self.assertNotIn("access-control-allow-credentials", response.headers)
