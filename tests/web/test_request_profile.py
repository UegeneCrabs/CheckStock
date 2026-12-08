import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import Engine, event, text
from sqlalchemy.exc import DBAPIError

from app.core.logging_config import request_id_context
from app.core.request_profile import RequestProfile, current_profile
from app.infrastructure import profiling
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.async_resources import AsyncResources
from app.web.request_profile import RequestProfileMiddleware
from tests.web.test_json_gzip import collect, request_scope


async def monitored_probe(gate, fail=False):
    await gate.wait()
    if fail:
        raise ValueError("private-probe")
    return 7


class ProfileTests(unittest.IsolatedAsyncioTestCase):
    # Тест-кейс: SQL и приватность десяти конкурентных HTTP-запросов.
    async def test_sql_concurrency_and_lifespan(self):
        """Тест-кейс: десять HTTP-запросов. Ожидается независимый счётчик и одна пара слушателей."""
        # Given
        with tempfile.TemporaryDirectory() as td:
            db = AsyncDatabase(url="", path=Path(td) / "test.db")
            records = {}

            def capture(_, payload):
                records[request_id_context.get()] = json.loads(payload)

            async def app(scope, receive, send):
                async with db.transaction() as con:
                    for val in (b"secret-bind", b"secret-bind", scope["path"].encode()):
                        await con.scalar(text("select :x"), {"x": val})
                    try:
                        await con.execute(text("select * from private_missing_relation"))
                    except DBAPIError:
                        pass
                await send({"type": "http.response.start", "status": 200, "headers": []})
                for body, more in [(b"xx", True), (b"abcdef", False)]:
                    await send({"type": "http.response.body", "body": body, "more_body": more})

            scopes = [
                request_scope(
                    path="/private-path" + str(i),
                    headers=[(b"x-request-id", str(i).encode()), (b"authorization", b"secret-token")],
                )
                for i in range(10)
            ]
            # When
            try:

                async def lifespan(scope, receive, send):
                    with profiling.observe_calls():
                        self.assertTrue(event.contains(Engine, "before_cursor_execute", profiling._before))
                    with patch("app.web.request_profile.logger.info", side_effect=capture):
                        await asyncio.gather(*(collect(RequestProfileMiddleware(app), s) for s in scopes))

                await RequestProfileMiddleware(lifespan)({"type": "lifespan"}, None, None)
            finally:
                await db.close()
            # Then
            self.assertFalse(event.contains(Engine, "before_cursor_execute", profiling._before))
            self.assertFalse(event.contains(Engine, "after_cursor_execute", profiling._after))
            self.assertFalse(event.contains(Engine, "handle_error", profiling._error))
            self.assertEqual(set(records), {str(i) for i in range(10)})
            for r in records.values():
                self.assertEqual((r["sql_count"], r["sql_repeats"], r["body_bytes"]), (4, 1, 8))
                self.assertEqual(sum(v["error"] for v in r["sql"].values()), 1)
                for secret in (
                    "secret-bind",
                    "secret-token",
                    "private-path",
                    "private_missing_relation",
                    "abcdef",
                ):
                    self.assertNotIn(secret, str(r))
            self.assertIsNone(current_profile.get())

    # Тест-кейс: исключение, отмена и повторная активация кадров.
    async def test_unwind_and_frame_reuse(self):
        """Тест-кейс: отмена и исключения. Ожидается закрытие кадров и раздельный учёт вложенных задач."""
        # Given
        marker = asyncio.Event()
        p = RequestProfile()
        token = current_profile.set(p)
        key = __name__.rsplit(".", 1)[-1] + ".monitored_probe"
        try:
            with patch.dict(profiling._STAGES, {__name__: ("monitored_probe",)}), profiling.observe_calls():
                # When
                tasks = [asyncio.create_task(monitored_probe(marker, True)) for _ in range(8)]
                await asyncio.sleep(0)
                for t in tasks[:4]:
                    t.cancel()
                marker.set()
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for _ in range(100):
                    await monitored_probe(marker)
                # Then
                self.assertEqual(sum(isinstance(x, asyncio.CancelledError) for x in results), 4)
                self.assertEqual((p.calls[key], p.completed[key], p.interrupted[key]), (108, 108, 8))
                self.assertFalse(p.frames)
        finally:
            current_profile.reset(token)

    # Тест-кейс: прерывание HTTP и работа фоновой задачи.
    async def test_background_and_failed_http(self):
        """Тест-кейс: исключение HTTP. Ожидается изоляция фоновой работы и завершение контекста."""
        # Given
        bg = []
        runtime = object.__new__(AsyncResources)
        runtime.closing = False
        runtime.tasks = set()
        runtime._finalizers = set()
        finalized = asyncio.Event()

        async def finalize(task):
            bg.append(current_profile.get())
            finalized.set()

        async def detached():
            bg.append(current_profile.get())

        async def failed(scope, receive, send):
            await runtime.spawn(detached(), name="testing", finalize=finalize)
            await asyncio.wait_for(finalized.wait(), 1)
            raise asyncio.CancelledError()

        # When
        with patch("app.web.request_profile.logger.info") as log:
            with self.assertRaises(asyncio.CancelledError):
                await collect(RequestProfileMiddleware(failed), request_scope())
        # Then
        record = json.loads(log.call_args.args[1])
        self.assertFalse(record["complete"])
        self.assertEqual(record["body_bytes"], 0)
        self.assertEqual(bg, [None, None])
        self.assertIsNone(current_profile.get())
