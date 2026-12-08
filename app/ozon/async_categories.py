import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from types import MappingProxyType
from typing import NamedTuple

from app.application.loading_cache import BuildCapacity, LoadingCache
from app.config import settings
from app.core.constants import OZON_API, OZON_REFERENCE_CACHE, OZON_TARIFFS
from app.core.request_profile import CacheState, cache_state
from app.dto.orders import OzonCredentials
from app.dto.ozon_orders import OzonProductInfoRequest
from app.dto.ozon_tariffs import (
    OzonCategorySelection,
    OzonCategoryTree,
    OzonCategoryTreeRequest,
    OzonProductCategories,
    OzonProductCategory,
    OzonProductCategorySelection,
)
from app.infrastructure.async_http import AsyncHttp
from app.ozon.api import OzonApiError
from app.ozon.async_api import AsyncSellerApi
from app.ozon.reference_cache import credential_scope, reference_limits, reference_weight
from app.ozon.tariff_normalizer import category_identities


class CategoryNames(NamedTuple):
    category: str
    type_name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class CategoryIndex:
    names: Mapping[tuple[int, int], CategoryNames]
    weight: int


class AsyncCategoryReader:
    def __init__(self, http: AsyncHttp, capacity: BuildCapacity) -> None:
        self.http = http
        limits = OZON_REFERENCE_CACHE
        ttl = settings.ozon_category_cache_seconds
        self._trees = LoadingCache[bytes, CategoryIndex](
            reference_limits(ttl, limits.tree_entries, limits.tree_bytes, limits.tree_entry_bytes),
            lambda tree: tree.weight,
        )
        self._products = LoadingCache[tuple[bytes, str], OzonProductCategorySelection](
            reference_limits(
                ttl, limits.category_entries, limits.category_bytes, limits.category_entry_bytes
            ),
            reference_weight,
        )
        self._batches = LoadingCache[
            tuple[bytes, tuple[str, ...], bool], tuple[OzonProductCategorySelection, ...]
        ](reference_limits(0, 0, 0, 0), reference_weight, capacity=capacity)
        self._locks = tuple(asyncio.Lock() for _ in range(limits.lock_stripes))

    async def close(self) -> None:
        await self._batches.close()
        await self._products.close()
        await self._trees.close()

    async def product(self, store: str, credentials: OzonCredentials, article: str) -> OzonCategorySelection:
        products = await self.products(store, credentials, (article,), refresh=True)
        if len(products) != 1:
            raise OzonApiError(None, "Product category unavailable")
        product = products[0]
        return OzonCategorySelection(
            category_id=product.category_id,
            category_name=product.category_name,
            type_id=product.type_id,
            type_name=product.type_name,
            received_at=product.received_at,
        )

    def _cached(self, scope: bytes, articles: tuple[str, ...]) -> dict[str, OzonProductCategorySelection]:
        return {
            article: item
            for article in articles
            if (item := self._products.get((scope, article))) is not None
        }

    async def products(
        self, store: str, credentials: OzonCredentials, articles: tuple[str, ...], *, refresh: bool = False
    ) -> tuple[OzonProductCategorySelection, ...]:
        articles = tuple(sorted({article for article in articles if article}))
        if not articles:
            return ()
        scope = credential_scope(store, credentials)
        lock = self._locks[scope[0] % len(self._locks)]
        if (
            not refresh
            and not lock.locked()
            and len(cached := self._cached(scope, articles)) == len(articles)
        ):
            cache_state("category_products", CacheState.HIT)
            return tuple(cached.values())

        async def load() -> tuple[OzonProductCategorySelection, ...]:
            cached = {} if refresh else self._cached(scope, articles)
            pending = tuple(article for article in articles if article not in cached)
            if pending:
                loaded = await self._load(scope, credentials, pending)
                self._batches.capacity.check_deadline()
                fresh = {(scope, item.article): item for item in loaded if item.type_name}
                for article in pending:
                    if (scope, article) not in fresh:
                        self._products.invalidate((scope, article))
                self._products.remember(fresh)
                cached.update({item.article: item for item in loaded})
            return tuple(cached[article] for article in articles if article in cached)

        result = await self._batches.get_or_load(
            (scope, articles, refresh),
            frozenset(),
            load,
            timeout=settings.ozon_request_timeout_seconds,
            gate=lock,
        )
        cache_state("category_products", result.state)
        return result.value

    async def _tree(self, api: AsyncSellerApi, scope: bytes) -> CategoryIndex:
        if (cached := self._trees.get(scope)) is not None:
            cache_state("category_tree", CacheState.HIT)
            return cached
        cache_state("category_tree", CacheState.MISS)
        response = await api._response(
            OZON_TARIFFS.category_tree_path, OzonCategoryTreeRequest(language=OZON_TARIFFS.language)
        )
        tree = OzonCategoryTree.model_validate(response.json())
        text: dict[str, str] = {}
        names = {
            (item.category_id, item.type_id): CategoryNames(
                text.setdefault(item.category_name, item.category_name),
                text.setdefault(item.type_name, item.type_name),
            )
            for item in category_identities(tree.result)
        }
        index = CategoryIndex(names=MappingProxyType(names), weight=reference_weight(names))
        self._batches.capacity.check_deadline()
        if names:
            self._trees.remember({scope: index})
        return index

    async def _load(
        self, scope: bytes, credentials: OzonCredentials, articles: tuple[str, ...]
    ) -> tuple[OzonProductCategorySelection, ...]:
        api = AsyncSellerApi(self.http, credentials)
        products: list[OzonProductCategory] = []
        for offset in range(0, len(articles), OZON_API.product_info_batch_size):
            batch = articles[offset : offset + OZON_API.product_info_batch_size]
            response = await api._response(
                OZON_API.product_info_path, OzonProductInfoRequest(sku=(), offer_id=batch)
            )
            page = OzonProductCategories.model_validate(response.json())
            if any(item.offer_id not in batch for item in page.items) or len(
                {item.offer_id for item in page.items}
            ) != len(page.items):
                raise OzonApiError(None, "Unexpected Ozon category product")
            products.extend(page.items)
        if not products:
            return ()
        identities = (await self._tree(api, scope)).names
        received_at = datetime.now(UTC)
        return tuple(
            OzonProductCategorySelection(
                article=product.offer_id,
                category_id=product.description_category_id,
                type_id=product.type_id,
                category_name=identity.category if identity else "",
                type_name=identity.type_name if identity else "",
                received_at=received_at,
            )
            for product in products
            for identity in (identities.get((product.description_category_id, product.type_id)),)
        )
