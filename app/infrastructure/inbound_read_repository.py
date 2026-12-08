import asyncio
import json
from dataclasses import dataclass, replace
from functools import partial
from sys import getsizeof

from pydantic import BaseModel, TypeAdapter
from sqlalchemy import ColumnElement, and_, case, or_, select, tuple_

from app.application.json_representation import joined_thread
from app.application.loading_cache import BuildCapacity, CacheInvalidated, CacheLimits
from app.application.ozon_versioned_cache import OzonVersionedCache, SourceRefresh
from app.config import Settings
from app.core.constants import OZON_INBOUND, Marketplace
from app.core.request_profile import CacheState, cache_state, current_profile, stage
from app.dto.inbound_supplies import InboundSnapshot, InboundSupply
from app.dto.stock_pages import StockTarget
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.orm import InboundSupplySnapshotRecord

_SUPPLIES = TypeAdapter(tuple[InboundSupply, ...])


@dataclass(frozen=True, slots=True)
class InboundContentKey:
    target: StockTarget
    publication: str | None
    last_success: str | None


@dataclass(frozen=True, slots=True)
class InboundObservation:
    key: InboundContentKey
    snapshot: InboundSnapshot


@dataclass(frozen=True, slots=True)
class SnapshotMetadata:
    key: InboundContentKey
    status: str
    last_attempt: str | None
    last_finished: str | None
    error: str
    payload: str | None

    def snapshot(self, supplies: tuple[InboundSupply, ...]) -> InboundSnapshot:
        target = self.key.target
        return InboundSnapshot.model_validate(
            {
                "store_slug": target.store_slug,
                "marketplace": target.marketplace,
                "status": self.status,
                "last_attempt": self.last_attempt,
                "last_success": self.key.last_success,
                "last_finished": self.last_finished,
                "error": self.error,
                "supplies": supplies,
            }
        )


@dataclass(frozen=True, slots=True)
class SnapshotContents:
    supplies: tuple[InboundSupply, ...]
    weight: int
    publication: InboundContentKey | None = None


def decode_inbound_supplies(payload: str) -> tuple[InboundSupply, ...]:
    with stage("inbound.json"):
        data = json.loads(payload)
    with stage("inbound.validate"):
        return _SUPPLIES.validate_python(data)


def snapshot_contents(payload: str) -> SnapshotContents:
    supplies = decode_inbound_supplies(payload)
    seen: set[int] = set()

    with stage("inbound.weigh"):
        pending: list[object] = [supplies]
        size = 0
        while pending:
            value = pending.pop()
            identity = id(value)
            if identity in seen:
                continue
            seen.add(identity)
            size += getsizeof(value)
            if isinstance(value, (tuple, set)):
                pending.extend(value)
            elif isinstance(value, dict):
                pending.extend(value.keys())
                pending.extend(value.values())
            elif isinstance(value, BaseModel):
                pending.append(vars(value))
                pending.append(value.model_fields_set)
    return SnapshotContents(supplies, size)


def inbound_limits(config: Settings) -> CacheLimits:
    return CacheLimits(
        ttl=config.ozon_inbound_cache_seconds,
        entries=config.ozon_inbound_cache_entries,
        bytes=config.ozon_inbound_cache_bytes,
        entry_bytes=config.ozon_inbound_cache_entry_bytes,
        slots=config.ozon_inbound_cache_slots,
        queue=config.ozon_inbound_cache_queue,
        waiters=config.ozon_inbound_cache_waiters,
    )


class InboundReadRepository:
    def __init__(self, database: AsyncDatabase, config: Settings | None = None):
        self.database = database
        self.timeout = config.ozon_inbound_cache_timeout if config is not None else None
        self._batch = asyncio.Lock()
        self.cache: OzonVersionedCache[StockTarget, SnapshotContents, InboundContentKey] | None = None
        if config is not None and config.ozon_inbound_cache_enabled and config.ozon_inbound_cache_seconds:
            limits = inbound_limits(config)
            self.cache = OzonVersionedCache(
                limits,
                lambda value: value.weight,
                capacity=BuildCapacity(
                    limits.slots,
                    limits.queue,
                    queue_seconds=config.ozon_inbound_cache_timeout,
                    build_seconds=config.ozon_inbound_cache_timeout,
                ),
            )

    async def snapshots(
        self, targets: tuple[StockTarget, ...], *, wait_for_fresh: bool = True
    ) -> tuple[InboundSnapshot, ...]:
        return tuple(
            observation.snapshot
            for observation in await self.observations(targets, wait_for_fresh=wait_for_fresh)
        )

    async def observations(
        self, targets: tuple[StockTarget, ...], *, published_only: bool = False, wait_for_fresh: bool = True
    ) -> tuple[InboundObservation, ...]:
        if not targets:
            return ()
        if self.cache is not None and len(targets) > 1:
            async with self._batch:
                return await self._observations(targets, published_only, wait_for_fresh, batch=True)
        return await self._observations(targets, published_only, wait_for_fresh, batch=False)

    async def _observations(
        self, targets: tuple[StockTarget, ...], published_only: bool, wait_for_fresh: bool, *, batch: bool
    ) -> tuple[InboundObservation, ...]:
        width = OZON_INBOUND.snapshot_read_batch if batch else 1
        cache = self.cache
        for _ in range(2):
            rows = await self._metadata(targets)
            try:
                observations = []
                for start in range(0, len(targets), width):
                    window = targets[start : start + width]
                    pending = tuple(
                        metadata.key
                        for target in window
                        if batch
                        and cache is not None
                        and target.marketplace == Marketplace.OZON
                        and (metadata := rows.get(target)) is not None
                        and (not published_only or metadata.key.last_success)
                        and (wait_for_fresh or cache.peek(target) is None)
                        and cache.needs_load(target, revision=metadata.key)
                    )
                    payloads = await self._payloads(pending) if len(pending) > 1 else {}
                    for target in window:
                        observations.append(
                            await self._observe(
                                target, rows.get(target), published_only, wait_for_fresh, payloads.get(target)
                            )
                        )
                return tuple(observations)
            except CacheInvalidated:
                continue
        raise CacheInvalidated

    async def _metadata(self, targets: tuple[StockTarget, ...]) -> dict[StockTarget, SnapshotMetadata]:
        t = table_for(InboundSupplySnapshotRecord).c
        payload = (
            t.payload_json
            if self.cache is None
            else case((t.marketplace != Marketplace.OZON, t.payload_json), else_=None)
        )
        async with self.database.transaction() as connection:
            rows = (
                await connection.execute(
                    select(
                        t.store_slug,
                        t.marketplace,
                        t.payload_version,
                        t.last_success,
                        t.last_attempt,
                        t.last_finished,
                        t.status,
                        t.error,
                        payload.label("payload"),
                    ).where(
                        tuple_(t.store_slug, t.marketplace).in_(
                            tuple((target.store_slug, target.marketplace) for target in targets)
                        )
                    )
                )
            ).all()
        result = {}
        for row in rows:
            target = StockTarget(store_slug=row.store_slug, marketplace=row.marketplace)
            key = InboundContentKey(target, row.payload_version, row.last_success)
            result[target] = SnapshotMetadata(
                key, row.status, row.last_attempt, row.last_finished, row.error, row.payload
            )
        return result

    async def _observe(
        self,
        target: StockTarget,
        metadata: SnapshotMetadata | None,
        published_only: bool,
        wait_for_fresh: bool,
        payload: str | None = None,
    ) -> InboundObservation:
        if metadata is None:
            return InboundObservation(
                InboundContentKey(target, None, None),
                InboundSnapshot.model_validate(
                    {"store_slug": target.store_slug, "marketplace": target.marketplace}
                ),
            )
        if published_only and not metadata.key.last_success:
            return InboundObservation(metadata.key, metadata.snapshot(()))
        cache = self.cache
        if cache is None or target.marketplace != Marketplace.OZON:
            supplies = decode_inbound_supplies(metadata.payload) if metadata.payload is not None else ()
            cache_state("inbound_contents", CacheState.BYPASS)
        else:
            key = metadata.key

            async def build(version: InboundContentKey) -> SnapshotContents:
                if payload is not None and version == key:
                    return await self._load(version, payload)
                return await self._load(version)

            result = await cache.lookup_observed(
                target,
                SourceRefresh(
                    scope=target,
                    read=partial(self._read_key, target),
                    build=build,
                    timeout=self.timeout,
                    validate=self.is_current,
                ),
                key,
                wait_for_fresh=wait_for_fresh,
            )
            payload = None
            supplies = result.value.supplies
            if result.value.publication is not None:
                metadata = replace(metadata, key=result.value.publication)
            cache_state("inbound_contents", result.state)
            if (profile := current_profile.get()) is not None:
                profile.cache_metrics["inbound_bytes"] = cache.stats.size
                profile.cache_metrics["inbound_wait_ms"] = round(result.wait_ms, 3)
                label = "inbound_" + result.state.value.lower()
                profile.cache_metrics[label] = profile.cache_metrics.get(label, 0) + 1
        return InboundObservation(metadata.key, metadata.snapshot(supplies))

    async def _read_key(self, target: StockTarget) -> InboundContentKey:
        metadata = (await self._metadata((target,))).get(target)
        return metadata.key if metadata is not None else InboundContentKey(target, None, None)

    @staticmethod
    def _conditions(key: InboundContentKey) -> tuple[ColumnElement[bool], ...]:
        t = table_for(InboundSupplySnapshotRecord).c
        return (
            t.store_slug == key.target.store_slug,
            t.marketplace == key.target.marketplace,
            t.payload_version.is_not_distinct_from(key.publication),
            t.last_success.is_not_distinct_from(key.last_success),
        )

    async def is_current(self, key: InboundContentKey) -> bool:
        t = table_for(InboundSupplySnapshotRecord).c
        async with self.database.transaction() as connection:
            return (await connection.scalar(select(t.store_slug).where(*self._conditions(key)))) is not None

    async def _payloads(self, keys: tuple[InboundContentKey, ...]) -> dict[StockTarget, str]:
        t = table_for(InboundSupplySnapshotRecord).c
        with stage("inbound.batch_read"):
            async with self.database.transaction() as connection:
                rows = await connection.execute(
                    select(t.store_slug, t.marketplace, t.payload_json).where(
                        or_(*(and_(*self._conditions(key)) for key in keys))
                    )
                )
        return {
            StockTarget(store_slug=row.store_slug, marketplace=row.marketplace): row.payload_json
            for row in rows
        }

    async def _load(self, key: InboundContentKey, payload: str | None = None) -> SnapshotContents:
        t = table_for(InboundSupplySnapshotRecord).c
        if payload is None:
            async with self.database.transaction() as connection:
                payload = await connection.scalar(select(t.payload_json).where(*self._conditions(key)))
        if payload is None:
            raise CacheInvalidated
        value = await joined_thread(lambda: snapshot_contents(payload))
        return replace(value, publication=key)

    async def close(self) -> None:
        if self.cache is not None:
            await self.cache.close()
