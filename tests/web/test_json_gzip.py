import asyncio
import gzip
import threading
import unittest
from unittest.mock import patch

from starlette.datastructures import Headers
from starlette.responses import Response, StreamingResponse

from app.web.json_gzip import OZON_API, JsonGzipMiddleware, ozon_json_scope


def request_scope(accept="gzip", *, path=OZON_API, method="GET", headers=()):
    raw = [(b"accept-encoding", accept.encode())] if accept is not None else []
    return {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "method": method,
        "path": path,
        "headers": raw + list(headers),
        "query_string": b"",
        "state": {},
    }


async def collect(app, scope):
    events = []

    async def send(message):
        events.append(message)

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    await app(scope, receive, send)
    start, *rest = events
    return start["status"], Headers(raw=start["headers"]), b"".join(m.get("body", b"") for m in rest)


class CompressionTests(unittest.IsolatedAsyncioTestCase):
    def layer(self, response, minimum=1024):
        layer = JsonGzipMiddleware(response, matches=ozon_json_scope, minimum_size=minimum, level=6)
        self.addCleanup(layer.close)
        return layer

    # Тест-кейс: согласование доступного представления.
    async def test_negotiation(self):
        """Тест-кейс: согласование. Ожидается выбранное кодирование или пустой ответ 406."""
        # Given
        body = b'"' + b"x" * 1200 + b'"'
        app = self.layer(
            Response(
                body,
                media_type="application/json",
                headers={"vary": "Origin", "cache-control": "private, no-store", "x-test": "ok"},
            )
        )
        cases = [
            (None, "identity"),
            ("", "identity"),
            ("identity", "identity"),
            ("br", "identity"),
            ("gzip;q=0", "identity"),
            ("gzip", "gzip"),
            ("GZIP; Q=0.25, identity;q=0.1", "gzip"),
            ("gzip;q=0.7, identity;q=1", "identity"),
            ("*", "gzip"),
            ("*;q=0.3, gzip;q=0", "identity"),
            ("*;q=0, identity;q=0.1", "identity"),
            ("gzip;q=wrong,identity;q=0", 406),
            ("br, *;q=0", 406),
            ("gzip;q=0,identity;q=0", 406),
            ("gzip, *;q=0", "gzip"),
        ]
        for accept, expected in cases:
            with self.subTest(accept=accept):
                # When
                status, h, data = await collect(app, request_scope(accept))
                # Then
                self.assertEqual(h["vary"], "Origin, Accept-Encoding")
                self.assertEqual(h["content-length"], str(len(data)))
                self.assertEqual(h["cache-control"], "private, no-store")
                self.assertEqual(h["x-test"], "ok")
                self.assertEqual(status, 406 if expected == 406 else 200)
                if expected == 406:
                    self.assertEqual(data, b"")
                else:
                    self.assertEqual(h.get("content-encoding", "identity"), expected)
                    self.assertEqual(gzip.decompress(data) if expected == "gzip" else data, body)
                    self.assertEqual(h["content-type"], "application/json")

    # Тест-кейс: исключения HTTP и порог.
    async def test_special_responses(self):
        """Тест-кейс: порог, формат и статус. Ожидается сохранение семантики исходного ответа."""
        # Given
        body = b"a" * 1600
        packed = gzip.compress(body)
        for response, scope, expected, status in [
            (Response(b"ok", media_type="application/json"), request_scope(), "identity", 200),
            (
                Response(b"ok", media_type="application/json"),
                request_scope("gzip, identity;q=0"),
                "gzip",
                200,
            ),
            (
                Response(body, media_type="application/problem+json", status_code=422),
                request_scope(),
                "gzip",
                422,
            ),
            (
                Response(b"{}", media_type="application/json", status_code=401),
                request_scope(),
                "identity",
                401,
            ),
            (
                Response(
                    packed,
                    media_type="application/json",
                    headers={"content-encoding": "gzip", "vary": "Origin, ACCEPT-ENCODING"},
                ),
                request_scope(),
                "gzip",
                200,
            ),
            (
                Response(packed, media_type="application/json", headers={"content-encoding": "gzip"}),
                request_scope("identity"),
                "identity",
                406,
            ),
            (
                Response(
                    body,
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"content-disposition": "attachment"},
                ),
                request_scope(),
                "identity",
                200,
            ),
            (Response(body, media_type="text/event-stream"), request_scope(), "identity", 200),
            (
                Response(body, media_type="application/json"),
                request_scope(headers=[(b"range", b"bytes=0-10")]),
                "identity",
                200,
            ),
            (
                Response(body, status_code=206, media_type="application/json"),
                request_scope(),
                "identity",
                206,
            ),
            (
                Response(b"", media_type="application/json", status_code=204),
                request_scope("identity;q=0"),
                "identity",
                204,
            ),
            (Response(status_code=304), request_scope(), "identity", 304),
            (Response(body, media_type="application/json"), request_scope(method="HEAD"), "identity", 200),
            (
                Response(body, media_type="application/json"),
                request_scope(path=OZON_API + "-other"),
                "identity",
                200,
            ),
            (
                Response(body, media_type="application/json"),
                request_scope(path="/api/ui/auth/session"),
                "identity",
                200,
            ),
        ]:
            with self.subTest(scope=scope, response=response.status_code):
                # When
                actual, h, data = await collect(self.layer(response), scope)
                # Then
                self.assertEqual((actual, h.get("content-encoding", "identity")), (status, expected))
                if status == 406:
                    self.assertEqual(data, b"")
                elif "content-encoding" in response.headers:
                    self.assertEqual(data, packed)
                elif expected == "gzip":
                    self.assertEqual(gzip.decompress(data), response.body)
                else:
                    self.assertEqual(data, response.body)

    # Тест-кейс: поток с известным размером.
    async def test_stream(self):
        """Тест-кейс: поток. Ожидается немедленная передача первого блока без ожидания второго."""
        # Given
        seen = asyncio.Event()

        async def chunks():
            yield b"a" * 1200
            await asyncio.wait_for(seen.wait(), 1)
            yield b"b"

        app = self.layer(
            StreamingResponse(chunks(), media_type="application/json", headers={"content-length": "1201"})
        )
        events = []

        async def send(msg):
            events.append(msg)
            if msg.get("body"):
                seen.set()

        # When
        await app(request_scope(), None, send)
        # Then
        self.assertNotIn("content-encoding", Headers(raw=events[0]["headers"]))
        self.assertEqual([len(m.get("body", b"")) for m in events[1:]], [1200, 1, 0])

    # Тест-кейс: отмена во время сжатия и новый запрос.
    async def test_cancel_keeps_worker_limit(self):
        """Тест-кейс: отмена клиента. Ожидается освобождение слота только после завершения рабочего потока."""
        # Given
        app = self.layer(Response(b"0" * 2000, media_type="application/json"))
        entered = threading.Event()
        release = threading.Event()
        guard = threading.Lock()
        active = 0
        calls = 0
        real = gzip.compress

        def compress(*args, **kwargs):
            nonlocal calls, active
            with guard:
                calls += 1
                active += 1
                if active == 2:
                    entered.set()
            try:
                if not release.wait(5):
                    raise TimeoutError()
                return real(*args, **kwargs)
            finally:
                with guard:
                    active -= 1

        with patch("app.web.json_gzip.gzip.compress", compress):
            tasks = [asyncio.create_task(collect(app, request_scope())) for _ in range(2)]
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 3))
                # When
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                next_task = asyncio.create_task(collect(app, request_scope()))
                await asyncio.sleep(0.02)
                # Then
                self.assertEqual(calls, 2)
            finally:
                release.set()
            self.assertEqual((await next_task)[0], 200)

    # Тест-кейс: фактический состав приложения.
    def test_feature_switch(self):
        """Тест-кейс: выключатели. Ожидается отсутствие выключенного middleware в приложении."""
        # Given
        from app.config import settings
        from app.main import create_app
        from app.web.request_profile import RequestProfileMiddleware

        with patch(
            "app.main.settings", settings.model_copy(update={"ozon_json_gzip": False, "profile_http": False})
        ):
            # When
            chain = [m.cls for m in create_app(container=object()).user_middleware]
        # Then
        self.assertNotIn(JsonGzipMiddleware, chain)
        self.assertNotIn(RequestProfileMiddleware, chain)

    # Тест-кейс: общий контекст, шаблоны, исходное Vary и исключения для секретов.
    async def test_scope_and_private_headers(self):
        """Тест-кейс: область применения. Ожидается сжатие только разрешённых ответов и сохранение Vary."""
        # Given
        for path, query, headers, encoded in [
            ("/api/ui/context", b"", [], True),
            ("/api/ui/templates", b"modules=economics%2Fozon%2Fpage", [], True),
            ("/api/ui/templates", b"modules=economics%2Fwb%2Fpage", [], False),
            ("/sales/unit-economics-1c/ozon", b"", [], False),
            ("/sales/unit-economics-1c/ozon", b"data=1", [], True),
            (OZON_API, b"", [(b"set-cookie", b"sample=value")], False),
            (OZON_API, b"", [(b"cache-control", b"private, no-transform")], False),
            (OZON_API, b"", [(b"vary", b"*")], True),
        ]:
            scope = request_scope(path=path)
            scope["query_string"] = query
            response = Response(b"true", media_type="application/json")
            response.raw_headers.extend(headers)
            # When
            _, h, _ = await collect(self.layer(response, minimum=1), scope)
            # Then
            self.assertEqual("content-encoding" in h, encoded)
            if (b"vary", b"*") in headers:
                self.assertEqual(h["vary"], "*")
        response = Response(b"test", media_type="application/json")
        response.raw_headers.extend([(b"vary", b"Origin"), (b"vary", b"Accept-Language")])
        _, h, _ = await collect(
            self.layer(response, minimum=1),
            request_scope("gzip", headers=[(b"accept-encoding", b"identity;q=0")]),
        )
        self.assertEqual(h["vary"], "Origin, Accept-Language, Accept-Encoding")

    # Тест-кейс: скачивание и частичное чтение настоящего файла XLSX.
    async def test_xlsx_download_and_range(self):
        """Тест-кейс: экспорт XLSX. Ожидается побайтная передача файла и сохранение диапазона."""
        # Given
        import tempfile
        from pathlib import Path

        from openpyxl import Workbook
        from starlette.responses import FileResponse

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.xlsx"
            workbook = Workbook()
            workbook.active["A1"] = "Ozon"
            workbook.save(path)
            body = path.read_bytes()
            app = self.layer(FileResponse(path, filename="report.xlsx"))
            # When
            status, headers, full = await collect(app, request_scope())
            partial_status, h, part = await collect(app, request_scope(headers=[(b"range", b"bytes=0-31")]))
            # Then
            self.assertEqual((status, full), (200, body))
            self.assertNotIn("content-encoding", headers)
            self.assertIn("report.xlsx", headers["content-disposition"])
            self.assertEqual((partial_status, part), (206, body[:32]))
            self.assertEqual(h["content-range"], f"bytes 0-31/{len(body)}")

    # Тест-кейс: кодирование указано несколькими строками.
    async def test_stacked_encodings(self):
        """Тест-кейс: несколько Content-Encoding. Ожидается проверка всей цепочки."""
        # Given
        response = Response(b"encoded", media_type="application/json")
        response.raw_headers.extend([(b"content-encoding", b"br"), (b"content-encoding", b"gzip")])
        app = self.layer(response)
        # When
        denied, _, empty = await collect(app, request_scope("br, gzip;q=0"))
        ok, h, body = await collect(app, request_scope("br,gzip"))
        # Then
        self.assertEqual((denied, empty), (406, b""))
        self.assertEqual((ok, body), (200, b"encoded"))
        self.assertEqual(h.getlist("content-encoding"), ["br", "gzip"])
