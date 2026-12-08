from __future__ import annotations

import hashlib
import secrets
from collections import Counter, defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from enum import StrEnum
from time import perf_counter

from app.core.constants import PROFILING


class CacheState(StrEnum):
    WAIT = "WAIT"
    EXPIRED = "EXPIRED"
    HIT = "HIT"
    MISS = "MISS"
    STALE = "STALE"
    BYPASS = "BYPASS"


@dataclass(slots=True)
class SqlGroup:
    count: int = 0
    elapsed: float = 0
    maximum: float = 0
    repeats: int = 0
    slow: int = 0
    failed: int = 0


@dataclass(slots=True)
class RequestProfile:
    started: float = field(default_factory=perf_counter)
    stages: defaultdict[str, float] = field(default_factory=lambda: defaultdict(float))
    interrupted: Counter[str] = field(default_factory=Counter)
    compression: str | None = None
    calls: Counter[str] = field(default_factory=Counter)
    completed: Counter[str] = field(default_factory=Counter)
    frames: dict[int, float] = field(default_factory=dict)
    sql: dict[str, SqlGroup] = field(default_factory=dict)
    seen: set[bytes] = field(default_factory=set)
    key: bytes = field(default_factory=lambda: secrets.token_bytes(16))
    cache: dict[str, CacheState] = field(default_factory=dict)
    cache_metrics: dict[str, int | float] = field(default_factory=dict)
    raw_bytes: int | None = None
    gzip_bytes: int | None = None
    sql_truncated: bool = False
    closed: bool = False

    def record_sql(
        self,
        statement: str,
        parameters: object,
        elapsed: float,
        *,
        failed: bool = False,
        source: str = "driver",
    ) -> None:
        if self.closed:
            return
        shape = hashlib.sha256(statement.encode()).hexdigest()[:16]
        group_id = source + "." + shape
        if group_id not in self.sql and len(self.sql) >= PROFILING.max_sql_shapes:
            self.sql_truncated = True
            group_id = source + ".overflow"
        group = self.sql.setdefault(group_id, SqlGroup())
        group.count += 1
        group.elapsed += elapsed
        group.maximum = max(group.maximum, elapsed)
        group.slow += elapsed >= PROFILING.slow_seconds
        group.failed += failed
        key = hashlib.blake2b(digest_size=16, key=self.key)
        key.update(source.encode())
        key.update(shape.encode())
        if isinstance(parameters, dict):
            parameters = tuple(sorted(parameters.items()))
        key.update(repr(parameters).encode("utf-8", "backslashreplace"))
        signature = key.digest()
        if signature in self.seen:
            group.repeats += 1
        elif len(self.seen) < PROFILING.max_sql_signatures:
            self.seen.add(signature)
        else:
            self.sql_truncated = True


current_profile: ContextVar[RequestProfile | None] = ContextVar("http_request_profile", default=None)


def cache_state(name: str, state: CacheState) -> None:
    if (profile := current_profile.get()) is not None and not profile.closed:
        profile.cache[name] = state


def response_sizes(raw: int, compressed: int | None) -> None:
    if (profile := current_profile.get()) is not None and not profile.closed:
        profile.raw_bytes, profile.gzip_bytes = raw, compressed


@contextmanager
def stage(name: str) -> Iterator[None]:
    profile = current_profile.get()
    if profile is None or profile.closed:
        yield
        return
    start = perf_counter()
    try:
        yield
    finally:
        if not profile.closed:
            profile.stages[name] += perf_counter() - start


def start_stage() -> float:
    return perf_counter() if current_profile.get() is not None else 0


def finish_stage(name: str, started: float) -> None:
    if started and (profile := current_profile.get()) is not None and not profile.closed:
        profile.stages[name] += perf_counter() - started
