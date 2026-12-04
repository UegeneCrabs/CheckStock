from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.constants import Marketplace
from app.core.request_profile import stage
from app.infrastructure.async_database import table_for
from app.infrastructure.orm import FulfillmentStockRecord


@dataclass(frozen=True, slots=True)
class OzonFulfillmentStock:
    store: str
    article: str
    name: str
    quantity: int


async def read_ozon_fulfillment_stock(
    connection: AsyncConnection, stores: tuple[str, ...], article: str, *, ordered: bool = False
) -> tuple[OzonFulfillmentStock, ...]:
    stock = table_for(FulfillmentStockRecord).c
    statement = select(stock.store_slug, stock.article, stock.fulfillment, stock.quantity).where(
        stock.store_slug.in_(stores), stock.marketplace == Marketplace.OZON
    )
    if article:
        statement = statement.where(stock.article == article)
    if ordered:
        statement = statement.order_by(stock.fulfillment)
    rows = await connection.execute(statement)
    with stage("stocks.fulfillment.materialize"):
        return tuple(
            OzonFulfillmentStock(row.store_slug, row.article, row.fulfillment, row.quantity) for row in rows
        )
