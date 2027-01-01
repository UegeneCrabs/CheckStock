import asyncio
import json
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from contextvars import Context
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime, timedelta
from functools import partial
from hashlib import sha256
from time import perf_counter
from uuid import uuid4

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
from app.application.ozon_versioned_cache import OzonVersionedCache, SourceRefresh
from app.config import Settings
from app.core.constants import (
    OZON_HISTORY,
    OZON_LOGISTICS,
    OZON_MARGIN,
    OZON_REPORTS,
    TIME,
    OzonCacheBuildResult,
    OzonCacheRefreshCause,
)
from app.core.logging_config import log_tags, tagged_logger
from app.core.request_profile import CacheState, cache_state, current_profile, stage
from app.dto.ozon_economics import OzonProductsQuery, OzonReportPublication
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
from app.infrastructure.ozon_table_publications import OzonTablePublications, TableSnapshot

TARGET_NAMESPACE = "ozon.reports.target_price.v1"
FULL_NAMESPACE = "ozon.products.full.v3"
DETAIL_NAMESPACE = "ozon.product.detail.v3"
LIST_NAMESPACE = "ozon.products.list.v3"
METRICS_NAMESPACE = "ozon.products.metrics.v3"
HISTORY_NAMESPACE = "ozon.history.v1"
PROFIT_NAMESPACE = "ozon.reports.unit_profit.v1"
RETAINED_NAMESPACES = frozenset((FULL_NAMESPACE, LIST_NAMESPACE, METRICS_NAMESPACE, TARGET_NAMESPACE))
logger = tagged_logger(__name__, "ozon", "report_cache")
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
    revision: ListRevision | None
    gzip_level: int | None
    published: bool = False

    def publication_scope(self) -> str:
        selection = self.selection.model_dump(mode="json")
        selection["stores"] = sorted(set(self.selection.stores))
        scope = [
            self.namespace,
            OZON_LOGISTICS.formula_version,
            OZON_MARGIN.formula_version,
            self.access,
            selection,
            self.custom,
            self.today.isoformat(),
            self.gzip_level,
        ]
        return sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True, slots=True, kw_only=True)
class PublishedListBytes(TableSnapshot):
    revision: ListRevision
    refresh_after: float
    store_edit: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ReportStoreEdit:
    number: int
    cause: OzonCacheRefreshCause
    store: str = ""


NO_STORE_EDIT = ReportStoreEdit(number=0, cause=OzonCacheRefreshCause.SOURCE_REVISION)


@dataclass(frozen=True, slots=True)
class EditableReportVersion:
    revision: ListRevision
    edit: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ReportBuildTrigger:
    cause: OzonCacheRefreshCause
    jobs: tuple[str, ...] = ()
    sources: tuple[str, ...] = ()
    changed_stores: tuple[str, ...] = ()

    @classmethod
    def from_revisions(
        cls, before: ListRevision, after: ListRevision, edit: ReportStoreEdit
    ) -> "ReportBuildTrigger":
        jobs = {name for name, _ in set(before.imports) ^ set(after.imports)}
        sources = {item.source for item in set(before.sources) ^ set(after.sources)}
        if before.marker != after.marker:
            sources.add("advertising_import_marker")
        if before.advertising != after.advertising:
            sources.add("advertising_files")
        old_stores, new_stores = dict(before.stores), dict(after.stores)
        changed_stores = {
            store
            for store in old_stores.keys() | new_stores.keys()
            if old_stores.get(store) != new_stores.get(store)
        }
        return cls(
            cause=edit.cause if edit.store in changed_stores else OzonCacheRefreshCause.SOURCE_REVISION,
            jobs=tuple(sorted(jobs)),
            sources=tuple(sorted(sources)),
            changed_stores=tuple(sorted(changed_stores)),
        )


@dataclass(slots=True)
class ReportRefresh:
    cache: LoadingCache[ListKey, JsonBytes]
    build: Callable[[], Awaitable[JsonBytes]]
    active_until: float
    prepare_missing: bool
    retry_at: float = 0


@dataclass(frozen=True, slots=True)
class ScopedReportKey:
    query: OzonHistoryQuery | OzonProfitQuery
    access: tuple[str, ...]
    stores: tuple[str, ...]
    day: date
    period_from: date
    comparison_from: date | None
    level: int | None


class OzonListCache:
    def __init__(
        self,
        config: Settings,
        revision: RevisionReader,
        today: Callable[[], date] = calculation_day,
        *,
        publications: OzonTablePublications | None = None,
    ) -> None:
        self.enabled = config.ozon_list_cache_enabled
        self.publications = publications
        self.publication_event = asyncio.Event()
        self.full_enabled = config.ozon_full_cache_enabled
        self.target_enabled = config.ozon_target_cache_enabled
        self.dimensions_retry = config.ozon_dimensions_retry
        self.timeout = config.ozon_list_cache_timeout
        self.refresh_seconds = config.ozon_report_refresh_seconds
        self.profit_category_refresh = config.ozon_category_cache_seconds or float("inf")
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
        self.detail_cache: OzonVersionedCache[ListKey, JsonBytes, EditableReportVersion] = OzonVersionedCache(
            replace(
                self.cache.limits,
                ttl=config.ozon_detail_cache_seconds,
                bytes=config.ozon_detail_cache_bytes,
                entry_bytes=config.ozon_detail_entry_bytes,
                entries=config.ozon_detail_cache_entries,
            ),
            lambda value: value.size,
            capacity=self.addressed,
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
        self.history_cache: OzonVersionedCache[ScopedReportKey, JsonBytes, EditableReportVersion] = (
            OzonVersionedCache(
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
        )
        self.profit_cache: OzonVersionedCache[ScopedReportKey, JsonBytes, EditableReportVersion] = (
            OzonVersionedCache(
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
        self._watched: OrderedDict[ListKey, ReportRefresh] = OrderedDict()
        self._watcher: asyncio.Task[None] | None = None
        self._store_edits: dict[str, ReportStoreEdit] = {}
        self._edit_number = 0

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

    def invalidate_store(
        self, store: str, *, cause: OzonCacheRefreshCause = OzonCacheRefreshCause.CABINET_SETTINGS
    ) -> None:
        for cache in (*self.list_caches, self.profit_cache):
            cache.invalidate_group("store:" + store)
        self._edit_number += 1
        self._store_edits[store] = ReportStoreEdit(number=self._edit_number, cause=cause, store=store)

    def _store_edit(self, key: ListKey) -> ReportStoreEdit:
        return self._latest_edit(key.selection.stores)

    def _latest_edit(self, stores: tuple[str, ...]) -> ReportStoreEdit:
        return max(
            (self._store_edits.get(store, NO_STORE_EDIT) for store in stores),
            key=lambda edit: edit.number,
            default=NO_STORE_EDIT,
        )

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
        cache: OzonVersionedCache[ScopedReportKey, JsonBytes, EditableReportVersion],
        report: RevisionReport,
        namespace: str,
        adapter: TypeAdapter[T],
        key: ScopedReportKey,
        capacity: BuildCapacity,
        load: Callable[[], Awaitable[T]],
        *,
        keep: Callable[[T], bool] | None = None,
    ) -> Lookup[JsonBytes]:
        lifetime = float("inf")

        async def read() -> EditableReportVersion:
            revision = await self._read_scoped(report, key.stores)
            edit = self._latest_edit(key.stores).number if report == RevisionReport.PROFIT else 0
            return EditableReportVersion(revision, edit)

        async def assemble(_: EditableReportVersion) -> JsonBytes:
            nonlocal lifetime
            with report_build(namespace):
                model = await load()
                if keep is not None:
                    lifetime = self.profit_category_refresh if keep(model) else 0
                return await json_bytes(adapter, model, key.level, threaded_json=self.threaded_json)

        try:
            hit = await cache.lookup_source(
                key,
                SourceRefresh(
                    scope=tuple(sorted(key.stores)),
                    read=read,
                    build=assemble,
                    current=lambda: self.today() == key.day,
                    timeout=self.timeout,
                    capacity=capacity,
                    value_ttl=lambda _: lifetime,
                ),
            )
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

    async def watch_publication[T](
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
    ) -> OzonReportPublication | None:
        if not cache.limits.ttl or cache.closed:
            return None
        key = self._key(namespace, access, selection, custom, day, level)
        value = cache.peek(key)
        self._watch(
            cache, key, partial(self._encode, adapter, namespace, level, load), prepare_missing=value is None
        )
        if self.publications is not None:
            return await self.publications.latest(key.publication_scope())
        return value.publication if isinstance(value, PublishedListBytes) else None

    @staticmethod
    def _key(
        namespace: str,
        access: tuple[str, ...],
        selection: OzonProductsQuery,
        custom: bool,
        day: date,
        level: int | None,
        revision: ListRevision | None = None,
    ) -> ListKey:
        return ListKey(
            namespace,
            tuple(sorted(set(access))),
            selection,
            custom,
            day - timedelta(days=1) if custom else selection.period_to,
            day,
            revision,
            level,
            published=revision is None,
        )

    async def _encode[T](
        self,
        adapter: TypeAdapter[T],
        namespace: str,
        level: int | None,
        load: Callable[[], Awaitable[T]],
    ) -> JsonBytes:
        encoded = await json_bytes(
            adapter,
            await load(),
            level,
            threaded_json=self.threaded_json
            and namespace in (FULL_NAMESPACE, LIST_NAMESPACE, METRICS_NAMESPACE),
        )
        return encoded.for_cache(self.identity_limit) if namespace == FULL_NAMESPACE else encoded

    def _watch(
        self,
        cache: LoadingCache[ListKey, JsonBytes],
        key: ListKey,
        build: Callable[[], Awaitable[JsonBytes]],
        *,
        prepare_missing: bool = False,
    ) -> ReportRefresh:
        active_until = cache.clock() + OZON_REPORTS.report_watch_seconds
        refresh = self._watched.get(key)
        if refresh is None:
            refresh = ReportRefresh(cache, build, active_until, prepare_missing)
            self._watched[key] = refresh
        else:
            refresh.active_until = active_until
            refresh.prepare_missing |= prepare_missing
            self._watched.move_to_end(key)
        while len(self._watched) > sum(cache.limits.entries for cache in self.list_caches):
            self._watched.popitem(last=False)
        if self._watched and (self._watcher is None or self._watcher.done()):
            self._watcher = asyncio.create_task(self._watch_reports(), context=Context())
        return refresh

    async def _watch_reports(self) -> None:
        while self._watched:
            await asyncio.sleep(OZON_REPORTS.report_probe_seconds)
            await self._refresh_reports()

    async def _refresh_reports(self) -> None:
        day = self.today()
        due: list[tuple[ListKey, ReportRefresh]] = []
        for key, refresh in tuple(self._watched.items()):
            now = refresh.cache.clock()
            if key.today != day or refresh.active_until <= now:
                del self._watched[key]
            elif refresh.retry_at <= now:
                due.append((key, refresh))
        if not due:
            return
        stores = tuple(sorted({store for key, _ in due for store in key.selection.stores}))
        try:
            revision = await self.revision(stores)
        except (RevisionUnavailable, CacheBusy, TimeoutError):
            return
        for key, refresh in due:
            if self._watched.get(key) is not refresh or refresh.active_until <= refresh.cache.clock():
                continue
            ready = refresh.cache.peek(key)
            if ready is None and not refresh.prepare_missing:
                if refresh.cache.needs_load(replace(key, published=False)):
                    del self._watched[key]
                continue
            trigger = ReportBuildTrigger(cause=OzonCacheRefreshCause.VERSION_REQUEST)
            if isinstance(ready, PublishedListBytes):
                current = revision.scoped(key.selection.stores)
                edit = self._store_edit(key)
                edited = edit.number != ready.store_edit
                if current != ready.revision:
                    trigger = ReportBuildTrigger.from_revisions(
                        ready.revision, current, edit if edited else NO_STORE_EDIT
                    )
                elif key.namespace == TARGET_NAMESPACE and edited:
                    trigger = ReportBuildTrigger(cause=edit.cause, changed_stores=(edit.store,))
                elif ready.refresh_after <= refresh.cache.clock():
                    trigger = ReportBuildTrigger(cause=OzonCacheRefreshCause.REFRESH_INTERVAL)
                else:
                    continue
            try:
                result = await self._refresh(key, refresh, trigger)
                if isinstance(result.value, PublishedListBytes):
                    continue
            except Exception:
                pass
            refresh.retry_at = refresh.cache.clock() + OZON_REPORTS.report_retry_seconds

    async def _refresh(
        self, key: ListKey, refresh: ReportRefresh, trigger: ReportBuildTrigger
    ) -> Lookup[JsonBytes]:
        cache = refresh.cache
        stores = key.selection.stores
        capacity = self.capacity_for(key.selection if key.namespace == TARGET_NAMESPACE else None)

        async def assemble() -> JsonBytes:
            started = perf_counter()
            started_at = datetime.now(UTC)
            build_id = uuid4()
            tags = log_tags(*stores)
            logger.info(
                "ozon_cache_build_started report=%s build_id=%s reason=%s period_from=%s period_to=%s "
                "stock=%s jobs=%s sources=%s changed_stores=%s",
                key.namespace,
                build_id,
                trigger.cause,
                key.selection.period_from,
                key.selection.period_to,
                key.selection.stock,
                ",".join(trigger.jobs) or "-",
                ",".join(trigger.sources) or "-",
                ",".join(trigger.changed_stores) or "-",
                extra=tags,
            )
            publication: OzonReportPublication | None = None
            outcome = OzonCacheBuildResult.FAILED
            error_type = "-"
            try:
                with report_build(key.namespace):
                    if self.today() != key.today:
                        raise CacheInvalidated
                    edit_number = self._store_edit(key).number
                    revision = await self.revision(stores)
                    encoded = await refresh.build()
                    if (
                        await self.revision(stores, publishing=True) != revision
                        or self.today() != key.today
                        or (key.namespace == TARGET_NAMESPACE and self._store_edit(key).number != edit_number)
                    ):
                        raise CacheInvalidated
                    capacity.check_deadline()
                    limits = cache.limits
                    if not limits.entries or encoded.size > min(limits.bytes, limits.entry_bytes):
                        cache.stats.oversized += 1
                        outcome = OzonCacheBuildResult.OVERSIZED
                        return encoded
                    snapshot = TableSnapshot(
                        encoded.body,
                        encoded.gzip_body,
                        encoded.identity_size,
                        publication=OzonReportPublication(version=build_id, published_at=datetime.now(UTC)),
                    )
                    if self.publications is not None and key.namespace in (FULL_NAMESPACE, METRICS_NAMESPACE):
                        snapshot = await self.publications.publish(
                            key.publication_scope(), revision, started_at, snapshot, self.refresh_seconds
                        )
                    published = PublishedListBytes(
                        snapshot.body,
                        snapshot.gzip_body,
                        snapshot.identity_size,
                        publication=snapshot.publication,
                        revision=revision,
                        refresh_after=cache.clock() + self.refresh_seconds,
                        store_edit=edit_number,
                    )
                    cache.remember({key: published}, retain=True)
                    refresh.prepare_missing = False
                    if cache.peek(key) is published:
                        publication = published.publication
                        if key.namespace in (FULL_NAMESPACE, METRICS_NAMESPACE):
                            self.publication_event.set()
                            self.publication_event = asyncio.Event()
                    else:
                        outcome = OzonCacheBuildResult.NOT_RETAINED
                    return published
            except CacheInvalidated:
                outcome = OzonCacheBuildResult.INVALIDATED
                raise
            except asyncio.CancelledError:
                outcome = OzonCacheBuildResult.CANCELLED
                raise
            except Exception as error:
                error_type = type(error).__name__
                raise
            finally:
                duration = (perf_counter() - started) * TIME.milliseconds_per_second
                if publication is not None:
                    logger.info(
                        "ozon_cache_published report=%s version=%s reason=%s duration_ms=%.3f published_at=%s",
                        key.namespace,
                        publication.version,
                        trigger.cause,
                        duration,
                        publication.published_at.astimezone(TIME.moscow_timezone).isoformat(
                            timespec="milliseconds"
                        ),
                        extra=tags,
                    )
                else:
                    log = logger.debug if outcome == OzonCacheBuildResult.CANCELLED else logger.warning
                    log(
                        "ozon_cache_build_finished report=%s build_id=%s reason=%s outcome=%s "
                        "duration_ms=%.3f error_type=%s",
                        key.namespace,
                        build_id,
                        trigger.cause,
                        outcome,
                        duration,
                        error_type,
                        extra=tags,
                    )

        return await cache.get_or_load(
            replace(key, published=False),
            frozenset(),
            assemble,
            timeout=self.timeout,
            value_ttl=lambda _: 0,
            capacity=capacity,
            scope=tuple(sorted(stores)),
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
        requested_version: str | None = None,
    ) -> Lookup[JsonBytes]:
        result: Lookup[JsonBytes]
        if namespace == DETAIL_NAMESPACE and cache is self.detail_cache and cache.limits.ttl:
            key = self._key(namespace, access, selection, custom, day, level)
            refresh_after = float("inf")

            async def read() -> EditableReportVersion:
                revision = await self.revision(selection.stores)
                return EditableReportVersion(revision, self._store_edit(key).number)

            async def assemble(_: EditableReportVersion) -> JsonBytes:
                nonlocal refresh_after
                with report_build(namespace):
                    model = await load()
                    refresh_after = lifetime(model) if lifetime is not None else float("inf")
                    return await json_bytes(adapter, model, level)

            try:
                result = await self.detail_cache.lookup_source(
                    key,
                    SourceRefresh(
                        scope=tuple(sorted(selection.stores)),
                        read=read,
                        build=assemble,
                        current=lambda: self.today() == day,
                        timeout=self.timeout,
                        value_ttl=lambda _: refresh_after,
                    ),
                    wait_for_fresh=bool(requested_version),
                )
                self._profile_state(cache, namespace, result.state)
                return result
            finally:
                self._profile_metrics(cache)
        retained = (
            namespace in RETAINED_NAMESPACES
            and cache.limits.ttl
            and lifetime is None
            and (not selection.article or namespace == TARGET_NAMESPACE)
        )
        if retained:
            key = self._key(namespace, access, selection, custom, day, level)
            if self.today() != day:
                raise CacheInvalidated
            refresh = self._watch(cache, key, partial(self._encode, adapter, namespace, level, load))
            value = cache.get(key)
            try:
                if (
                    requested_version
                    and self.publications
                    and (
                        not isinstance(value, PublishedListBytes)
                        or str(value.publication.version) != requested_version
                    )
                ):
                    snapshot = await self.publications.snapshot(key.publication_scope())
                    if snapshot is not None:
                        return Lookup(snapshot, CacheState.HIT, 0, 0)
                edit = self._store_edit(key)
                if isinstance(value, PublishedListBytes) and (
                    namespace != TARGET_NAMESPACE or value.store_edit == edit.number
                ):
                    result = Lookup(value, CacheState.HIT, 0, 0)
                else:
                    trigger = (
                        ReportBuildTrigger(cause=edit.cause, changed_stores=(edit.store,))
                        if isinstance(value, PublishedListBytes)
                        else ReportBuildTrigger(cause=OzonCacheRefreshCause.CACHE_MISS)
                    )
                    result = await self._refresh(key, refresh, trigger)
            except Exception:
                if value is None or self.today() != day:
                    raise
                result = Lookup(value, CacheState.STALE, 0, 0)
            finally:
                self._profile_metrics(cache)
            self._profile_state(cache, namespace, result.state)
            return result

        version = await self.revision(selection.stores)
        key = self._key(namespace, access, selection, custom, day, level, version)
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
            self._profile_state(cache, namespace, result.state)
            return result
        finally:
            self._profile_metrics(cache)

    @staticmethod
    def _profile_state(cache: LoadingCache[ListKey, JsonBytes], namespace: str, state: CacheState) -> None:
        cache_state(
            {
                LIST_NAMESPACE: "product_list",
                METRICS_NAMESPACE: "product_metrics",
                TARGET_NAMESPACE: "target_price",
            }.get(namespace, "products"),
            state if cache.limits.ttl else CacheState.BYPASS,
        )

    def _profile_metrics(self, cache: LoadingCache[ListKey, JsonBytes]) -> None:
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
        self._watched.clear()
        if self._watcher is not None:
            self._watcher.cancel()
            await asyncio.gather(self._watcher, return_exceptions=True)
        await asyncio.gather(*(cache.close() for cache in self.caches))
