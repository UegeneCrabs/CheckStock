import asyncio
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Hashable
from contextvars import Context
from dataclasses import dataclass
from time import monotonic

from app.application.loading_cache import BuildCapacity, CacheInvalidated, CacheLimits, LoadingCache, Lookup
from app.core.constants import OZON_REPORTS
from app.core.request_profile import CacheState


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceRefresh[V, R: Hashable]:
    scope: Hashable
    read: Callable[[], Awaitable[R]]
    build: Callable[[R], Awaitable[V]]
    timeout: float | None = None
    capacity: BuildCapacity | None = None
    value_ttl: Callable[[V], float] | None = None
    current: Callable[[], bool] | None = None
    validate: Callable[[R], Awaitable[bool]] | None = None


@dataclass(frozen=True, slots=True)
class WatchedRefresh[V, R: Hashable]:
    source: SourceRefresh[V, R]
    until: float


class OzonVersionedCache[K: Hashable, V, R: Hashable](LoadingCache[K, V]):
    def __init__(
        self,
        limits: CacheLimits,
        weight: Callable[[V], int],
        *,
        capacity: BuildCapacity,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        super().__init__(
            limits, weight, capacity=capacity, clock=clock, refresh_retry=OZON_REPORTS.report_retry_seconds
        )
        self._watched: OrderedDict[K, WatchedRefresh[V, R]] = OrderedDict()
        self._watcher: asyncio.Task[None] | None = None

    async def lookup_source(
        self, key: K, source: SourceRefresh[V, R], *, wait_for_fresh: bool = False
    ) -> Lookup[V]:
        if source.current is not None and not source.current():
            raise CacheInvalidated
        try:
            revision = await source.read()
        except Exception:
            if (
                not wait_for_fresh
                and (source.current is None or source.current())
                and (previous := self.get(key)) is not None
            ):
                self._track(key, source)
                return Lookup(previous, CacheState.STALE, 0, 0)
            raise
        return await self.lookup_observed(key, source, revision, wait_for_fresh=wait_for_fresh)

    async def lookup_observed(
        self, key: K, source: SourceRefresh[V, R], revision: R, *, wait_for_fresh: bool = False
    ) -> Lookup[V]:
        result = await self._lookup(key, source, revision, wait_for_fresh=wait_for_fresh)
        if source.current is not None and not source.current():
            raise CacheInvalidated
        self._track(key, source)
        return result

    def _track(self, key: K, source: SourceRefresh[V, R]) -> None:
        if not self.closed and self.peek(key) is not None:
            self._watched[key] = WatchedRefresh(source, self.clock() + OZON_REPORTS.report_watch_seconds)
            self._watched.move_to_end(key)
            while len(self._watched) > self.limits.entries:
                self._watched.popitem(last=False)
            if self._watcher is None or self._watcher.done():
                self._watcher = asyncio.create_task(self._watch(), context=Context())

    async def _lookup(
        self, key: K, source: SourceRefresh[V, R], revision: R, *, wait_for_fresh: bool = False
    ) -> Lookup[V]:
        async def assemble() -> V:
            if source.current is not None and not source.current():
                raise CacheInvalidated
            value = await source.build(revision)
            valid = await source.validate(revision) if source.validate else await source.read() == revision
            if not valid or (source.current is not None and not source.current()):
                raise CacheInvalidated
            return value

        return await self.get_or_load(
            key,
            frozenset(),
            assemble,
            timeout=source.timeout,
            capacity=source.capacity,
            scope=source.scope,
            value_ttl=source.value_ttl or (lambda _: float("inf")),
            revision=revision,
            wait_for_fresh=wait_for_fresh,
        )

    async def _watch(self) -> None:
        while self._watched:
            await asyncio.sleep(OZON_REPORTS.report_probe_seconds)
            revisions: dict[Hashable, R] = {}
            failed: set[Hashable] = set()
            for key, watched in tuple(self._watched.items()):
                if self._watched.get(key) is not watched:
                    continue
                source = watched.source
                if (
                    watched.until <= self.clock()
                    or self.peek(key) is None
                    or (source.current is not None and not source.current())
                ):
                    del self._watched[key]
                    continue
                if source.scope in failed:
                    continue
                try:
                    if source.scope not in revisions:
                        revisions[source.scope] = await source.read()
                except Exception:
                    failed.add(source.scope)
                    continue
                if self._watched.get(key) is not watched or self.peek(key) is None:
                    continue
                try:
                    await self._lookup(key, source, revisions[source.scope])
                except Exception:
                    continue

    async def close(self) -> None:
        self._watched.clear()
        if self._watcher is not None:
            self._watcher.cancel()
            await asyncio.gather(self._watcher, return_exceptions=True)
        await super().close()
