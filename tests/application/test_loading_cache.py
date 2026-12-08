import asyncio
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch

from app.application.loading_cache import (
    BuildCapacity,
    CacheBusy,
    CacheInvalidated,
    CacheLimits,
    LoadingCache,
)
from app.application.ozon_versioned_cache import OzonVersionedCache, SourceRefresh
from app.core.constants import OZON_REPORTS
from app.core.request_profile import CacheState


class CacheTests(unittest.IsolatedAsyncioTestCase):
    def make(self, **changes):
        self.now = 0.0
        limits = CacheLimits(ttl=5, entries=3, bytes=10, entry_bytes=8, slots=2, queue=4, waiters=20)
        cache = LoadingCache(replace(limits, **changes), len, clock=lambda: self.now)
        self.addAsyncCleanup(cache.close)
        return cache

    # Тест-кейс: новый снимок источника обнаруживается между запросами.
    async def test_source_revision_refreshes_an_active_cache(self):
        """Тест-кейс: версия меняется после первого чтения. Ожидается фоновая сборка и доступный старый ответ."""
        # Given
        cache = OzonVersionedCache[str, str, str](
            CacheLimits(ttl=1, entries=3, bytes=20, entry_bytes=8, slots=1, queue=2, waiters=10),
            len,
            capacity=BuildCapacity(1, 2),
        )
        self.addAsyncCleanup(cache.close)
        version = AsyncMock(return_value="old")
        started = asyncio.Event()
        release = asyncio.Event()

        async def assemble(revision):
            if revision == "new":
                started.set()
                await release.wait()
            return revision

        source = SourceRefresh(scope="store", read=version, build=AsyncMock(side_effect=assemble))
        # When
        with patch(
            "app.application.ozon_versioned_cache.OZON_REPORTS",
            replace(OZON_REPORTS, report_probe_seconds=0.01),
        ):
            cold = await cache.lookup_source("product", source)
            version.return_value = "new"
            await asyncio.wait_for(started.wait(), 2)
            stale = await asyncio.gather(*(cache.lookup_source("product", source) for _ in range(5)))
            release.set()
            async with asyncio.timeout(2):
                while cache.flights:
                    await asyncio.sleep(0.005)
            ready = await cache.lookup_source("product", source)
        # Then
        self.assertEqual((cold.value, ready.value), ("old", "new"))
        self.assertEqual([(item.value, item.state) for item in stale], [("old", CacheState.STALE)] * 5)
        self.assertEqual(source.build.await_count, 2)
        self.assertEqual((cache.entries, cache.stats.size), (1, 3))

    # Тест-кейс: TTL и вытеснение по двум ограничениям.
    async def test_retention(self):
        """Тест-кейс: управляемые часы. Ожидается LRU с учётом всех байтов и строгого TTL."""
        # Given
        cache = self.make(entries=2)

        def load(key, data):
            return cache.get_or_load(key, frozenset({key}), AsyncMock(return_value=data))

        # When
        self.assertEqual((await load("a", b"123")).state, CacheState.MISS)
        await load("b", b"456")
        self.assertEqual((await load("a", b"x")).value, b"123")
        await load("c", b"789")
        await load("huge", b"0" * 9)
        # Then
        self.assertIsNone(cache.get("b"))
        self.assertEqual((cache.entries, cache.stats.size, cache.stats.oversized), (2, 6, 1))
        await load("d", b"4" * 8)
        self.assertEqual((cache.entries, cache.stats.size, cache.stats.evicted), (1, 8, 3))
        self.now = 5
        self.assertEqual((await load("d", b"new")).state, CacheState.EXPIRED)
        cache.invalidate("d")
        self.assertIsNone(cache.get("d"))
        for limits in ({"ttl": 0}, {"bytes": 0}, {"entries": 0}, {"entry_bytes": 0}):
            disabled = self.make(**limits)
            for _ in range(2):
                result = await disabled.get_or_load("k", frozenset(), AsyncMock(return_value=b"x"))
                self.assertEqual(result.value, b"x")
            self.assertEqual((disabled.entries, disabled.stats.builds), (0, 2))

    # Тест-кейс: общая сборка переживает отмену и таймаут клиентов.
    async def test_waiters_and_cancellation(self):
        """Тест-кейс: десять читателей. Ожидается одна сборка, включая отмену инициатора."""
        # Given
        cache = self.make()
        entered = asyncio.Event()
        release = asyncio.Event()

        async def loader():
            entered.set()
            await release.wait()
            return b"ok"

        def start():
            return asyncio.create_task(cache.get_or_load("a", frozenset({"s"}), loader))

        # When
        clients = [start() for _ in range(10)]
        await entered.wait()
        clients[0].cancel()
        with self.assertRaises(TimeoutError):
            await cache.get_or_load("a", frozenset({"s"}), loader, timeout=0)
        release.set()
        first, *rest = await asyncio.gather(*clients, return_exceptions=True)
        # Then
        self.assertIsInstance(first, asyncio.CancelledError)
        self.assertTrue(all(r.state == CacheState.WAIT and r.value == b"ok" for r in rest))
        self.assertEqual((cache.stats.builds, cache.stats.waiting, cache.flights), (1, 0, 0))
        cache.invalidate_group("s")
        entered.clear()
        release.clear()
        only = start()
        await entered.wait()
        only.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await only
        release.set()
        self.assertEqual((await start()).value, b"ok")
        self.assertEqual(cache.stats.builds, 2)

    # Тест-кейс: устаревшие задачи и исключения не попадают в кеш.
    async def test_invalidation_error_and_shutdown(self):
        """Тест-кейс: публикация после инвалидации. Ожидается выдача только нового поколения."""
        # Given
        cache = self.make()
        entered = asyncio.Event()
        release = asyncio.Event()

        async def old():
            entered.set()
            await release.wait()
            return b"old"

        # When
        clients = [asyncio.create_task(cache.get_or_load("a", frozenset({"s"}), old)) for _ in range(3)]
        await entered.wait()
        cache.invalidate_group("s")
        self.assertEqual(
            (await cache.get_or_load("a", frozenset({"s"}), AsyncMock(return_value=b"new"))).value, b"new"
        )
        release.set()
        # Then
        self.assertTrue(
            all(
                isinstance(r, CacheInvalidated)
                for r in await asyncio.gather(*clients, return_exceptions=True)
            )
        )
        self.assertEqual(cache.get("a"), b"new")
        for exc in (RuntimeError, asyncio.CancelledError):
            with self.assertRaises(exc):
                await cache.get_or_load("x", frozenset(), AsyncMock(side_effect=exc))
            self.assertIsNone(cache.get("x"))
        self.assertEqual(
            (await cache.get_or_load("x", frozenset(), AsyncMock(return_value=b"x"))).value, b"x"
        )
        release.clear()
        entered.clear()
        pending = asyncio.create_task(cache.get_or_load("z", frozenset(), old))
        await entered.wait()
        await cache.close()
        with self.assertRaises(asyncio.CancelledError):
            await pending
        self.assertEqual((cache.entries, cache.flights, cache.stats.waiting), (0, 0, 0))
        with self.assertRaises(CacheBusy):
            await cache.get_or_load("z", frozenset(), old)

    # Тест-кейс: разные ключи могут строиться одновременно.
    async def test_independent_groups_and_slots(self):
        """Тест-кейс: два слота. Ожидается одновременная работа независимых ключей."""
        # Given
        cache = self.make(slots=2)
        release = asyncio.Event()
        entered = [asyncio.Event(), asyncio.Event()]

        async def loader(index):
            entered[index].set()
            await release.wait()
            return b"x"

        # When
        tasks = [
            asyncio.create_task(cache.get_or_load(i, frozenset({str(i)}), lambda i=i: loader(i)))
            for i in range(2)
        ]
        await asyncio.wait_for(asyncio.gather(*(event.wait() for event in entered)), 2)
        self.assertEqual(cache.stats.active, 2)
        cache.invalidate_group("0")
        release.set()
        first, second = await asyncio.gather(*tasks, return_exceptions=True)
        # Then
        self.assertIsInstance(first, CacheInvalidated)
        self.assertEqual(second.value, b"x")
        self.assertEqual(cache.get(1), b"x")
        self.assertIsNone(cache.get(0))

    # Тест-кейс: ограничение очереди, активных сборок и ожидающих клиентов.
    async def test_admission(self):
        """Тест-кейс: разные ключи. Ожидается свободный HIT при занятом слоте и ограниченная очередь."""
        # Given
        cache = self.make(slots=1, queue=1, waiters=3)
        entered = asyncio.Event()
        release = asyncio.Event()
        await cache.get_or_load("hot", frozenset(), AsyncMock(return_value=b"h"))

        async def slow():
            entered.set()
            await release.wait()
            return b"x"

        def start(k):
            return asyncio.create_task(cache.get_or_load(k, frozenset(), slow))

        # When
        clients = [start("a"), start("b"), start("a")]
        await entered.wait()
        with self.assertRaises(CacheBusy):
            await cache.get_or_load("a", frozenset(), slow)
        with self.assertRaises(CacheBusy):
            await cache.get_or_load("c", frozenset(), slow)
        # Then
        self.assertEqual((await cache.get_or_load("hot", frozenset(), slow)).state, CacheState.HIT)
        self.assertEqual((cache.flights, cache.stats.active), (2, 1))
        release.set()
        await asyncio.gather(*clients)
        self.assertEqual((cache.flights, cache.stats.waiting, cache.stats.builds), (0, 0, 3))
