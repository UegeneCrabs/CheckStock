import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from datetime import date

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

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
from app.core.constants import JOBS, OZON_WAREHOUSES, Marketplace
from app.core.request_profile import CacheState, cache_state, current_profile
from app.dto.ozon_warehouses import OzonWarehouseQuery, OzonWarehouses
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_job_repository import STATES
from app.infrastructure.orm import InboundSupplySnapshotRecord, SyncHealthRecord
from app.infrastructure.ozon_cabinet_orm import OzonEconomicsRevisionRecord
from app.infrastructure.ozon_list_cache import calculation_day
from app.infrastructure.ozon_list_revision import RevisionUnavailable
from app.infrastructure.ozon_warehouse_repository import inbound_fresh

WAREHOUSES_NAMESPACE = "ozon.warehouses.v1"
_adapter = TypeAdapter(OzonWarehouses)


@dataclass(frozen=True, slots=True)
class WarehouseRevision:
    store_version: str | None
    catalog_checked: str | None
    stock_checked: str | None
    stock_ok: int | None
    order_job: str | None
    inbound_publication: str | None
    inbound_updated: str | None
    inbound_status: str | None
    inbound_error: bool | None
    inbound_current: bool


@dataclass(frozen=True, slots=True)
class WarehouseKey:
    access: tuple[str, ...]
    store: str
    article: str
    day: date
    revision: WarehouseRevision
    gzip_level: int | None


class OzonWarehouseCache:
    def __init__(
        self, config: Settings, database: AsyncDatabase, today: Callable[[], date] = calculation_day
    ) -> None:
        self.database = database
        self.today = today
        self.enabled = config.ozon_warehouse_cache_enabled and config.ozon_warehouse_cache_seconds > 0
        self.timeout = config.ozon_warehouse_timeout
        self.capacity = BuildCapacity(
            config.ozon_warehouse_slots,
            config.ozon_warehouse_queue,
            queue_seconds=self.timeout,
            build_seconds=self.timeout,
        )
        self.cache: LoadingCache[WarehouseKey, JsonBytes] = LoadingCache(
            CacheLimits(
                ttl=config.ozon_warehouse_cache_seconds,
                entries=config.ozon_warehouse_cache_entries,
                bytes=config.ozon_warehouse_cache_bytes,
                entry_bytes=config.ozon_warehouse_cache_entry_bytes,
                slots=config.ozon_warehouse_slots,
                queue=config.ozon_warehouse_queue,
                waiters=config.ozon_warehouse_waiters,
            ),
            lambda value: value.size,
            capacity=self.capacity,
        )
        self._probes = 0
        self._revision_slots = asyncio.Semaphore(config.ozon_warehouse_slots)

    async def revision(self, store: str, *, publishing: bool = False) -> WarehouseRevision:
        if not publishing and self._probes >= self.cache.limits.waiters:
            raise CacheBusy
        self._probes += 1
        try:
            async with asyncio.timeout(self.timeout), self._revision_slots:
                return await self._read_revision(store)
        except (SQLAlchemyError, ValueError) as error:
            raise RevisionUnavailable from error
        finally:
            self._probes -= 1

    async def _read_revision(self, store: str) -> WarehouseRevision:
        revision = table_for(OzonEconomicsRevisionRecord).c
        health = table_for(SyncHealthRecord).c
        inbound = table_for(InboundSupplySnapshotRecord).c
        scoped_health = (health.store_slug == store, health.marketplace == Marketplace.OZON)
        scoped_inbound = (inbound.store_slug == store, inbound.marketplace == Marketplace.OZON)
        stock = (*scoped_health, health.scope == OZON_WAREHOUSES.stocks_scope)
        query = select(
            select(revision.version)
            .where(revision.store_slug == store)
            .scalar_subquery()
            .label("store_version"),
            select(health.checked_at)
            .where(*scoped_health, health.scope == OZON_WAREHOUSES.catalog_scope)
            .scalar_subquery()
            .label("catalog_checked"),
            select(health.checked_at).where(*stock).scalar_subquery().label("stock_checked"),
            select(health.ok).where(*stock).scalar_subquery().label("stock_ok"),
            select(STATES.c.last_success_at)
            .where(STATES.c.name == JOBS.ozon_orders.name)
            .scalar_subquery()
            .label("order_job"),
            select(inbound.payload_version)
            .where(*scoped_inbound)
            .scalar_subquery()
            .label("inbound_publication"),
            select(inbound.last_success).where(*scoped_inbound).scalar_subquery().label("inbound_updated"),
            select(inbound.status).where(*scoped_inbound).scalar_subquery().label("inbound_status"),
            select(inbound.error != "").where(*scoped_inbound).scalar_subquery().label("inbound_error"),
        )
        async with self.database.transaction() as connection:
            row = (await connection.execute(query)).one()
        return WarehouseRevision(
            store_version=row.store_version,
            catalog_checked=row.catalog_checked,
            stock_checked=row.stock_checked,
            stock_ok=row.stock_ok,
            order_job=row.order_job,
            inbound_publication=row.inbound_publication,
            inbound_updated=row.inbound_updated,
            inbound_status=row.inbound_status,
            inbound_error=row.inbound_error,
            inbound_current=bool(row.inbound_updated and inbound_fresh(row.inbound_updated)),
        )

    async def lookup(
        self,
        access: tuple[str, ...],
        query: OzonWarehouseQuery,
        day: date,
        level: int | None,
        load: Callable[[], Awaitable[OzonWarehouses]],
    ) -> Lookup[JsonBytes]:
        version = await self.revision(query.store)
        key = WarehouseKey(tuple(sorted(set(access))), query.store, query.article, day, version, level)

        async def build() -> JsonBytes:
            with report_build(WAREHOUSES_NAMESPACE):
                encoded = await json_bytes(_adapter, await load(), level)
                if await self.revision(query.store, publishing=True) != version or self.today() != day:
                    raise CacheInvalidated
                return encoded

        if self.today() != day:
            raise CacheInvalidated
        try:
            result = await self.cache.get_or_load(
                key, frozenset((WAREHOUSES_NAMESPACE,)), build, timeout=self.timeout
            )
            if self.today() != day:
                raise CacheInvalidated
            cache_state("warehouses", result.state)
            return result
        finally:
            if (profile := current_profile.get()) is not None:
                profile.cache_metrics.update(
                    asdict(self.cache.stats),
                    entries=self.cache.entries,
                    flights=self.cache.flights,
                    warehouse_bytes=self.cache.stats.size,
                    warehouse_slots_peak=self.capacity.peak,
                )

    async def read_uncached(self, load: Callable[[], Awaitable[OzonWarehouses]]) -> OzonWarehouses:
        cache_state("warehouses", CacheState.BYPASS)
        async with self.capacity.slot():
            return await load()

    async def close(self) -> None:
        await self.cache.close()
