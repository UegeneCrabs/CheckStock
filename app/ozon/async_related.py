from functools import partial
from hashlib import sha256

from app.application.loading_cache import BuildCapacity, LoadingCache
from app.config import settings
from app.core.constants import OZON_API, OZON_REFERENCE_CACHE, OZON_REPORTS
from app.core.request_profile import cache_state
from app.dto.orders import OzonCredentials
from app.dto.ozon_orders import OzonProductInfoRequest
from app.dto.ozon_related import OzonModelProduct, OzonModelProducts
from app.infrastructure.async_http import AsyncHttp
from app.ozon.api import OzonApiError
from app.ozon.async_api import AsyncSellerApi
from app.ozon.reference_cache import credential_scope, reference_limits, reference_weight


class AsyncRelatedReader:
    def __init__(self, http: AsyncHttp, capacity: BuildCapacity):
        self.http = http
        limits = OZON_REFERENCE_CACHE
        self._products = LoadingCache[tuple[bytes, bytes], OzonModelProducts](
            reference_limits(
                settings.ozon_related_cache_seconds,
                limits.related_entries,
                limits.related_bytes,
                limits.related_entry_bytes,
            ),
            reference_weight,
            capacity=capacity,
            refresh_retry=OZON_REPORTS.report_retry_seconds,
        )

    async def close(self) -> None:
        await self._products.close()

    async def load(
        self, store: str, credentials: OzonCredentials, articles: tuple[str, ...]
    ) -> OzonModelProducts:
        articles = tuple(sorted(set(articles)))
        if not articles:
            return OzonModelProducts(items=())
        key = (credential_scope(store, credentials), sha256(repr(articles).encode()).digest())

        def ttl(value: OzonModelProducts) -> float:
            return self._products.limits.ttl if len(value.items) == len(articles) else 0

        result = await self._products.get_or_load(
            key,
            frozenset(),
            partial(self._load, credentials, articles),
            timeout=settings.ozon_request_timeout_seconds,
            value_ttl=ttl,
        )
        cache_state("related", result.state)
        return result.value

    async def _load(self, credentials: OzonCredentials, articles: tuple[str, ...]) -> OzonModelProducts:
        api = AsyncSellerApi(self.http, credentials)
        products: dict[str, OzonModelProduct] = {}
        for offset in range(0, len(articles), OZON_API.product_info_batch_size):
            batch = articles[offset : offset + OZON_API.product_info_batch_size]
            response = await api._response(
                OZON_API.product_info_path, OzonProductInfoRequest(sku=(), offer_id=batch)
            )
            page = OzonModelProducts.model_validate(response.json())
            for item in page.items:
                if item.offer_id not in batch or item.offer_id in products:
                    raise OzonApiError(None, "Unexpected Ozon model product")
                products[item.offer_id] = item
        return OzonModelProducts(items=tuple(products.values()))
