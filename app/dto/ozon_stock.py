from datetime import datetime
from typing import Annotated

from pydantic import BeforeValidator, Field

from app.dto.common import DtoModel


def stock_timestamp(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.strip())
    except ValueError:
        return None


StockTimestamp = Annotated[datetime | None, BeforeValidator(stock_timestamp)]


class OzonProductQuery(DtoModel):
    store: str = Field(min_length=1)
    article: str = Field(min_length=1)


class OzonStockEvidence(DtoModel):
    fbs: int | None = None
    rfbs: int | None = None
    fbo: int | None = None
    catalog_observed_at: StockTimestamp = None
    source_checked_at: StockTimestamp = None
    source_ok: bool = False


class OzonStockQuantities(DtoModel):
    fbs: int | None
    fbo: int | None
