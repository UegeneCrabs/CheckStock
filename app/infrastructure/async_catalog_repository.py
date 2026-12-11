import json
from collections import defaultdict

from sqlalchemy import select

from app.core.constants import Marketplace
from app.dto.orders import OzonArticleIndex, OzonCatalogArticle
from app.dto.ozon_related import OzonRelatedItem, OzonRelatedProducts
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.orm import SalesOrderLineRecord, StockItemRecord
from app.infrastructure.ozon_stock_repository import OzonStockRepository


class AsyncCatalogRepository:
    def __init__(self, database: AsyncDatabase):
        self.database = database

    async def ozon_products(self, store_slug: str, *, working_only: bool = False) -> OzonRelatedProducts:
        table = table_for(StockItemRecord)
        paused = (
            {item.article for item in await OzonStockRepository(self.database).paused_products((store_slug,))}
            if working_only
            else set()
        )
        async with self.database.transaction() as connection:
            rows = await connection.execute(
                select(table.c.article, table.c.name, table.c.image_url)
                .where(
                    table.c.store_slug == store_slug,
                    table.c.marketplace == Marketplace.OZON,
                    table.c.is_service == 0,
                    table.c.article != "",
                )
                .order_by(table.c.name, table.c.article)
            )
            return OzonRelatedProducts(
                items=tuple(
                    OzonRelatedItem.model_validate(row)
                    for row in rows.mappings()
                    if row.article not in paused
                )
            )

    async def get_ozon_articles(self, store_slug: str) -> OzonArticleIndex:
        table = table_for(StockItemRecord)
        async with self.database.transaction() as connection:
            rows = await connection.execute(
                select(table.c.mp_sku, table.c.article).where(
                    table.c.store_slug == store_slug,
                    table.c.marketplace == Marketplace.OZON.value,
                    table.c.mp_sku.is_not(None),
                )
            )
            return OzonArticleIndex(
                items=tuple(OzonCatalogArticle(sku=row.mp_sku, article=row.article) for row in rows)
            )

    async def ozon_posting_articles(self, store: str, skus: tuple[str, ...]) -> dict[str, str]:
        if not skus:
            return {}
        lines = table_for(SalesOrderLineRecord)
        offers: dict[str, set[str]] = defaultdict(set)
        async with self.database.transaction() as connection:
            rows = await connection.stream(
                select(lines.c.line_key, lines.c.raw_json).where(
                    lines.c.marketplace == Marketplace.OZON,
                    lines.c.store_slug == store,
                    lines.c.line_key.in_(skus),
                    lines.c.raw_json.is_not(None),
                )
            )
            async for sku, raw in rows:
                try:
                    posting = json.loads(raw)
                except (TypeError, ValueError):
                    continue
                products = posting.get("products") if isinstance(posting, dict) else None
                if not isinstance(products, list):
                    continue
                for product in products:
                    if not isinstance(product, dict) or str(product.get("sku")) != sku:
                        continue
                    article = product.get("offer_id")
                    if isinstance(article, str) and article.strip():
                        offers[sku].add(article.strip())
        return {sku: next(iter(articles)) for sku, articles in offers.items() if len(articles) == 1}
