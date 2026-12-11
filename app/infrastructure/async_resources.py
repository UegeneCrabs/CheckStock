import asyncio
from collections.abc import Callable, Coroutine
from dataclasses import replace
from functools import partial
from types import TracebackType
from typing import Self

import httpx

from app.application.ozon_products_cache import OzonProductsCache
from app.application.ozon_promotions import OzonPromotionsCache
from app.config import settings
from app.core.constants import (
    HTTP,
)
from app.core.logging_config import tagged_logger
from app.core.request_profile import current_profile
from app.infrastructure.async_advertising_repository import AsyncAdvertisingRepository
from app.infrastructure.async_catalog_repository import AsyncCatalogRepository
from app.infrastructure.async_commissions_repository import AsyncCommissionsRepository
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.async_http import AsyncHttp
from app.infrastructure.async_job_repository import AsyncJobRepository
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.async_prices_repository import AsyncPricesRepository
from app.infrastructure.inbound_read_repository import InboundReadRepository
from app.infrastructure.ozon_list_cache import OzonListCache
from app.infrastructure.ozon_list_revision import OzonListRevisionReader
from app.infrastructure.ozon_source_revisions import source_revisions_ready
from app.infrastructure.ozon_table_publications import OzonTablePublications
from app.infrastructure.ozon_warehouse_cache import OzonWarehouseCache
from app.infrastructure.ozon_warehouse_repository import OzonWarehouseRepository
from app.ozon.async_categories import AsyncCategoryReader
from app.ozon.async_related import AsyncRelatedReader
from app.ozon.reference_cache import reference_capacity

logger = tagged_logger(__name__, "infrastructure", "async_resources")
Finalizer = Callable[[asyncio.Task[None]], Coroutine[object, object, None]]


class AsyncResources:
    def __init__(
        self, *, database: AsyncDatabase | None = None, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self.database = database or AsyncDatabase()
        self.client = httpx.AsyncClient(
            timeout=settings.ozon_request_timeout_seconds,
            limits=httpx.Limits(
                max_connections=None, max_keepalive_connections=HTTP.max_keepalive_connections
            ),
            transport=transport,
        )
        from app.container import ozon_limits_service

        self.ozon_limits = ozon_limits_service(self.database)
        self.http = AsyncHttp(self.client, limits=self.ozon_limits)
        reference_slots = reference_capacity()
        self.ozon_categories = AsyncCategoryReader(self.http, reference_slots)
        self.ozon_related = AsyncRelatedReader(self.http, reference_slots)
        self.ozon_list_cache = OzonListCache(
            settings,
            OzonListRevisionReader(
                self.database,
                settings.ozon_products_cache_import_marker,
                advertising_daily=settings.ozon_advertising_daily_path,
                advertising_credentials=settings.ozon_tokens_path,
            ),
            publications=OzonTablePublications(self.database),
        )
        self.ozon_products_cache = OzonProductsCache(
            settings.ozon_products_cache_seconds,
            partial(self.spawn, name="ozon-products-cache-refresh"),
            timed_refresh=settings.ozon_products_cache_import_marker is None,
            revision=self.ozon_list_cache.revision,
            capacity=self.ozon_list_cache.capacity,
            limits=replace(self.ozon_list_cache.cache.limits, ttl=0),
            wait_seconds=self.ozon_list_cache.timeout,
            entry_limit=settings.ozon_full_entry_bytes,
            gzip_enabled=settings.ozon_json_gzip,
            threaded_json=settings.ozon_report_threaded_json,
            identity_limit=settings.ozon_large_identity_limit,
            max_age=settings.ozon_standard_max_age,
            retry_seconds=settings.ozon_standard_refresh_retry,
        )
        self.ozon_warehouse_cache = OzonWarehouseCache(settings, self.database)
        self.ozon_list_cache.legacy_size = lambda: (
            self.ozon_products_cache.size + self.ozon_warehouse_cache.cache.stats.size
        )
        self.ozon_promotions_cache = OzonPromotionsCache(reference_slots)
        self.jobs = AsyncJobRepository(self.database)
        self.inbound = InboundReadRepository(self.database, settings)
        self.ozon_warehouses = OzonWarehouseRepository(self.database, self.inbound, settings)
        self.catalog = AsyncCatalogRepository(self.database)
        self.advertising = AsyncAdvertisingRepository(self.database)
        self.orders = AsyncOrdersRepository(self.database)
        self.prices = AsyncPricesRepository(self.database)
        self.commissions = AsyncCommissionsRepository(self.database)
        self.tasks: set[asyncio.Task[None]] = set()
        self._finalizers: set[asyncio.Task[None]] = set()
        self.closing = False

    def spawn(
        self,
        coroutine: Coroutine[object, object, None],
        *,
        name: str,
        finalize: Finalizer | None = None,
    ) -> asyncio.Task[None]:
        if self.closing:
            coroutine.close()
            raise RuntimeError("Async job runtime is stopping")
        token = current_profile.set(None)
        try:
            task = asyncio.create_task(coroutine, name=name)
            task.add_done_callback(lambda done: self._completed(done, finalize))
        finally:
            current_profile.reset(token)
        self.tasks.add(task)
        return task

    def _completed(self, task: asyncio.Task[None], finalize: Finalizer | None = None) -> None:
        self.tasks.discard(task)
        if finalize is not None:
            cleanup = asyncio.create_task(finalize(task), name=f"finish:{task.get_name()}")
            self._finalizers.add(cleanup)
            cleanup.add_done_callback(self._finalized)
        self._log_error(task)

    def _finalized(self, task: asyncio.Task[None]) -> None:
        self._finalizers.discard(task)
        self._log_error(task)

    @staticmethod
    def _log_error(task: asyncio.Task[None]) -> None:
        if not task.cancelled() and (error := task.exception()) is not None:
            logger.error(
                "async_job_task_failed task=%s",
                task.get_name(),
                exc_info=(type(error), error, error.__traceback__),
            )

    async def __aenter__(self) -> Self:
        if await source_revisions_ready(self.database):
            self.ozon_list_cache.enable_source_revisions()
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, traceback: TracebackType | None
    ) -> None:
        self.closing = True
        self.ozon_products_cache.close()
        self.ozon_promotions_cache.close()
        shutdown = asyncio.create_task(self._shutdown(cancel=exc_type is not None))
        try:
            await asyncio.shield(shutdown)
        except asyncio.CancelledError:
            for task in tuple(self.tasks):
                task.cancel()
            await shutdown
            raise

    async def _shutdown(self, *, cancel: bool) -> None:
        if self.ozon_products_cache.pending is not None:
            await self.ozon_products_cache.pending.close()
        await asyncio.gather(
            self.ozon_list_cache.close(),
            self.ozon_warehouse_cache.close(),
            self.ozon_categories.close(),
            self.ozon_related.close(),
            self.ozon_promotions_cache.wait_closed(),
        )
        await asyncio.gather(self.ozon_warehouses.close(), self.inbound.close())
        tasks = tuple(self.tasks)
        if cancel:
            for task in tasks:
                task.cancel()
        try:
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            if self._finalizers:
                await asyncio.gather(*tuple(self._finalizers), return_exceptions=True)
        finally:
            try:
                await self.client.aclose()
            finally:
                await self.database.close()
