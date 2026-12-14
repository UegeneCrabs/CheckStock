import json
import re
import unittest
from unittest.mock import patch

from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient
from starlette.middleware.base import RequestResponseEndpoint

from app.web.routers import analyzer


class AnalyzerPageTests(unittest.TestCase):
    def setUp(self) -> None:
        app = FastAPI()
        app.include_router(analyzer.router)
        self.active = True

        @app.middleware("http")
        async def signed_in(request: Request, call_next: RequestResponseEndpoint) -> Response:
            request.state.user = {"id": 47, "login": "test", "is_active": self.active}
            return await call_next(request)

        self.stores = self.enterContext(patch.object(analyzer, "accessible_stores", return_value=("tris",)))
        self.enterContext(patch.object(analyzer, "render_page", side_effect=lambda *args, **kw: args[2]))
        self.client = self.enterContext(TestClient(app))

    # Тест-кейс: Параметры карточки ограничены сессией WB.
    # allureid: 6587f6e1-d4f3-46ac-91a8-d586575a4739
    def test_scoped_product_card(self) -> None:
        """Тест-кейс: Настройки карточки Анализатора WB.

        Ожидается разрешённый магазин, период и отдельный ключ текущего пользователя.
        """
        # Given
        self.active = True
        # When
        response = self.client.get("/analytics/analyzer")
        # Then
        self.assertEqual(response.status_code, 200)
        match = re.search(r'id="ue1c-config">([^<]+)</script>', response.text)
        self.assertIsNotNone(match)
        assert match is not None
        settings = json.loads(match[1])
        self.assertTrue(settings["analyzerCard"])
        self.assertEqual(settings["userKey"], "47")
        self.assertTrue(settings["canEdit"])
        self.assertEqual(settings["periodDays"], 7)
        self.assertEqual([store["slug"] for store in settings["stores"]], ["tris"])
        self.assertEqual(self.stores.call_args.args[1], "WB")
        self.assertEqual(response.text.count('id="ue1c-detail"'), 1)
        self.assertNotIn('id="ue1c-table"', response.text)

    # Тест-кейс: Неактивный пользователь не получает данные карточки.
    # allureid: 574d34c7-d2d1-44ce-88e6-f4c47b4840e9
    def test_inactive_session(self) -> None:
        """Тест-кейс: Недоступная сессия.

        Ожидается отказ до выдачи настроек и содержимого страницы.
        """
        # Given
        self.active = False
        # When
        response = self.client.get("/analytics/analyzer")
        # Then
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("ue1c-config", response.text)
        self.stores.assert_not_called()
