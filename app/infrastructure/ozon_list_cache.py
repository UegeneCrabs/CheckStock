import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timedelta

from pydantic import TypeAdapter

from app.application.json_representation import JsonBytes, json_bytes
from app.application.loading_cache import (
    BuildCapacity,
    CacheBusy,
    CacheInvalidated,
    CacheLimits,
    LoadingCache,
    Lookup,
)
from app.application.ozon_report_profile import report_build
from app.config import Settings
from app.core.constants import OZON_HISTORY, OZON_REPORTS, TIME
from app.core.request_profile import CacheState, cache_state, current_profile, stage
from app.dto.ozon_economics import OzonProductsQuery
from app.dto.ozon_history import OzonHistory, OzonHistoryQuery
from app.dto.ozon_product_list import OzonProductList
from app.dto.ozon_reports import OzonProfitQuery, OzonProfitReport
from app.infrastructure.ozon_list_revision import (
    ListRevision,
    OzonListRevisionReader,
    RevisionReader,
    RevisionUnavailable,
)
from app.infrastructure.ozon_source_revisions import RevisionReport

TARGET_NAMESPACE = "ozon.reports.target_price.v1"
FULL_NAMESPACE = "ozon.products.full.v1"
DETAIL_NAMESPACE = "ozon.product.detail.v1"
LIST_NAMESPACE = "ozon.products.list.v1"
METRICS_NAMESPACE = "ozon.products.metrics.v1"
HISTORY_NAMESPACE = "ozon.history.v1"
PROFIT_NAMESPACE = "ozon.reports.unit_profit.v1"
_history_adapter = TypeAdapter(OzonHistory)
_profit_adapter = TypeAdapter(OzonProfitReport)
_adapter = TypeAdapter(OzonProductList)


def calculation_day() -> date:
    return datetime.now(TIME.moscow_timezone).date()


@dataclass(frozen=True, slots=True)
class ListKey:
    namespace: str
    access: tuple[str, ...]
    selection: OzonProductsQuery
    custom: bool
    last_complete_day: date
    today: date
    revision: ListRevision
    gzip_level: int | None


@dataclass(frozen=True, slots=True)
class ScopedReportKey:
    query: OzonHistoryQuery | OzonProfitQuery
    access: tuple[str, ...]
    stores: tuple[str, ...]
    day: date
    period_from: date
    comparison_from: date | None
    revision: ListRevision
    level: int | None


class OzonListCache:
    def __init__(
        self, config: Settings, revision: RevisionReader, today: Callable[[], date] = calculation_day
    ) -> None:
        self.enabled = config.ozon_list_cache_enabled
        self.full_enabled = config.ozon_full_cache_enabled
        self.target_enabled = config.ozon_target_cache_enabled
        self.dimensions_retry = config.ozon_dimensions_retry
        self.timeout = config.ozon_list_cache_timeout
        self.threaded_json = config.ozon_report_threaded_json
        self.identity_limit = config.ozon_large_identity_limit
        self.identity_streams = BuildCapacity(
            OZON_REPORTS.identity_stream_slots, 0, build_seconds=OZON_REPORTS.identity_stream_timeout
        )
        self.capacity = BuildCapacity(
            config.ozon_list_cache_slots,
            config.ozon_list_cache_queue,
            queue_seconds=config.ozon_report_queue_timeout,
            build_seconds=config.ozon_report_run_timeout,
            scope_limit=OZON_REPORTS.scope_limit,
        )
        self.addressed = (
            BuildCapacity(
                config.ozon_addressed_slots,
                config.ozon_addressed_queue,
                queue_seconds=config.ozon_report_queue_timeout,
                build_seconds=config.ozon_report_run_timeout,
                scope_limit=OZON_REPORTS.scope_limit,
            )
            if config.ozon_addressed_slots
            else self.capacity
        )
        self.cache: LoadingCache[ListKey, JsonBytes] = LoadingCache(
            CacheLimits(
                ttl=config.ozon_list_cache_seconds,
                entries=config.ozon_list_cache_entries,
                bytes=config.ozon_list_cache_bytes,
                entry_bytes=config.ozon_list_cache_entry_bytes,
                slots=config.ozon_list_cache_slots,
                queue=config.ozon_list_cache_queue,
                waiters=config.ozon_list_cache_waiters,
            ),
            lambda value: value.size,
            capacity=self.capacity,
        )
        self.full_cache: LoadingCache[ListKey, JsonBytes] = LoadingCache(
            replace(
                self.cache.limits,
                ttl=config.ozon_full_cache_seconds,
                bytes=config.ozon_full_cache_bytes,
                entry_bytes=config.ozon_full_entry_bytes,
                entries=config.ozon_full_cache_entries,
            ),
            lambda value: value.size,
            capacity=self.capacity,
        )
        self.detail_cache: LoadingCache[ListKey, JsonBytes] = LoadingCache(
            replace(
                self.cache.limits,
                ttl=config.ozon_detail_cache_seconds,
                bytes=config.ozon_detail_cache_bytes,
                entry_bytes=config.ozon_detail_entry_bytes,
                entries=config.ozon_detail_cache_entries,
            ),
            lambda value: value.size,
            capacity=self.capacity,
        )
        self.target_cache: LoadingCache[ListKey, JsonBytes] = LoadingCache(
            replace(
                self.cache.limits,
                ttl=config.ozon_target_cache_seconds,
                bytes=config.ozon_target_cache_bytes,
                entry_bytes=config.ozon_target_entry_bytes,
                entries=config.ozon_target_cache_entries,
            ),
            lambda value: value.size,
            capacity=self.capacity,
        )
        self.history_cache: LoadingCache[ScopedReportKey, JsonBytes] = LoadingCache(
            replace(
                self.cache.limits,
                ttl=config.ozon_history_cache_seconds,
                entries=OZON_REPORTS.history_cache_entries,
                bytes=OZON_REPORTS.history_cache_bytes,
                entry_bytes=OZON_REPORTS.history_cache_entry_bytes,
            ),
            lambda value: value.size,
            capacity=self.addressed,
        )
        self.profit_cache: LoadingCache[ScopedReportKey, JsonBytes] = LoadingCache(
            replace(
                self.cache.limits,
                ttl=config.ozon_unit_profit_cache_seconds,
                entries=OZON_REPORTS.profit_cache_entries,
                bytes=OZON_REPORTS.profit_cache_bytes,
                entry_bytes=OZON_REPORTS.profit_cache_entry_bytes,
            ),
            lambda value: value.size,
            capacity=self.capacity,
        )
        self.list_caches = (self.cache, self.full_cache, self.detail_cache, self.target_cache)
        self.caches = (*self.list_caches, self.history_cache, self.profit_cache)
        self.source_revisions = False
        self._source_reader = revision if isinstance(revision, OzonListRevisionReader) else None
        self._scoped_revision_slots = asyncio.Semaphore(OZON_REPORTS.scoped_revision_slots)
        self.legacy_size: Callable[[], int] = lambda: 0
        self.today = today
        self._read = revision
        self._observed: ListRevision | None = None
        self._version_lock = asyncio.Lock()
        self._probes = 0
        self._revision_errors = 0

    def capacity_for(self, selection: OzonProductsQuery | None) -> BuildCapacity:
        if (
            selection is not None
            and selection.article
            and len(selection.stores) == 1
            and (selection.period_to - selection.period_from).days < OZON_REPORTS.addressed_period_days
        ):
            return self.addressed
        return self.capacity

    async def compute[T](
        self,
        load: Callable[[], Awaitable[T]],
        *,
        selection: OzonProductsQuery | None = None,
        day: date | None = None,
        scope: tuple[str, ...] = (),
    ) -> T:
        capacity = self.capacity_for(selection)
        group = selection.stores if selection is not None else scope
        async with capacity.slot(scope=tuple(sorted(group)) if group else None):
            if day is not None and self.today() != day:
                raise CacheInvalidated
            result = await load()
            capacity.check_deadline()
            if day is not None and self.today() != day:
                raise CacheInvalidated
            return result

    async def revision(self, stores: tuple[str, ...], *, publishing: bool = False) -> ListRevision:
        if not publishing and self._probes >= self.cache.limits.waiters:
            self.cache.stats.rejected += 1
            raise CacheBusy
        self._probes += 1
        try:
            async with asyncio.timeout(self.timeout):
                with stage("revision.lock"):
                    await self._version_lock.acquire()
                try:
                    with stage("revision.read"):
                        value = await self._read()
                    previous = self._observed
                    if previous is not None and value != previous:
                        if (
                            value.imports != previous.imports
                            or value.marker != previous.marker
                            or value.advertising != previous.advertising
                            or tuple(s for s in value.sources if not s.store)
                            != tuple(s for s in previous.sources if not s.store)
                        ):
                            for cache in self.list_caches:
                                cache.invalidate_group(LIST_NAMESPACE)
                        else:
                            old, new = dict(previous.stores), dict(value.stores)
                            old_sources = frozenset(previous.sources)
                            new_sources = frozenset(value.sources)
                            changed = {item.store for item in old_sources ^ new_sources}
                            changed.update(
                                store for store in old.keys() | new.keys() if old.get(store) != new.get(store)
                            )
                            for store in changed:
                                for cache in self.list_caches:
                                    cache.invalidate_group("store:" + store)
                    self._observed = value
                    return value.scoped(stores)
                finally:
                    self._version_lock.release()
        except RevisionUnavailable:
            self._revision_errors += 1
            if (profile := current_profile.get()) is not None:
                profile.cache_metrics["revision_errors"] = self._revision_errors
            raise
        finally:
            self._probes -= 1

    def invalidate_store(self, store: str) -> None:
        for cache in (*self.list_caches, self.profit_cache):
            cache.invalidate_group("store:" + store)

    def enable_source_revisions(self) -> None:
        if self._source_reader is not None:
            self._source_reader.extended = True
            self.source_revisions = True

    @property
    def history_enabled(self) -> bool:
        return bool(self.source_revisions and self.history_cache.limits.ttl)

    @property
    def profit_enabled(self) -> bool:
        return bool(self.source_revisions and self.profit_cache.limits.ttl)

    async def lookup_history(
        self,
        access: tuple[str, ...],
        query: OzonHistoryQuery,
        day: date,
        level: int | None,
        load: Callable[[], Awaitable[OzonHistory]],
    ) -> Lookup[JsonBytes]:
        period_from = day - timedelta(days=query.days - 1)
        comparison_from = period_from - timedelta(days=OZON_HISTORY.comparison_days)
        selection = OzonProductsQuery(
            stores=(query.store,), article=query.article, period_from=period_from, period_to=day
        )
        return await self._lookup_report(
            self.history_cache,
            RevisionReport.HISTORY,
            HISTORY_NAMESPACE,
            _history_adapter,
            ScopedReportKey(
                query=query,
                access=tuple(sorted(set(access))),
                stores=selection.stores,
                day=day,
                period_from=period_from,
                comparison_from=comparison_from,
                revision=await self._read_scoped(RevisionReport.HISTORY, selection.stores),
                level=level,
            ),
            self.capacity_for(selection),
            load,
        )

    async def lookup_profit(
        self,
        access: tuple[str, ...],
        stores: tuple[str, ...],
        query: OzonProfitQuery,
        day: date,
        level: int | None,
        load: Callable[[], Awaitable[OzonProfitReport]],
    ) -> Lookup[JsonBytes]:
        return await self._lookup_report(
            self.profit_cache,
            RevisionReport.PROFIT,
            PROFIT_NAMESPACE,
            _profit_adapter,
            ScopedReportKey(
                query=query,
                access=tuple(sorted(set(access))),
                stores=stores,
                day=day,
                period_from=query.date_from,
                comparison_from=None,
                revision=await self._read_scoped(RevisionReport.PROFIT, stores),
                level=level,
            ),
            self.capacity,
            load,
            keep=lambda value: not value.category_unavailable_stores,
        )

    async def _read_scoped(
        self, report: RevisionReport, stores: tuple[str, ...], *, publishing: bool = False
    ) -> ListRevision:
        reader = self._source_reader
        assert reader is not None
        if not publishing and self._probes >= self.cache.limits.waiters:
            raise CacheBusy
        self._probes += 1
        try:
            async with asyncio.timeout(self.timeout):
                with stage("revision.lock"):
                    await self._scoped_revision_slots.acquire()
                try:
                    with stage("revision.read"):
                        return await reader.report_revision(report, stores)
                finally:
                    self._scoped_revision_slots.release()
        finally:
            self._probes -= 1

    async def _lookup_report[T](
        self,
        cache: LoadingCache[ScopedReportKey, JsonBytes],
        report: RevisionReport,
        namespace: str,
        adapter: TypeAdapter[T],
        key: ScopedReportKey,
        capacity: BuildCapacity,
        load: Callable[[], Awaitable[T]],
        *,
        keep: Callable[[T], bool] | None = None,
    ) -> Lookup[JsonBytes]:
        group = frozenset((namespace, *("store:" + store for store in key.stores)))
        lifetime = cache.limits.ttl

        async def assemble() -> JsonBytes:
            nonlocal lifetime
            with report_build(namespace):
                if self.today() != key.day:
                    raise CacheInvalidated
                model = await load()
                if keep is not None and not keep(model):
                    lifetime = 0
                encoded = await json_bytes(adapter, model, key.level, threaded_json=self.threaded_json)
                del model
                if (
                    await self._read_scoped(report, key.stores, publishing=True) != key.revision
                    or self.today() != key.day
                ):
                    raise CacheInvalidated
                return encoded

        if self.today() != key.day:
            raise CacheInvalidated
        try:
            hit = await cache.get_or_load(
                key,
                group,
                assemble,
                timeout=self.timeout,
                value_ttl=lambda _: lifetime,
                capacity=capacity,
                scope=tuple(sorted(key.stores)),
            )
            if self.today() != key.day:
                raise CacheInvalidated
            cache_state("unit_profit" if report == RevisionReport.PROFIT else "history", hit.state)
            return hit
        finally:
            if (request_profile := current_profile.get()) is not None:
                request_profile.cache_metrics.update(
                    asdict(cache.stats),
                    entries=cache.entries,
                    flights=cache.flights,
                    report_bytes=self.legacy_size() + sum(c.stats.size for c in self.caches),
                )

    async def lookup(
        self,
        access: tuple[str, ...],
        selection: OzonProductsQuery,
        custom: bool,
        day: date,
        level: int | None,
        load: Callable[[], Awaitable[OzonProductList]],
    ) -> Lookup[JsonBytes]:
        return await self.lookup_as(
            self.cache, LIST_NAMESPACE, _adapter, access, selection, custom, day, level, load
        )

    async def lookup_as[T](
        self,
        cache: LoadingCache[ListKey, JsonBytes],
        namespace: str,
        adapter: TypeAdapter[T],
        access: tuple[str, ...],
        selection: OzonProductsQuery,
        custom: bool,
        day: date,
        level: int | None,
        load: Callable[[], Awaitable[T]],
        *,
        lifetime: Callable[[T], float] | None = None,
    ) -> Lookup[JsonBytes]:
        version = await self.revision(selection.stores)
        key = ListKey(
            namespace,
            tuple(sorted(set(access))),
            selection,
            custom,
            day - timedelta(days=1) if custom else selection.period_to,
            day,
            version,
            level,
        )
        groups = frozenset((LIST_NAMESPACE, *("store:" + s for s in selection.stores)))

        ttl = cache.limits.ttl
        capacity = self.capacity_for(selection if namespace in (DETAIL_NAMESPACE, TARGET_NAMESPACE) else None)

        async def build() -> JsonBytes:
            nonlocal ttl
            with report_build(namespace):
                if self.today() != day:
                    raise CacheInvalidated
                model = await load()
                if lifetime:
                    ttl = lifetime(model)
                encoded = await json_bytes(
                    adapter,
                    model,
                    level,
                    threaded_json=self.threaded_json
                    and namespace in (FULL_NAMESPACE, LIST_NAMESPACE, METRICS_NAMESPACE),
                )
                if namespace == FULL_NAMESPACE:
                    encoded = encoded.for_cache(self.identity_limit)
                del model
                if await self.revision(selection.stores, publishing=True) != version or self.today() != day:
                    raise CacheInvalidated
                return encoded

        if self.today() != day:
            raise CacheInvalidated
        try:
            result = await cache.get_or_load(
                key,
                groups,
                build,
                timeout=self.timeout,
                value_ttl=(lambda _: ttl) if lifetime else None,
                capacity=capacity,
                scope=tuple(sorted(selection.stores)),
            )
            if self.today() != day:
                raise CacheInvalidated
            cache_state(
                {
                    LIST_NAMESPACE: "product_list",
                    METRICS_NAMESPACE: "product_metrics",
                    TARGET_NAMESPACE: "target_price",
                }.get(namespace, "products"),
                result.state if cache.limits.ttl else CacheState.BYPASS,
            )
            return result
        finally:
            if (request_profile := current_profile.get()) is not None:
                request_profile.cache_metrics.update(
                    asdict(cache.stats),
                    entries=cache.entries,
                    flights=cache.flights,
                    report_bytes=self.legacy_size() + sum(c.stats.size for c in self.caches),
                    slots_peak=self.capacity.peak,
                    slots_rejected=self.capacity.rejected,
                    slot_timeouts=self.capacity.queue_timeouts,
                    build_timeouts=self.capacity.build_timeouts,
                    addressed_peak=self.addressed.peak,
                    addressed_rejected=self.addressed.rejected,
                    revision_errors=self._revision_errors,
                )

    async def close(self) -> None:
        await asyncio.gather(*(cache.close() for cache in self.caches))
