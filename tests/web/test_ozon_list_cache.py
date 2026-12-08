import asyncio
import gzip
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.core.constants import JOBS
from app.core.request_profile import RequestProfile, current_profile
from app.dto.ozon_cabinet import OzonCabinetRecord
from app.dto.ozon_economics import OzonProductListRequest, OzonProducts
from app.dto.ozon_product_list import OzonProductList
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_resources import AsyncResources
from app.infrastructure.orm import InboundSupplySnapshotRecord
from app.infrastructure.ozon_cabinet_repository import OzonCabinetConflict
from app.infrastructure.ozon_list_cache import OzonListCache
from app.infrastructure.ozon_list_revision import ListRevision, OzonListRevisionReader, RevisionUnavailable
from app.main import create_app
from app.web.json_gzip import OZON_API
from tests.web.test_ozon_product_list import product


class ListCacheTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.day = date(2026, 12, 2)
        self.revision = ListRevision((), None)
        self.scopes = {"one": ("a", "b"), "two": ("a", "b"), "limited": ("b",)}
        self.enabled = True

        async def version():
            return self.revision

        config = settings.model_copy(
            update={
                "ozon_list_cache_enabled": True,
                "ozon_list_cache_seconds": 120,
                "ozon_list_cache_slots": 1,
                "ozon_list_cache_queue": 16,
                "ozon_list_cache_waiters": 96,
                "ozon_list_cache_entries": 128,
                "ozon_list_cache_entry_bytes": 16 << 20,
                "ozon_list_cache_bytes": 64 << 20,
                "ozon_list_cache_timeout": 180,
                "ozon_json_gzip": True,
                "json_gzip_min_bytes": 0,
            }
        )
        self.enterContext(patch("app.main.settings", config))
        self.service = OzonListCache(config, version, lambda: self.day)
        self.addAsyncCleanup(self.service.close)
        self.resources = SimpleNamespace(ozon_list_cache=self.service)
        users = {k: SimpleNamespace(is_active=True, login=k, full_name=k) for k in self.scopes}
        app = create_app(
            SimpleNamespace(
                identity=SimpleNamespace(
                    user_for_token=Mock(side_effect=lambda token: users.get(token.value))
                )
            )
        )
        app.state.async_resources = self.resources
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

        def preview(user):
            if not self.enabled:
                raise HTTPException(404)

        def report(res, query, *, custom, list_only, today=None):
            self.assertTrue(list_only)
            return OzonProducts(
                products=tuple(product(s, partial=s == "b") for s in query.stores),
                period_days=(query.period_to - query.period_from).days + 1,
                period_mode="custom" if custom else "preset",
                period_from=query.period_from,
                period_to=query.period_to,
                last_complete_day=query.period_to,
            )

        self.loader = self.enterContext(
            patch("app.web.routers.ozon_economics.load_products", AsyncMock(side_effect=report))
        )
        self.enterContext(patch("app.web.routers.ozon_economics.require_preview", side_effect=preview))
        self.enterContext(
            patch(
                "app.web.routers.ozon_economics.accessible_stores",
                side_effect=lambda u, _: self.scopes[u.login],
            )
        )

    def get(self, q="", user="one", encoding="gzip"):
        headers = {"Accept-Encoding": encoding, "Accept": "application/json"}
        if user:
            headers["Cookie"] = "paketa_session=" + user
        return self.client.get(OZON_API + "/products" + q, headers=headers)

    # Тест-кейс: совместимость кодировок, фильтров и авторизации.
    async def test_access_and_encodings(self):
        """Тест-кейс: HIT и изменение прав. Ожидается выдача только разрешённых магазинов."""
        # Given
        a = "?date_from=2026-11-20&date_to=2026-11-26&store=a"
        b = "?store=a&date_to=2026-11-26&date_from=2026-11-20"
        first = await self.get(a)
        # When
        with (
            patch("gzip.compress", side_effect=AssertionError),
            patch("app.infrastructure.ozon_list_cache._adapter.dump_json", side_effect=AssertionError),
        ):
            same = await self.get(b, "two", "identity")
            warm = await self.get(a)
        # Then
        self.assertEqual((first.status_code, same.status_code, warm.status_code), (200, 200, 200))
        self.assertEqual(first.content, same.content)
        self.assertEqual(first.headers["content-encoding"], "gzip")
        self.assertNotIn("content-encoding", same.headers)
        self.assertEqual(int(same.headers["content-length"]), len(same.content))
        self.assertEqual(
            int(first.headers["content-length"]),
            len(gzip.compress(first.content, compresslevel=settings.json_gzip_level, mtime=0)),
        )
        self.assertIn("Accept-Encoding", same.headers["vary"])
        self.assertEqual(first.headers["cache-control"], "private, no-store")
        self.assertNotIn("etag", warm.headers)
        self.assertEqual(self.loader.await_count, 1)
        self.assertEqual((await self.get(a, None)).status_code, 401)
        self.assertEqual((await self.get(a, "limited")).status_code, 403)
        self.assertEqual((await self.get("?period_days=-1")).status_code, 422)
        self.assertEqual((await self.get(a, encoding="*;q=0")).status_code, 406)
        self.enabled = False
        self.assertEqual((await self.get(a)).status_code, 404)
        self.enabled = True
        self.assertEqual(self.loader.await_count, 1)
        restricted = await self.get(user="limited")
        full = await self.get()
        self.assertEqual([p["store_slug"] for p in restricted.json()["products"]], ["b"])
        self.assertEqual(len(full.json()["products"]), 2)
        self.scopes["one"] = ("b",)
        self.assertEqual((await self.get(a)).status_code, 403)
        self.assertEqual((await self.get()).content, restricted.content)

    # Тест-кейс: границы московского дня, тип периода и инвалидация.
    async def test_generations(self):
        """Тест-кейс: разные ключи и смена источников. Ожидается независимая пересборка."""
        # Given
        first = await self.get()
        self.assertEqual(first.json()["period_to"], "2026-12-01")
        # When
        result = await self.get("?date_from=2026-11-25&date_to=2026-12-01")
        self.assertEqual(result.json()["period_mode"], "custom")
        await self.get("?period_days=14")
        await self.get("?store=b")
        await self.get("?store=a")
        before = self.loader.await_count
        self.service.invalidate_store("a")
        self.revision = ListRevision((), None, stores=(("a", "new"),))
        unaffected = await self.get("?store=b")
        await self.get("?store=a")
        # Then
        self.assertEqual(self.loader.await_count, before)
        await self.service._refresh_reports()
        self.assertEqual(self.loader.await_count, before + 4)
        self.assertEqual(
            (await self.get("?store=b")).headers["x-ozon-report-version"],
            unaffected.headers["x-ozon-report-version"],
        )
        self.revision = ListRevision((), uuid4())
        await self.service._refresh_reports()
        self.assertEqual(self.loader.await_count, before + 9)
        self.day = date(2026, 12, 3)
        new_day = await self.get()
        self.assertEqual(new_day.json()["period_to"], "2026-12-02")

    # Тест-кейс: смена поколения при незавершённой общей сборке.
    async def test_retry_after_invalidation(self):
        """Тест-кейс: одновременные клиенты. Ожидается одна новая сборка после смены версии."""
        # Given
        old = self.loader.side_effect
        entered = asyncio.Event()
        release = asyncio.Event()

        async def delayed(*args, **kwargs):
            if not entered.is_set():
                entered.set()
                await release.wait()
            return old(*args, **kwargs)

        self.loader.side_effect = delayed
        # When
        tasks = [asyncio.create_task(self.get()) for _ in range(10)]
        await asyncio.wait_for(entered.wait(), 5)
        self.revision = ListRevision((), uuid4())
        release.set()
        results = await asyncio.gather(*tasks)
        # Then
        self.assertTrue(all(r.status_code == 200 and r.content == results[0].content for r in results))
        self.assertEqual(self.loader.await_count, 2)
        self.assertEqual(self.service.cache.entries, 1)
        await self.get()
        self.assertEqual(self.loader.await_count, 2)

    # Тест-кейс: неудачная проверка версии и отключение пилота.
    async def test_unavailable_and_disabled(self):
        """Тест-кейс: ошибка версии. Готовая версия доступна, холодный отчёт возвращает 503."""
        # Given
        ok = await self.get()
        self.service._read = AsyncMock(side_effect=RevisionUnavailable)
        # When
        warm = await self.get()
        cold = await self.get("?store=a")
        self.service.enabled = False
        with patch("app.dto.ozon_economics.datetime") as clock:
            clock.now.return_value.date.return_value = self.day
            fallback = await self.get()
        # Then
        self.assertEqual((warm.status_code, warm.content), (200, ok.content))
        self.assertEqual((cold.status_code, cold.headers["retry-after"]), (503, "1"))
        self.assertEqual((fallback.status_code, fallback.content), (200, ok.content))
        self.assertEqual(self.loader.await_count, 2)

    # Тест-кейс: сохранение настроек кабинета и отказ из-за конфликта.
    async def test_store_write_invalidation(self):
        """Тест-кейс: изменение настроек. Фоновая сборка обновляет затронутые выборки после успеха."""
        # Given
        await self.get()
        await self.get("?store=a")
        await self.get("?store=b")
        method = AsyncMock(side_effect=[OzonCabinetConflict(), OzonCabinetRecord(store_slug="a", revision=1)])
        url = OZON_API + "/cabinets/a"
        data = {"revision": 0, "goals": {}}
        headers = {"Cookie": "paketa_session=one"}
        with patch(
            "app.web.routers.ozon_economics.ozon_cabinet_service", return_value=SimpleNamespace(save=method)
        ):
            # When
            self.assertEqual((await self.client.put(url, json=data, headers=headers)).status_code, 409)
            await self.get("?store=a")
            self.assertEqual(self.loader.await_count, 3)
            self.assertEqual((await self.client.put(url, json=data, headers=headers)).status_code, 200)
            self.revision = ListRevision((), None, stores=(("a", str(uuid4())),))
            # Then
            await self.get("?store=b")
            self.assertEqual(self.loader.await_count, 3)
            await self.get("?store=a")
            await self.get()
            self.assertEqual(self.loader.await_count, 3)
            await self.service._refresh_reports()
            self.assertEqual(self.loader.await_count, 5)

    # Тест-кейс: инициатор уходит, профилирование общей работы продолжается.
    async def test_detached_build_profile(self):
        """Тест-кейс: отмена инициатора. Ожидается ровно один профиль сборки со своим SQL."""
        # Given
        started = asyncio.Event()
        release = asyncio.Event()
        selection = OzonProductListRequest().query_on(("a",), self.day)

        async def load():
            started.set()
            await release.wait()
            profile = current_profile.get()
            profile.record_sql("SELECT 1", (), 0.001)
            return OzonProductList(
                ok=True,
                products=(),
                period_mode="preset",
                period_days=7,
                period_from=selection.period_from,
                period_to=selection.period_to,
                last_complete_day=selection.period_to,
            )

        parent = RequestProfile()
        token = current_profile.set(parent)
        try:
            with patch("app.application.ozon_report_profile.logger.info") as logged:
                first = asyncio.create_task(
                    self.service.lookup(("a",), selection, False, self.day, None, load)
                )
                await asyncio.wait_for(started.wait(), 5)
                second = asyncio.create_task(
                    self.service.lookup(("a",), selection, False, self.day, None, load)
                )
                await asyncio.sleep(0)
                # When
                first.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await first
                parent.closed = True
                release.set()
                await second
                # Then
                logged.assert_called_once()
                self.assertEqual(json.loads(logged.call_args.args[1])["sql"], 1)
                self.assertEqual(parent.sql, {})
        finally:
            release.set()
            current_profile.reset(token)

    # Тест-кейс: отключение HTTP-сжатия и завершение ресурсов.
    async def test_gzip_off_and_resources_shutdown(self):
        """Тест-кейс: переключатель gzip. Ожидается identity на HIT и отмена сборки при закрытии ресурсов."""
        # Given
        with patch("app.main.settings", settings.model_copy(update={"ozon_json_gzip": False})):
            app = create_app(
                SimpleNamespace(
                    identity=SimpleNamespace(
                        user_for_token=Mock(return_value=SimpleNamespace(is_active=True, login="one"))
                    )
                )
            )
        app.state.async_resources = self.resources
        # When
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test", cookies={"paketa_session": "one"}
        ) as client:
            first = await client.get(OZON_API + "/products", headers={"Accept-Encoding": "gzip"})
            hit = await client.get(OZON_API + "/products", headers={"Accept-Encoding": "gzip"})
        # Then
        self.assertEqual((hit.status_code, hit.content), (200, first.content))
        self.assertNotIn("content-encoding", hit.headers)
        self.assertEqual(self.loader.await_count, 1)
        with tempfile.TemporaryDirectory() as tmp:
            resources = AsyncResources(database=AsyncDatabase(url="", path=Path(tmp) / "unused.db"))
            entered = asyncio.Event()

            async def waiting():
                entered.set()
                await asyncio.Event().wait()

            async with resources:
                pending = asyncio.create_task(
                    resources.ozon_list_cache.cache.get_or_load("closing", frozenset(), waiting)
                )
                await asyncio.wait_for(entered.wait(), 5)
            with self.assertRaises(asyncio.CancelledError):
                await pending
            self.assertTrue(resources.ozon_list_cache.cache.closed)
            self.assertEqual(resources.ozon_list_cache.cache.flights, 0)

    # Тест-кейс: атомарный маркер и коммит состояния задания из другого процесса.
    async def test_external_revision(self):
        """Тест-кейс: внешний писатель. Веб-процесс публикует новую версию в фоне."""
        # Given
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "jobs.db"
            marker = Path(tmp) / "marker"
            with closing(sqlite3.connect(db)) as conn:
                conn.execute("create table sync_job_states(name text primary key, last_success_at text)")
                conn.execute(
                    "CREATE TABLE ozon_economics_store_revisions (store_slug TEXT PRIMARY KEY, version TEXT)"
                )
            database = AsyncDatabase(url="", path=db)
            async with database.transaction(write=True) as connection:
                await connection.run_sync(table_for(InboundSupplySnapshotRecord).create)
            self.service._read = OzonListRevisionReader(database, marker)
            try:
                initial = await self.get()
                # When
                script = "from pathlib import Path; import sys,os,uuid; p=Path(sys.argv[1]); t=p.with_suffix('.tmp'); t.write_text(str(uuid.uuid4()),encoding='ascii'); os.replace(t,p)"
                subprocess.run([sys.executable, "-c", script, str(marker)], check=True)
                self.assertEqual((await self.get()).content, initial.content)
                self.assertEqual(self.loader.await_count, 1)
                await self.service._refresh_reports()
                marked = await self.get()
                self.assertNotEqual(
                    marked.headers["x-ozon-report-version"], initial.headers["x-ozon-report-version"]
                )
                subprocess.run(
                    [
                        sys.executable,
                        "-c",
                        "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute('insert into sync_job_states values (?,?)',(sys.argv[2], 'new')); c.commit()",
                        str(db),
                        JOBS.ozon_prices.name,
                    ],
                    check=True,
                )
                self.assertEqual(
                    (await self.get()).headers["x-ozon-report-version"],
                    marked.headers["x-ozon-report-version"],
                )
                await self.service._refresh_reports()
                latest = await self.get()
                # Then
                self.assertEqual(self.loader.await_count, 3)
                marker.write_text("invalid", encoding="ascii")
                await self.service._refresh_reports()
                warm = await self.get()
                self.assertEqual((warm.status_code, warm.content), (200, latest.content))
                self.assertEqual(
                    warm.headers["x-ozon-report-version"], latest.headers["x-ozon-report-version"]
                )
            finally:
                await database.close()
