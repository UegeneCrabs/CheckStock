import asyncio
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from contextvars import Context
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from functools import partial
from time import monotonic
from typing import Protocol

from app.application.json_representation import joined_thread
from app.application.loading_cache import BuildCapacity, CacheBusy, CacheStats
from app.config import settings
from app.core.constants import (
    OZON_PROMOTIONS,
    OZON_REFERENCE_CACHE,
    OZON_REPORTS,
    HTTPStatus,
    OzonPromotionIssue,
    OzonPromotionStatus,
)
from app.core.request_profile import CacheState, cache_state, current_profile
from app.dto.ozon_promotions import (
    OzonAction,
    OzonActionProduct,
    OzonPromotionItem,
    OzonPromotions,
    OzonPromotionsIncompleteError,
)
from app.dto.ozon_related import OzonRelatedProducts
from app.ozon.api import OzonApiError
from app.ozon.reference_cache import reference_weight


class PromotionsClient(Protocol):
    async def actions(self) -> tuple[OzonAction, ...]: ...

    async def product_id(self, article: str) -> int: ...

    async def find_product(
        self, action_id: int, product_id: int, *, participating: bool
    ) -> OzonActionProduct | None: ...


type PromotionKey = tuple[str, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class CachedPromotions:
    response: OzonPromotions
    expires: float
    size: int
    retry_at: float = 0


class OzonPromotionsCache:
    def __init__(self, capacity: BuildCapacity) -> None:
        self.capacity = capacity
        self.items: OrderedDict[PromotionKey, CachedPromotions] = OrderedDict()
        self.locks = tuple(asyncio.Lock() for _ in range(OZON_REFERENCE_CACHE.lock_stripes))
        self.loading: dict[PromotionKey, bool] = {}
        self.refreshes: dict[PromotionKey, asyncio.Task[None]] = {}
        self.stats = CacheStats()
        self.closed = False

    def _remove(self, key: PromotionKey) -> None:
        if (entry := self.items.pop(key, None)) is not None:
            self.stats.size -= entry.size

    def invalidate(self, key: PromotionKey) -> None:
        self._remove(key)
        if key in self.loading:
            self.loading[key] = False
        self.stats.invalidated += 1

    def ready(self, key: PromotionKey) -> OzonPromotions | None:
        entry = self.entry(key)
        return entry.response if entry is not None else None

    def entry(self, key: PromotionKey) -> CachedPromotions | None:
        entry = self.items.get(key)
        if entry is None:
            return None
        self.items.move_to_end(key)
        self.stats.hits += 1
        return entry

    def refresh(self, key: PromotionKey, load: Callable[[], Awaitable[OzonPromotions]]) -> None:
        if (
            self.closed
            or key in self.refreshes
            or key in self.loading
            or len(self.refreshes) >= self.capacity.limit
        ):
            return

        async def run() -> None:
            previous = self.items.get(key)
            try:
                await load()
            except Exception:
                pass
            finally:
                if previous is not None and self.items.get(key) is previous:
                    self.items[key] = replace(
                        previous, retry_at=monotonic() + OZON_REPORTS.report_retry_seconds
                    )
                del self.refreshes[key]

        self.refreshes[key] = asyncio.create_task(run(), context=Context())

    async def publish(self, key: PromotionKey, value: OzonPromotions) -> None:
        if not value.complete or not settings.ozon_promotions_cache_seconds:
            return
        size = await joined_thread(partial(reference_weight, value))
        limits = OZON_REFERENCE_CACHE
        if self.closed or not self.loading.get(key):
            return
        if size > min(limits.promotion_bytes, limits.promotion_entry_bytes):
            self.stats.oversized += 1
            return
        self._remove(key)
        while self.items and (
            len(self.items) >= OZON_PROMOTIONS.cache_size or self.stats.size + size > limits.promotion_bytes
        ):
            self._remove(next(iter(self.items)))
            self.stats.evicted += 1
        self.items[key] = CachedPromotions(
            response=value, expires=monotonic() + settings.ozon_promotions_cache_seconds, size=size
        )
        self.stats.size += size

    def close(self) -> None:
        self.closed = True
        self.items.clear()
        self.stats.size = 0
        for task in self.refreshes.values():
            task.cancel()

    async def wait_closed(self) -> None:
        if self.refreshes:
            await asyncio.gather(*self.refreshes.values(), return_exceptions=True)
            self.refreshes.clear()


class OzonPromotionsService:
    def __init__(
        self,
        client: PromotionsClient,
        catalog_reader: Callable[[], Awaitable[OzonRelatedProducts]],
        cache: OzonPromotionsCache,
        scope: str,
        clock: Callable[[], datetime],
    ):
        self.client = client
        self.catalog_reader = catalog_reader
        self.cache = cache
        self.scope = scope
        self.clock = clock

    def invalidate(self, article: str) -> None:
        self.cache.invalidate((self.scope, article))

    async def promotions(self, article: str) -> OzonPromotions:
        catalog = await self.catalog_reader()
        if article not in {item.article for item in catalog.items}:
            raise LookupError("Product not found")
        return await self._promotions(article, fresh=False)

    async def for_product(self, article: str, product_id: int) -> OzonPromotions:
        return await self._promotions(article, fresh=True, product_id=product_id)

    async def _promotions(
        self, article: str, *, fresh: bool, product_id: int | None = None
    ) -> OzonPromotions:
        key = (self.scope, article)
        cache = self.cache
        try:
            if not fresh and (cached := cache.entry(key)) is not None:
                return self._cached(key, cached, article, product_id)
            gate = cache.locks[hash(self.scope) % len(cache.locks)]
            async with cache.capacity.slot(gate, enforce_build_timeout=False):
                if not fresh and (cached := cache.entry(key)) is not None:
                    cache.stats.waits += 1
                    return self._cached(key, cached, article, product_id)
                cache_state("promotions", CacheState.BYPASS if fresh else CacheState.MISS)
                cache.stats.misses += not fresh
                cache.stats.builds += 1
                cache.loading[key] = True
                try:
                    result = await self._load(article, product_id)
                    await cache.publish(key, result)
                    return result
                except Exception:
                    cache.stats.errors += 1
                    raise
                finally:
                    del cache.loading[key]
        except CacheBusy:
            cache.stats.rejected += 1
            raise TimeoutError from None
        finally:
            if (profile := current_profile.get()) is not None:
                profile.cache_metrics.update(
                    asdict(cache.stats), entries=len(cache.items), flights=len(cache.loading)
                )

    def _cached(
        self, key: PromotionKey, cached: CachedPromotions, article: str, product_id: int | None
    ) -> OzonPromotions:
        now = monotonic()
        if cached.expires > now:
            cache_state("promotions", CacheState.HIT)
        else:
            cache_state("promotions", CacheState.STALE)
            if cached.retry_at <= now:
                self.cache.refresh(key, partial(self._promotions, article, fresh=True, product_id=product_id))
        return cached.response

    async def _load(self, article: str, product_id: int | None) -> OzonPromotions:
        deadline = asyncio.get_running_loop().time() + settings.ozon_promotions_timeout_seconds
        async with asyncio.timeout_at(deadline):
            if product_id is None:
                product_id = await self.client.product_id(article)
            actions = await self.client.actions()
        items: list[OzonPromotionItem] = []
        completed = 0
        try:
            async with asyncio.timeout_at(deadline):
                for action in actions:
                    item = await self._action(action, product_id)
                    if item is not None:
                        items.append(item)
                    completed += 1
        except TimeoutError:
            items.extend(
                OzonPromotionItem(
                    action=action, status=OzonPromotionStatus.UNKNOWN, issue=OzonPromotionIssue.TIMEOUT
                )
                for action in actions[completed:]
            )
        return OzonPromotions(
            product_id=product_id,
            items=tuple(items),
            complete=all(item.issue is None for item in items),
            checked_at=self.clock(),
        )

    async def _action(self, action: OzonAction, product_id: int) -> OzonPromotionItem | None:
        try:
            product = await self.client.find_product(action.id, product_id, participating=True)
            if product is not None:
                return OzonPromotionItem(
                    action=action, status=OzonPromotionStatus.PARTICIPATING, product=product
                )
            product = await self.client.find_product(action.id, product_id, participating=False)
            if product is not None:
                return OzonPromotionItem(action=action, status=OzonPromotionStatus.CANDIDATE, product=product)
            return None
        except OzonPromotionsIncompleteError:
            issue = OzonPromotionIssue.INCOMPLETE
        except OzonApiError as error:
            issue = (
                OzonPromotionIssue.ACCESS_DENIED
                if error.status in (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN)
                else OzonPromotionIssue.UNAVAILABLE
            )
        except ValueError:
            issue = OzonPromotionIssue.UNAVAILABLE
        return OzonPromotionItem(action=action, status=OzonPromotionStatus.UNKNOWN, issue=issue)
