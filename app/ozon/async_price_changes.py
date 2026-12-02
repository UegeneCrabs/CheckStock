from app.config import settings
from app.core.constants import OZON_API, OZON_PRICE_CHANGES, HTTPMethod, OzonPriceSource
from app.dto.orders import OzonCredentials
from app.dto.ozon_orders import OzonProductInfoRequest
from app.dto.ozon_price_changes import (
    OzonPriceChangeIdentities,
    OzonPriceChangeIdentity,
    OzonPriceChangePayload,
    OzonPriceChangeReadFilter,
    OzonPriceChangeReadRequest,
    OzonPriceChangeReceipt,
)
from app.dto.ozon_prices import SellerPriceItem, SellerPricePage
from app.infrastructure.async_http import AsyncHttp
from app.ozon.api import OzonApiError
from app.ozon.async_api import AsyncSellerApi


class AsyncPriceChangeClient:
    def __init__(self, http: AsyncHttp, credentials: OzonCredentials):
        self.http = http
        self.api = AsyncSellerApi(http, credentials)

    async def identity(self, article: str) -> OzonPriceChangeIdentity:
        response = await self.api._response(
            OZON_API.product_info_path, OzonProductInfoRequest(sku=(), offer_id=(article,))
        )
        items = OzonPriceChangeIdentities.model_validate(response.json()).items
        if len(items) != 1 or items[0].offer_id != article:
            raise ValueError("Unexpected product identity")
        return items[0]

    async def price(self, article: str, product_id: int) -> SellerPriceItem:
        response = await self.api._response(
            OzonPriceSource.SELLER,
            OzonPriceChangeReadRequest(filter=OzonPriceChangeReadFilter(offer_id=(article,))),
        )
        page = SellerPricePage.model_validate(response.json())
        if (
            len(page.items) != 1
            or page.items[0].offer_id != article
            or page.items[0].product_id != product_id
        ):
            raise ValueError("Unexpected price identity")
        return page.items[0]

    async def update(self, payload: OzonPriceChangePayload) -> OzonPriceChangeReceipt:
        response = await self.http.request(
            HTTPMethod.POST,
            OZON_API.base_url + OZON_PRICE_CHANGES.update_path,
            headers=self.api.headers,
            json=payload.model_dump(mode="json"),
            attempts=OZON_PRICE_CHANGES.write_attempts,
            backoff=settings.ozon_retry_backoff_seconds,
        )
        if response.is_error:
            raise OzonApiError(response.status_code, f"Ozon price change HTTP {response.status_code}")
        receipt = OzonPriceChangeReceipt.model_validate(response.json())
        if len(receipt.result) != 1 or receipt.result[0].product_id != payload.prices[0].product_id:
            raise ValueError("Unexpected price change receipt")
        return receipt
