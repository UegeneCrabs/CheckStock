import asyncio
from collections.abc import Awaitable, Callable, Coroutine
from contextvars import Context
from dataclasses import dataclass
from time import monotonic

from pydantic import TypeAdapter

from app.application.json_representation import json_bytes
from app.application.loading_cache import BuildCapacity, CacheInvalidated, CacheLimits, LoadingCache
from app.application.ozon_cache_revision import AdvertisingInputVersion, ReportRevision
from app.application.ozon_report_profile import report_build
from app.core.constants import WEB
from app.core.request_profile import CacheState, cache_state, current_profile
from app.dto.ozon_economics import OzonProducts, OzonProductsQuery, OzonReportRequest

_products_json = TypeAdapter(OzonProducts)
_no_advertising_files = AdvertisingInputVersion()
type ReportLoader = Callable[[OzonProductsQuery], Awaitable[OzonProducts]]


@dataclass(frozen=True, slots=True, kw_only=True)
class CachedOzonProducts:
    query: OzonProductsQuery
    expires_at: float
    body: bytes
    gzip_body: bytes
    edits: tuple[tuple[str, str], ...] = ()
    advertising: AdvertisingInputVersion = _no_advertising_files
    revision: ReportRevision | None = None
    identity_size: int = 0
    hard_expires_at: float = float("inf")


class OzonProductsCache:
    def __init__(
        self,
        ttl_seconds: int,
        spawn_refresh: Callable[[Coroutine[object, object, None]], asyncio.Task[None]],
        *,
        timed_refresh: bool = True,
        revision: Callable[[tuple[str, ...]], Awaitable[ReportRevision]] | None = None,
        limits: CacheLimits | None = None,
        capacity: BuildCapacity | None = None,
        wait_seconds: float | None = None,
        entry_limit: int | None = None,
        gzip_enabled: bool = True,
        threaded_json: bool = False,
        identity_limit: int | None = None,
        max_age: int | None = None,
        retry_seconds: int | None = None,
    ) -> None:
        self.ttl_seconds = ttl_seconds
        self._timed_refresh = timed_refresh
        self._spawn_refresh = spawn_refresh
        self._entry: CachedOzonProducts | None = None
        self._refresh_task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()
        self._timer: asyncio.TimerHandle | None = None
        self._closed = False
        self.revision = revision
        self.wait_seconds = wait_seconds
        self.entry_limit = entry_limit
        self.gzip_enabled = gzip_enabled
        self.threaded_json = threaded_json
        self.identity_limit = identity_limit
        self.max_age = max_age
        self.retry_seconds = retry_seconds if retry_seconds is not None else ttl_seconds
        self._refresh_at = 0.0
        self.pending: (
            LoadingCache[tuple[OzonProductsQuery, ReportRevision, bool], CachedOzonProducts] | None
        ) = LoadingCache(limits, lambda entry: 0, capacity=capacity) if limits is not None else None

    @property
    def size(self) -> int:
        return len(self._entry.body) + len(self._entry.gzip_body) if self._entry else 0

    async def get(
        self, query: OzonProductsQuery, load: ReportLoader, *, accepts_gzip: bool
    ) -> CachedOzonProducts:
        if self.revision is not None:
            revision = await self.revision(query.stores)
            if OzonReportRequest().query(query.stores).period_to != query.period_to:
                raise CacheInvalidated
            entry = self._entry
            if (
                entry is not None
                and entry.query == query
                and entry.revision == revision
                and monotonic() < entry.hard_expires_at
            ):
                if monotonic() >= entry.expires_at and (self._timed_refresh or self.max_age is not None):
                    cache_state("products", CacheState.STALE)
                    self._start_refresh(entry, load)
                else:
                    cache_state("products", CacheState.HIT)
                return entry
            entry = await self._checked_build(
                query, load, revision, compress=self.gzip_enabled and (bool(self.ttl_seconds) or accepts_gzip)
            )
            if self._entry is entry:
                self._schedule(entry, load)
            return entry
        if not self.ttl_seconds:
            cache_state("products", CacheState.BYPASS)
            return await self._build(query, load, compress=accepts_gzip)
        entry = self._entry
        if entry is not None and entry.query == query and monotonic() < entry.hard_expires_at:
            if monotonic() >= entry.expires_at and (self._timed_refresh or self.max_age is not None):
                cache_state("products", CacheState.STALE)
                self._start_refresh(entry, load)
            else:
                cache_state("products", CacheState.HIT)
            return entry
        async with self._lock:
            entry = self._entry
            if entry is None or entry.query != query or monotonic() >= entry.hard_expires_at:
                cache_state("products", CacheState.MISS)
                entry = await self._build(query, load)
                self._schedule(entry, load)
            else:
                cache_state("products", CacheState.HIT)
            return entry

    async def refresh(self, query: OzonProductsQuery, load: ReportLoader) -> CachedOzonProducts:
        async with self._lock:
            return await self._build(query, load)

    async def _build(
        self, query: OzonProductsQuery, load: ReportLoader, *, compress: bool = True
    ) -> CachedOzonProducts:
        if self.revision is not None:
            return await self._checked_build(
                query, load, await self.revision(query.stores), compress=compress and self.gzip_enabled
            )
        entry = await self._encode(query, load, compress)
        if self.ttl_seconds:
            self._entry = entry
        return entry

    async def _checked_build(
        self, query: OzonProductsQuery, load: ReportLoader, revision: ReportRevision, *, compress: bool
    ) -> CachedOzonProducts:
        pending, read = self.pending, self.revision
        assert pending is not None and read is not None

        async def assemble() -> CachedOzonProducts:
            with report_build("ozon.products.standard.v1"):
                if OzonReportRequest().query(query.stores).period_to != query.period_to:
                    raise CacheInvalidated
                entry = await self._encode(query, load, compress, revision)
                if (
                    revision != await read(query.stores)
                    or OzonReportRequest().query(query.stores).period_to != query.period_to
                ):
                    raise CacheInvalidated
                pending.capacity.check_deadline()
                if self.ttl_seconds and not self._closed:
                    if self.entry_limit is None or len(entry.body) + len(entry.gzip_body) <= self.entry_limit:
                        self._entry = entry
                        self._refresh_at = 0.0
                    else:
                        self._entry = None
                        if self._timer is not None:
                            self._timer.cancel()
                            self._timer = None
                return entry

        result = await pending.get_or_load(
            (query, revision, compress), frozenset(), assemble, timeout=self.wait_seconds
        )
        cache_state("products", result.state if self.ttl_seconds else CacheState.BYPASS)
        if (profile := current_profile.get()) is not None:
            profile.cache_metrics.update(wait_ms=round(result.wait_ms, 3), slot_ms=round(result.slot_ms, 3))
        return result.value

    async def _encode(
        self,
        query: OzonProductsQuery,
        load: ReportLoader,
        compress: bool,
        revision: ReportRevision | None = None,
    ) -> CachedOzonProducts:
        encoded = await json_bytes(
            _products_json,
            await load(query),
            WEB.ozon_products_gzip_level if compress else None,
            threaded_json=self.threaded_json,
        )
        encoded = encoded.for_cache(self.identity_limit)
        now = monotonic()
        return CachedOzonProducts(
            query=query,
            expires_at=now + self.ttl_seconds,
            body=encoded.body,
            gzip_body=encoded.gzip_body,
            identity_size=encoded.identity_size,
            edits=revision.stores if revision else (),
            advertising=revision.advertising if revision else _no_advertising_files,
            revision=revision,
            hard_expires_at=now + self.max_age if self.max_age is not None else float("inf"),
        )

    def close(self) -> None:
        self._closed = True
        self._entry = None
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _schedule(self, entry: CachedOzonProducts, load: ReportLoader, *, retry: bool = False) -> None:
        if self._entry is not entry:
            return
        if self._timer is not None:
            self._timer.cancel()
        delay = self.retry_seconds if retry else self.ttl_seconds
        if self._timed_refresh and not self._closed and monotonic() + delay < entry.hard_expires_at:
            self._timer = asyncio.get_running_loop().call_later(
                delay, self._start_refresh, entry, load, context=Context()
            )

    def _start_refresh(self, entry: CachedOzonProducts, load: ReportLoader) -> None:
        now = monotonic()
        if self._closed or self._entry is not entry or now < self._refresh_at or now >= entry.hard_expires_at:
            return
        if self._refresh_task is None or self._refresh_task.done():
            self._refresh_task = self._spawn_refresh(self._refresh(entry, load))

    async def _refresh(self, previous: CachedOzonProducts, load: ReportLoader) -> None:
        async with self._lock:
            if self._entry is previous:
                entry = previous
                try:
                    query = OzonReportRequest().query(previous.query.stores)
                    entry = await self._build(query, load)
                finally:
                    self._refresh_task = None
                    if entry is previous:
                        self._refresh_at = monotonic() + self.retry_seconds
                    self._schedule(entry, load, retry=entry is previous)
