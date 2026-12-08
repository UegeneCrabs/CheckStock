import asyncio
import gzip
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from app.application.ozon_products_cache import OzonProductsCache
from app.core.request_profile import RequestProfile, current_profile
from app.dto.ozon_economics import OzonProducts, OzonReportRequest
from app.infrastructure.ozon_products_report import watch_advertising_imports


class CacheTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.q = OzonReportRequest().query(("trusthome",))
        self.result = OzonProducts(
            products=(),
            period_days=7,
            period_from=self.q.period_from,
            period_to=self.q.period_to,
            period_mode="test",
            last_complete_day=self.q.period_to,
        )
        self.load = AsyncMock(return_value=self.result)
        self.cache = OzonProductsCache(1800, asyncio.create_task)
        self.addCleanup(self.cache.close)

    # Тест-кейс: одновременные клиенты и повторное использование готового результата.
    async def test_singleflight_representations_and_store_switch(self):
        """Тест-кейс: HIT и смена магазинов. Ожидается одна сборка на группу доступных магазинов."""
        # Given
        from app.application.ozon_products_cache import _products_json

        # When
        entries = await asyncio.gather(
            *(self.cache.get(self.q, self.load, accepts_gzip=bool(i % 2)) for i in range(10))
        )
        # Then
        self.assertTrue(all(x is entries[0] for x in entries))
        self.assertEqual(gzip.decompress(entries[0].gzip_body), entries[0].body)
        self.load.assert_awaited_once()
        with (
            patch.object(_products_json, "dump_json", side_effect=AssertionError),
            patch("gzip.compress", side_effect=AssertionError),
        ):
            for flag in (True, False):
                self.assertIs(entries[0], await self.cache.get(self.q, self.load, accepts_gzip=flag))
        other = OzonReportRequest().query(("other",))
        self.assertEqual((await self.cache.get(other, self.load, accepts_gzip=True)).query, other)
        self.assertEqual(self.load.await_count, 2)

    # Тест-кейс: просроченный кеш и нулевой TTL.
    async def test_stale_and_zero_ttl(self):
        """Тест-кейс: STALE и BYPASS. Ожидается одна фоновая сборка и пересчёт при нулевом TTL."""
        # Given
        with patch("app.application.ozon_products_cache.monotonic", return_value=0):
            old = await self.cache.get(self.q, self.load, accepts_gzip=True)
        started = asyncio.Event()
        unblock = asyncio.Event()

        async def slow(q):
            started.set()
            await unblock.wait()
            return self.result

        # When
        p = RequestProfile()
        token = current_profile.set(p)
        try:
            results = await asyncio.gather(
                *(self.cache.get(self.q, slow, accepts_gzip=True) for _ in range(10))
            )
            self.assertEqual(p.cache["products"], "STALE")
            await asyncio.wait_for(started.wait(), 1)
            refresh = self.cache._refresh_task
            unblock.set()
            await refresh
        finally:
            current_profile.reset(token)
        # Then
        self.assertTrue(all(x is old for x in results))
        self.assertIsNot(old, self.cache._entry)
        zero = OzonProductsCache(0, asyncio.create_task)
        for flag in (False, True):
            value = await zero.get(self.q, self.load, accepts_gzip=flag)
            self.assertEqual(bool(value.gzip_body), flag)
        self.assertIsNone(zero._entry)
        self.assertEqual(self.load.await_count, 3)

    # Тест-кейс: источник перестал публиковать маркер и стандартный отчёт достиг жёсткого возраста.
    async def test_standard_age_is_bounded_even_when_marker_stops(self):
        """Тест-кейс: возраст выше предела. Ожидается ошибка источника вместо старого тела и восстановление."""
        # Given
        cache = OzonProductsCache(3, asyncio.create_task, timed_refresh=False, max_age=5, retry_seconds=2)
        self.addCleanup(cache.close)
        clock = "app.application.ozon_products_cache.monotonic"

        # When
        with patch(clock, return_value=0):
            initial = await cache.get(self.q, self.load, accepts_gzip=True)
        self.load.side_effect = TimeoutError
        with patch(clock, return_value=6), self.assertRaises(TimeoutError):
            await cache.get(self.q, self.load, accepts_gzip=True)
        self.load.side_effect = None
        with patch(clock, return_value=7):
            recovered = await cache.get(self.q, self.load, accepts_gzip=True)

        # Then
        self.assertIsNot(initial, recovered)
        self.assertEqual(self.load.await_count, 3)

    # Тест-кейс: публикация по завершённому импорту.
    async def test_import_marker(self):
        """Тест-кейс: маркер импорта. Ожидается обновление при смене UUID после первой публикации."""
        # Given
        fake = SimpleNamespace(
            ozon_products_cache=SimpleNamespace(
                refresh=AsyncMock(return_value=SimpleNamespace(gzip_body=b"x"))
            )
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "marker"
            path.write_text(str(uuid4()))
            calls = 0

            async def tick(delay):
                nonlocal calls
                if delay == 0:
                    return
                calls += 1
                if calls == 2:
                    path.write_text(str(uuid4()))
                if calls == 3:
                    raise asyncio.CancelledError()

            # When
            with patch("app.infrastructure.ozon_products_report.asyncio.sleep", side_effect=tick):
                with self.assertRaises(asyncio.CancelledError):
                    await watch_advertising_imports(fake, path)
            # Then
            self.assertEqual(fake.ozon_products_cache.refresh.await_count, 2)
