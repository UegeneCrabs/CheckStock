from datetime import date
from typing import Literal

from pydantic import ConfigDict

from app.dto.common import DtoModel
from app.dto.ozon_economics import OzonCoverage
from app.dto.yandex_unit_economics import YandexCoverage, YandexProductTag, YandexRelatedProduct


class MarketplaceProduct(DtoModel):
    model_config = ConfigDict(str_strip_whitespace=False)

    store_slug: str
    article: str
    product_key: str
    name: str
    image_url: str | None = None
    barcode: str | None = None
    mp_sku: str | None = None
    mp_product_id: str | None = None


class YandexMarketplaceProduct(MarketplaceProduct):
    store_name: str
    glued_products: list[YandexRelatedProduct] = []
    rating: float | None = None
    reviews_count: int | None = None
    is_new: bool | None = None
    tag_data: YandexProductTag


class WbTurnoverCoverage(DtoModel):
    days: int
    expected_days: int
    complete: bool
    dates: list[date]
    missing_dates: list[date]
    period_from: date | None = None
    period_to: date | None = None


class MarketplaceTurnover[Coverage: DtoModel](DtoModel):
    model_config = ConfigDict(str_strip_whitespace=False)

    store_slug: str
    product_key: str
    turnover: float | None
    turnover_coverage: Coverage


class YandexMarketplaceTurnover(MarketplaceTurnover[YandexCoverage]):
    pass


class OzonMarketplaceTurnover(MarketplaceTurnover[OzonCoverage]):
    pass


class WbMarketplaceTurnover(MarketplaceTurnover[WbTurnoverCoverage]):
    pass


class YandexMarketplaceProductsResponse(DtoModel):
    ok: Literal[True] = True
    marketplace: Literal["yandex-market"] = "yandex-market"
    products: list[YandexMarketplaceProduct]


class OzonMarketplaceProductsResponse(DtoModel):
    ok: Literal[True] = True
    marketplace: Literal["ozon"] = "ozon"
    products: list[MarketplaceProduct]


class WbMarketplaceProductsResponse(DtoModel):
    ok: Literal[True] = True
    marketplace: Literal["wb"] = "wb"
    products: list[MarketplaceProduct]


class MarketplaceTurnoverResponse[Turnover: DtoModel](DtoModel):
    ok: Literal[True] = True
    period_days: int
    period_from: date
    period_to: date
    period_mode: Literal["preset", "custom"]
    last_complete_day: date
    turnovers: list[Turnover]


class YandexMarketplaceTurnoverResponse(MarketplaceTurnoverResponse[YandexMarketplaceTurnover]):
    marketplace: Literal["yandex-market"] = "yandex-market"


class OzonMarketplaceTurnoverResponse(MarketplaceTurnoverResponse[OzonMarketplaceTurnover]):
    marketplace: Literal["ozon"] = "ozon"


class WbMarketplaceTurnoverResponse(MarketplaceTurnoverResponse[WbMarketplaceTurnover]):
    marketplace: Literal["wb"] = "wb"


class MarketplaceReadError(DtoModel):
    ok: Literal[False] = False
    error: str
