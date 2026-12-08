import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.main import create_app


class WriteNegotiationTests(unittest.IsolatedAsyncioTestCase):
    async def test_write_only_after_negotiation_and_access(self):
        """Тест-кейс: отказ до сохранения, приоритет авторизации и успешная запись в обоих кодированиях."""
        identity = SimpleNamespace(user_for_token=Mock(return_value=SimpleNamespace(is_active=True)))
        payload = {"article": "A1", "store_slug": "trusthome", "text": "test"}
        path = "/api/unit-economics-1c/product-comments/OZON"
        saved = []

        async def persist(marketplace, comment):
            saved.append(comment.text)
            return True

        with (
            patch(
                "app.main.settings",
                settings.model_copy(update={"ozon_json_gzip": True, "json_gzip_min_bytes": 0}),
            ),
            patch("app.web.routers.product_comments.comment_stores", return_value=("trusthome",)),
            patch(
                "app.web.routers.product_comments.ProductCommentsRepository.save", new_callable=AsyncMock
            ) as save,
        ):
            save.side_effect = persist
            app = create_app(SimpleNamespace(identity=identity))
            app.state.async_resources = SimpleNamespace(database=object())
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                reject = {"Accept-Encoding": "gzip;q=0, identity;q=0", "Accept": "application/json"}
                anonymous = await client.put(path, json=payload, headers=reject)
                self.assertEqual(anonymous.status_code, 401)
                client.cookies.set("paketa_session", "local-test")
                for body, headers, status in (
                    (payload, reject, 406),
                    (payload, {"Range": "bytes=0-4", "Accept-Encoding": "gzip, identity;q=0"}, 406),
                    ({**payload, "store_slug": "other"}, reject, 403),
                    ({"text": "incomplete"}, reject, 422),
                ):
                    with self.subTest(status=status, headers=headers):
                        response = await client.put(path, json=body, headers=headers)
                        self.assertEqual(response.status_code, status)
                        self.assertEqual(saved, [])
                        save.assert_not_awaited()
                for encoding in ("gzip", "identity"):
                    response = await client.put(path, json=payload, headers={"Accept-Encoding": encoding})
                    self.assertEqual((response.status_code, response.json()), (200, payload))
                    self.assertEqual(response.headers.get("content-encoding", "identity"), encoding)
                    self.assertEqual(response.headers["cache-control"], "private, no-store")
                self.assertEqual(saved, ["test", "test"])
