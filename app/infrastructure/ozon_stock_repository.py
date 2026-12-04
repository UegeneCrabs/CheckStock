from dataclasses import dataclass

from sqlalchemy import Select, select
from sqlalchemy.sql import ColumnElement

from app.core.constants import OZON_STOCK_SOURCE, Marketplace, OzonProductWorkState, OzonStockScheme
from app.dto.ozon_stock import stock_timestamp
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.database import Database
from app.infrastructure.orm import (
    FulfillmentStockRecord,
    MarketplaceStockRecord,
    StockItemRecord,
    SyncHealthRecord,
)
from app.ozon.stock_normalizer import snapshot_covers


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonStockProduct:
    store_slug: str
    article: str


def _stock_balances(*, positive: bool) -> ColumnElement[bool]:
    catalog = table_for(StockItemRecord)
    stock = table_for(MarketplaceStockRecord)
    fulfillment = table_for(FulfillmentStockRecord)
    marketplace_balance = select(stock.c.id).where(
        stock.c.store_slug == catalog.c.store_slug,
        stock.c.marketplace == catalog.c.marketplace,
        stock.c.article == catalog.c.article,
        stock.c.scheme.in_(tuple(OzonStockScheme)),
        stock.c.quantity > 0 if positive else stock.c.quantity != 0,
    )
    fulfillment_balance = select(fulfillment.c.id).where(
        fulfillment.c.store_slug == catalog.c.store_slug,
        fulfillment.c.marketplace == catalog.c.marketplace,
        fulfillment.c.article == catalog.c.article,
        fulfillment.c.quantity > 0 if positive else fulfillment.c.quantity != 0,
    )
    return marketplace_balance.exists() | fulfillment_balance.exists()


def _zero_stock_products(
    stores: tuple[str, ...], article: str
) -> Select[tuple[str, str, str | None, str | None, str]]:
    catalog = table_for(StockItemRecord)
    health = table_for(SyncHealthRecord)
    statement = (
        select(
            catalog.c.store_slug,
            catalog.c.article,
            catalog.c.mp_product_id,
            catalog.c.mp_updated_at,
            health.c.checked_at,
        )
        .join(
            health,
            (health.c.store_slug == catalog.c.store_slug) & (health.c.marketplace == catalog.c.marketplace),
        )
        .where(
            catalog.c.store_slug.in_(stores),
            catalog.c.marketplace == Marketplace.OZON,
            catalog.c.mp_updated_at.is_not(None),
            health.c.scope == OZON_STOCK_SOURCE,
            health.c.ok == 1,
            ~_stock_balances(positive=False),
        )
    )
    return statement.where(catalog.c.article == article) if article else statement


def _confirmed(catalog_time: str | None, stock_time: str) -> bool:
    return snapshot_covers(stock_timestamp(catalog_time), stock_timestamp(stock_time))


def catalog_stock_exclusions(database: Database, store: str) -> frozenset[tuple[str, str]]:
    with database.engine.connect() as connection:
        return frozenset(
            (row.article, row.mp_product_id)
            for row in connection.execute(_zero_stock_products((store,), ""))
            if row.mp_product_id and _confirmed(row.mp_updated_at, row.checked_at)
        )


class OzonStockRepository:
    def __init__(self, database: AsyncDatabase):
        self.database = database

    async def stocked_products(
        self, stores: tuple[str, ...], article: str = ""
    ) -> frozenset[OzonStockProduct]:
        catalog = table_for(StockItemRecord)
        statement = select(catalog.c.store_slug, catalog.c.article).where(
            catalog.c.store_slug.in_(stores),
            catalog.c.marketplace == Marketplace.OZON,
            _stock_balances(positive=True),
        )
        if article:
            statement = statement.where(catalog.c.article == article)
        async with self.database.transaction() as connection:
            rows = await connection.execute(statement)
            return frozenset(OzonStockProduct(store_slug=row.store_slug, article=row.article) for row in rows)

    async def paused_products(
        self, stores: tuple[str, ...], article: str = ""
    ) -> frozenset[OzonStockProduct]:
        if not stores:
            return frozenset()
        async with self.database.transaction() as connection:
            rows = await connection.execute(_zero_stock_products(stores, article))
            return frozenset(
                OzonStockProduct(store_slug=row.store_slug, article=row.article)
                for row in rows
                if _confirmed(row.mp_updated_at, row.checked_at)
            )

    async def work_state(self, store: str, article: str) -> OzonProductWorkState:
        catalog = table_for(StockItemRecord)
        candidate = _zero_stock_products((store,), article).subquery()
        statement = (
            select(candidate.c.mp_updated_at, candidate.c.checked_at)
            .select_from(
                catalog.outerjoin(
                    candidate,
                    (catalog.c.store_slug == candidate.c.store_slug)
                    & (catalog.c.article == candidate.c.article),
                )
            )
            .where(
                catalog.c.marketplace == Marketplace.OZON,
                catalog.c.store_slug == store,
                catalog.c.article == article,
                catalog.c.is_service == 0,
            )
        )
        async with self.database.transaction() as connection:
            row = (await connection.execute(statement)).one_or_none()
        if row is None:
            return OzonProductWorkState.NOT_FOUND
        if row.checked_at is not None and _confirmed(row.mp_updated_at, row.checked_at):
            return OzonProductWorkState.NO_STOCK
        return OzonProductWorkState.ACTIVE
