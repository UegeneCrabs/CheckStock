import asyncio
from collections import OrderedDict
from collections.abc import AsyncIterator, Awaitable, Callable, Hashable, Mapping
from contextlib import AsyncExitStack, asynccontextmanager
from contextvars import Context, ContextVar
from dataclasses import dataclass, replace
from time import monotonic

from app.core.request_profile import CacheState, stage


class CacheBusy(Exception):
    pass


class CacheInvalidated(Exception):
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class CacheLimits:
    ttl: float
    entries: int
    bytes: int
    entry_bytes: int
    slots: int
    queue: int
    waiters: int


@dataclass(frozen=True, slots=True)
class Entry[V]:
    value: V
    size: int
    expires: float
    groups: frozenset[str]
    revision: Hashable | None = None
    retry_at: float = 0


@dataclass(slots=True)
class Flight[V]:
    groups: frozenset[str]
    revision: Hashable | None = None
    task: asyncio.Task[V] | None = None
    invalid: bool = False
    slot_ms: float = 0
    clients: int = 0


@dataclass(frozen=True, slots=True)
class Lookup[V]:
    value: V
    state: CacheState
    wait_ms: float
    slot_ms: float


@dataclass(slots=True)
class CacheStats:
    builds: int = 0
    hits: int = 0
    misses: int = 0
    waits: int = 0
    expired: int = 0
    invalidated: int = 0
    evicted: int = 0
    oversized: int = 0
    errors: int = 0
    rejected: int = 0
    waiting: int = 0
    active: int = 0
    size: int = 0


class BuildCapacity:
    def __init__(
        self,
        slots: int,
        queue: int,
        *,
        queue_seconds: float | None = None,
        build_seconds: float | None = None,
        scope_limit: int | None = None,
    ) -> None:
        self.semaphore = asyncio.Semaphore(slots)
        self.limit = slots + queue
        self.queue_seconds = queue_seconds
        self.build_seconds = build_seconds
        self.scope_limit = scope_limit
        self._scopes: dict[Hashable, int] = {}
        self.accepted = 0
        self.active = 0
        self.peak = 0
        self.rejected = 0
        self.queue_timeouts = 0
        self.build_timeouts = 0
        self._deadline: ContextVar[float | None] = ContextVar("report_build_deadline", default=None)

    def check_deadline(self) -> None:
        deadline = self._deadline.get()
        if deadline is not None and asyncio.get_running_loop().time() >= deadline:
            self.build_timeouts += 1
            raise TimeoutError

    @asynccontextmanager
    async def slot(
        self,
        gate: asyncio.Lock | None = None,
        *,
        scope: Hashable | None = None,
        enforce_build_timeout: bool = True,
    ) -> AsyncIterator[float]:
        group = scope if scope is not None else gate
        limited = group is not None and self.scope_limit is not None
        waiting = self._scopes.get(group, 0) if limited else 0
        if self.accepted >= self.limit or (self.scope_limit is not None and waiting >= self.scope_limit):
            self.rejected += 1
            raise CacheBusy
        self.accepted += 1
        if limited:
            self._scopes[group] = waiting + 1
        started = monotonic()
        try:
            async with AsyncExitStack() as stack:
                with stage("capacity.queue"):
                    async with asyncio.timeout(self.queue_seconds) as queue_timer:
                        try:
                            if gate is not None:
                                await stack.enter_async_context(gate)
                            await self.semaphore.acquire()
                        except asyncio.CancelledError:
                            if queue_timer.expired():
                                self.queue_timeouts += 1
                            raise
                try:
                    self.active += 1
                    self.peak = max(self.peak, self.active)
                    with stage("capacity.work"):
                        async with asyncio.timeout(
                            self.build_seconds if enforce_build_timeout else None
                        ) as build_timer:
                            token = self._deadline.set(build_timer.when())
                            try:
                                yield (monotonic() - started) * 1000
                            except asyncio.CancelledError:
                                if build_timer.expired():
                                    self.build_timeouts += 1
                                raise
                            finally:
                                self._deadline.reset(token)
                finally:
                    self.active -= 1
                    self.semaphore.release()
        finally:
            if limited:
                remaining = self._scopes[group] - 1
                if remaining:
                    self._scopes[group] = remaining
                else:
                    del self._scopes[group]
            self.accepted -= 1


class LoadingCache[K: Hashable, V]:
    def __init__(
        self,
        limits: CacheLimits,
        weight: Callable[[V], int],
        *,
        clock: Callable[[], float] = monotonic,
        capacity: BuildCapacity | None = None,
        refresh_retry: float | None = None,
    ) -> None:
        if (
            min(limits.ttl, limits.entries, limits.bytes, limits.entry_bytes, limits.queue) < 0
            or min(limits.slots, limits.waiters) < 1
        ):
            raise ValueError("Invalid cache limits")
        self.limits = limits
        self.weight = weight
        self.clock = clock
        self.refresh_retry = refresh_retry
        self._entries: OrderedDict[K, Entry[V]] = OrderedDict()
        self._flights: dict[K, Flight[V]] = {}
        self._deliveries: dict[int, tuple[K, Flight[V]]] = {}
        self._tasks: set[asyncio.Task[V]] = set()
        self.capacity = capacity or BuildCapacity(limits.slots, limits.queue)
        self.stats = CacheStats()
        self.closed = False

    @property
    def entries(self) -> int:
        return len(self._entries)

    @property
    def flights(self) -> int:
        return len(self._tasks)

    def _remove(self, key: K) -> None:
        self.stats.size -= self._entries.pop(key).size

    def _fresh(self, key: K, *, touch: bool = True) -> Entry[V] | None:
        entry = self._entries.get(key)
        if entry is not None and entry.expires <= self.clock() and self.refresh_retry is None:
            self._remove(key)
            self.stats.expired += 1
            return None
        if entry is not None and touch:
            self._entries.move_to_end(key)
        return entry

    def peek(self, key: K) -> V | None:
        entry = self._fresh(key, touch=False)
        return entry.value if entry is not None else None

    def get(self, key: K) -> V | None:
        entry = self._fresh(key)
        if entry is not None:
            self.stats.hits += 1
            return entry.value
        return None

    def needs_load(self, key: K, *, revision: Hashable | None = None) -> bool:
        entry = self._fresh(key, touch=False)
        return key not in self._flights and (entry is None or entry.revision != revision)

    def needs_refresh(self, key: K) -> bool:
        entry = self._fresh(key, touch=False)
        now = self.clock()
        return entry is None or (entry.expires <= now and entry.retry_at <= now)

    def remember(self, values: Mapping[K, V], *, retain: bool = False) -> None:
        if self.closed or not self.limits.ttl or not values:
            return
        now = self.clock()
        self._expire(now)
        for key, value in values.items():
            if self.refresh_retry is None:
                self.invalidate(key)
            self._store(key, value, frozenset(), float("inf") if retain else self.limits.ttl, now=now)

    def invalidate(self, key: K) -> None:
        if key in self._entries:
            self._remove(key)
            self.stats.invalidated += 1
        for delivery_key, delivery in self._deliveries.values():
            if delivery_key == key:
                delivery.invalid = True
        if flight := self._flights.pop(key, None):
            flight.invalid = True
            self.stats.invalidated += 1

    def invalidate_group(self, group: str) -> None:
        keys = {k for k, e in self._entries.items() if group in e.groups}
        keys.update(k for k, f in self._flights.items() if group in f.groups)
        keys.update(k for k, f in self._deliveries.values() if group in f.groups)
        for key in keys:
            self.invalidate(key)

    def _expire(self, now: float) -> None:
        if self.refresh_retry is not None:
            return
        for old in tuple(k for k, e in self._entries.items() if e.expires <= now):
            self._remove(old)
            self.stats.expired += 1

    def _store(
        self,
        key: K,
        value: V,
        groups: frozenset[str],
        ttl: float,
        *,
        now: float | None = None,
        revision: Hashable | None = None,
    ) -> bool:
        limits = self.limits
        if not (limits.ttl and ttl and limits.entries and limits.bytes and limits.entry_bytes):
            return False
        size = self.weight(value)
        if size < 0:
            raise ValueError("Negative cache weight")
        if size > min(limits.entry_bytes, limits.bytes):
            self.stats.oversized += 1
            return False
        if now is None:
            now = self.clock()
            self._expire(now)
        if key in self._entries:
            self._remove(key)
        while len(self._entries) >= limits.entries or self.stats.size + size > limits.bytes:
            self._remove(next(iter(self._entries)))
            self.stats.evicted += 1
        self._entries[key] = Entry(value, size, now + ttl, groups, revision)
        self.stats.size += size
        return True

    async def get_or_load(
        self,
        key: K,
        groups: frozenset[str],
        loader: Callable[[], Awaitable[V]],
        *,
        timeout: float | None = None,
        value_ttl: Callable[[V], float] | None = None,
        capacity: BuildCapacity | None = None,
        gate: asyncio.Lock | None = None,
        scope: Hashable | None = None,
        revision: Hashable | None = None,
        wait_for_fresh: bool = False,
    ) -> Lookup[V]:
        if self.closed:
            raise CacheBusy
        expired = key in self._entries
        entry = self._fresh(key)
        if entry is not None and entry.revision == revision and entry.expires > self.clock():
            self.stats.hits += 1
            return Lookup(entry.value, CacheState.HIT, 0, 0)
        flight = self._flights.get(key)
        if flight is not None and flight.revision != revision and wait_for_fresh:
            flight.invalid = True
            del self._flights[key]
            flight = None
        stale = entry if not wait_for_fresh and self.refresh_retry is not None else None
        if stale is not None and (flight is not None or stale.retry_at > self.clock()):
            return Lookup(stale.value, CacheState.STALE, 0, 0)
        if self.stats.waiting >= self.limits.waiters or (
            flight is None and self.flights >= self.limits.slots + self.limits.queue
        ):
            self.stats.rejected += 1
            if stale is not None:
                self.retry_later(key)
                return Lookup(stale.value, CacheState.STALE, 0, 0)
            raise CacheBusy
        started = self.clock()
        if flight is None:
            state = CacheState.EXPIRED if expired else CacheState.MISS
            flight = Flight(groups, revision)
            self._flights[key] = flight
            task = asyncio.create_task(
                self._build(key, flight, loader, value_ttl, capacity or self.capacity, gate, scope),
                context=Context() if stale is not None else None,
            )
            flight.task = task
            self._tasks.add(task)
            task.add_done_callback(self._finished)
            self.stats.misses += 1
        else:
            state = CacheState.WAIT
            self.stats.waits += 1
        if stale is not None:
            return Lookup(stale.value, CacheState.STALE, 0, 0)
        assert flight.task is not None
        self._deliveries[id(flight)] = (key, flight)
        flight.clients += 1
        self.stats.waiting += 1
        try:
            with stage("cache.wait"):
                async with asyncio.timeout(timeout):
                    result = await asyncio.shield(flight.task)
            if flight.invalid or flight.revision != revision:
                raise CacheInvalidated
            return Lookup(result, state, (self.clock() - started) * 1000, flight.slot_ms)
        finally:
            self.stats.waiting -= 1
            flight.clients -= 1
            if not flight.clients:
                self._deliveries.pop(id(flight), None)

    def retry_later(self, key: K) -> None:
        if self.refresh_retry is not None and (entry := self._entries.get(key)) is not None:
            self._entries[key] = replace(entry, retry_at=self.clock() + self.refresh_retry)

    async def _build(
        self,
        key: K,
        flight: Flight[V],
        loader: Callable[[], Awaitable[V]],
        value_ttl: Callable[[V], float] | None,
        capacity: BuildCapacity,
        gate: asyncio.Lock | None,
        scope: Hashable | None,
    ) -> V:
        try:
            async with capacity.slot(gate, scope=scope) as queue_ms:
                flight.slot_ms = queue_ms
                if flight.invalid:
                    raise CacheInvalidated
                self.stats.active += 1
                self.stats.builds += 1
                try:
                    value = await loader()
                    if flight.invalid or self.closed:
                        raise CacheInvalidated
                    capacity.check_deadline()
                    ttl = self.limits.ttl if value_ttl is None else max(0, value_ttl(value))
                    if self.refresh_retry is None:
                        ttl = min(self.limits.ttl, ttl)
                    if not self._store(
                        key,
                        value,
                        flight.groups,
                        ttl,
                        revision=flight.revision,
                    ):
                        self.retry_later(key)
                    return value
                finally:
                    self.stats.active -= 1
        except CacheInvalidated:
            raise
        except Exception:
            self.stats.errors += 1
            if not flight.invalid:
                self.retry_later(key)
            raise
        finally:
            if self._flights.get(key) is flight:
                del self._flights[key]

    def _finished(self, task: asyncio.Task[V]) -> None:
        self._tasks.discard(task)
        if not task.cancelled():
            task.exception()

    async def close(self) -> None:
        self.closed = True
        tasks = tuple(self._tasks)
        for _, flight in self._deliveries.values():
            flight.invalid = True
        for flight in self._flights.values():
            flight.invalid = True
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._entries.clear()
        self._flights.clear()
        self._tasks.clear()
        self.stats.size = 0
