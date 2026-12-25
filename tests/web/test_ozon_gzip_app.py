import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from httpx import ASGITransport, AsyncClient

from app.application.ozon_products_cache import OzonProductsCache
from app.config import settings
from app.dto.ozon_economics import OzonProducts, OzonReportRequest
from app.infrastructure.ozon_list_cache import OzonListCache
from app.main import create_app
from app.web.json_gzip import OZON_API


class ApplicationTests(unittest.IsolatedAsyncioTestCase):
    # Тест-кейс: реальные 401 и 422 через полный стек middleware.
    async def test_authorization_and_validation(self):
        """Тест-кейс: ошибки API. Ожидается исходная политика доступа и правильное согласование кодирования."""
        # Given
        identity = SimpleNamespace(user_for_token=Mock(return_value=SimpleNamespace(is_active=True)))
        with patch(
            "app.main.settings",
            settings.model_copy(
                update={"ozon_json_gzip": True, "profile_http": True, "json_gzip_min_bytes": 0}
            ),
        ):
            app = create_app(SimpleNamespace(identity=identity))
        app.state.async_resources = object()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # When
            anonymous = await client.get(
                OZON_API, headers={"Accept": "application/json", "Accept-Encoding": "gzip"}
            )
            blocked = await client.get(
                OZON_API, headers={"Accept": "application/json", "Accept-Encoding": "*;q=0"}
            )
            client.cookies.set("paketa_session", "local-test")
            invalid = await client.get(OZON_API + "?period_days=potato", headers={"Accept-Encoding": "gzip"})
            # Then
            self.assertEqual(anonymous.status_code, 401)
            self.assertEqual(anonymous.headers["content-encoding"], "gzip")
            self.assertFalse(anonymous.json()["ok"])
            self.assertEqual((blocked.status_code, blocked.content), (406, b""))
            self.assertEqual(invalid.status_code, 422)
            self.assertEqual(invalid.headers["cache-control"], "private, no-store")
            self.assertEqual(invalid.headers["content-encoding"], "gzip")
            self.assertIn("detail", invalid.json())

    # Тест-кейс: флаг выключает новый транспорт и сохраняет кеш списка.
    async def test_cached_path_with_switch_on_and_off(self):
        """Тест-кейс: две версии представления. Ожидается один вызов загрузчика и неизменный JSON."""
        # Given
        import asyncio

        identity = SimpleNamespace(user_for_token=Mock(return_value=SimpleNamespace(is_active=True)))
        q = OzonReportRequest().query(("trusthome",))
        result = OzonProducts(
            products=(),
            period_days=7,
            period_from=q.period_from,
            period_to=q.period_to,
            period_mode="test",
            last_complete_day=q.period_to,
        )
        for enabled in (False, True):
            with (
                self.subTest(enabled=enabled),
                patch(
                    "app.main.settings",
                    settings.model_copy(
                        update={"ozon_json_gzip": enabled, "profile_http": True, "json_gzip_min_bytes": 0}
                    ),
                ),
            ):
                app = create_app(SimpleNamespace(identity=identity))
                cache = OzonProductsCache(1800, asyncio.create_task)
                self.addCleanup(cache.close)
                config = settings.model_copy(update={"ozon_full_cache_enabled": False})
                list_cache = OzonListCache(config, AsyncMock())
                self.addAsyncCleanup(list_cache.close)
                app.state.async_resources = SimpleNamespace(
                    ozon_products_cache=cache,
                    ozon_list_cache=list_cache,
                )
                load = AsyncMock(return_value=result)
                with (
                    patch("app.web.routers.ozon_economics.require_preview"),
                    patch("app.web.routers.ozon_economics.accessible_stores", return_value=("trusthome",)),
                    patch("app.web.routers.ozon_economics.load_products", load),
                ):
                    async with AsyncClient(
                        transport=ASGITransport(app=app),
                        base_url="http://test",
                        cookies={"paketa_session": "local-test"},
                    ) as client:
                        # When
                        first = await client.get(OZON_API, headers={"Accept-Encoding": "gzip"})
                        with (
                            patch("gzip.compress", side_effect=AssertionError),
                            patch(
                                "app.application.ozon_products_cache._products_json.dump_json",
                                side_effect=AssertionError,
                            ),
                            patch("app.web.request_profile.logger.info") as log,
                        ):
                            hit = await client.get(OZON_API, headers={"Accept-Encoding": "gzip"})
                            identity_res = await client.get(OZON_API, headers={"Accept-Encoding": "identity"})
                        # Then
                        load.assert_awaited_once()
                        self.assertEqual(first.status_code, 200)
                        self.assertEqual(hit.headers["content-encoding"], "gzip")
                        self.assertNotIn("content-encoding", identity_res.headers)
                        self.assertEqual(first.content, hit.content)
                        self.assertEqual(hit.content, identity_res.content)
                        for event in log.call_args_list:
                            profile = json.loads(event.args[1])
                            self.assertEqual(profile["cache"]["products"], "HIT")
                            self.assertEqual((profile["json_ms"], profile["gzip_ms"]), (0, 0))
                        custom = await client.get(
                            OZON_API + "?store=trusthome", headers={"Accept-Encoding": "gzip"}
                        )
                        self.assertEqual(
                            custom.headers.get("content-encoding", "identity"),
                            "gzip" if enabled else "identity",
                        )

    # Тест-кейс: маршруты других разделов после смены транспорта авторизации.
    async def test_unrelated_access_rules(self):
        """Тест-кейс: общая авторизация. Ожидается исходная обработка доступа, редиректов и заголовков."""
        # Given
        from fastapi import FastAPI, Request
        from starlette.responses import JSONResponse

        from app.web.middleware import AuthenticationMiddleware
        from app.web.routers.agent_mcp import PUBLIC_PATHS

        app = FastAPI()
        app.add_middleware(AuthenticationMiddleware)
        app.state.container = SimpleNamespace(
            identity=SimpleNamespace(user_for_token=Mock(return_value=SimpleNamespace(is_active=True)))
        )

        @app.api_route("/{path:path}", methods=["GET", "POST"])
        async def handler(path: str, request: Request):
            return JSONResponse({"ok": True, "logged_in": bool(getattr(request.state, "user", None))})

        cases = [
            ("GET", "/healthz", False, 200, None),
            ("GET", "/static/test", False, 200, None),
            ("GET", sorted(PUBLIC_PATHS)[0], False, 200, "no-store"),
            ("POST", "/api/agent/v1/test", False, 405, None),
            ("GET", "/api/agent/v1/test", False, 200, "no-store"),
            ("GET", "/api/auth/missing", False, 404, "no-store"),
            ("POST", "/api/auth/login", False, 403, "no-store"),
            ("GET", "/api/auth/session", False, 200, "no-store"),
            ("GET", "/sales/private", False, 303, None),
            ("GET", "/api/analytics/test", True, 200, "private, no-store"),
            ("GET", "/other", True, 200, None),
            ("GET", "/api/unit-economics-1c/yandex", True, 200, "private, no-store"),
            ("GET", "/api/unit-economics-1c/wb", True, 200, "private, no-store"),
        ]
        with patch(
            "app.web.middleware.settings",
            settings.model_copy(update={"ui_origin": "http://ui.test", "legacy_origin": "http://test"}),
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                for method, path, logged, status, cache in cases:
                    with self.subTest(path=path):
                        # When
                        result = await client.request(
                            method, path, headers={"Cookie": "paketa_session=local-test"} if logged else {}
                        )
                        # Then
                        self.assertEqual(result.status_code, status)
                        self.assertEqual(result.headers.get("cache-control"), cache)
                        if status == 200:
                            self.assertEqual(result.json()["logged_in"], logged)
