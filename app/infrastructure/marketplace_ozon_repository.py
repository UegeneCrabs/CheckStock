from datetime import date, timedelta

from sqlalchemy import and_, func, select

from app.core.constants import Marketplace
from app.core.stores import StoreSlug
from app.dto.marketplace_read import MarketplaceProduct, OzonMarketplaceTurnover
from app.dto.ozon_economics import OzonOrderDay, OzonProductsQuery
from app.economics.period import EconomicsPeriod
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.async_turnover_repository import OzonTurnoverSource
from app.infrastructure.orm import SalesOrderLineRecord, SalesSyncStateRecord, StockItemRecord
from app.ozon.turnover_normalizer import period_turnover


class MarketplaceOzonRepository:
    def __init__(self, database: AsyncDatabase) -> None:
        self.database = database

    async def products(self, stores: tuple[StoreSlug, ...]) -> list[MarketplaceProduct]:
        if not stores:
            return []
        stock = table_for(StockItemRecord)
        statement = (
            select(
                stock.c.store_slug,
                stock.c.article,
                stock.c.name,
                stock.c.image_url,
                stock.c.barcode,
                stock.c.mp_sku,
                stock.c.mp_product_id,
            )
            .where(
                stock.c.marketplace == Marketplace.OZON,
                stock.c.store_slug.in_(stores),
                stock.c.is_service == 0,
                stock.c.article != "",
            )
            .order_by(stock.c.store_slug, stock.c.article)
        )
        async with self.database.transaction() as connection:
            rows = await connection.execute(statement)
            return [
                MarketplaceProduct(
                    store_slug=row.store_slug,
                    article=row.article,
                    product_key=row.article,
                    name=row.name,
                    image_url=row.image_url or None,
                    barcode=row.barcode or None,
                    mp_sku=row.mp_sku or None,
                    mp_product_id=row.mp_product_id or None,
                )
                for row in rows
            ]

    async def turnovers(
        self, stores: tuple[StoreSlug, ...], period: EconomicsPeriod, today: date
    ) -> list[OzonMarketplaceTurnover]:
        if not stores:
            return []
        stock = table_for(StockItemRecord)
        orders = table_for(SalesOrderLineRecord)
        states = table_for(SalesSyncStateRecord)
        day = func.substr(orders.c.ordered_at, 1, 10)
        start = period.start.isoformat()
        end = period.end.isoformat()
        upper = (period.end + timedelta(days=1)).isoformat()
        statement = (
            select(
                stock.c.store_slug,
                stock.c.article,
                day.label("day"),
                func.sum(orders.c.order_amount - orders.c.cancelled_amount).label("amount"),
            )
            .select_from(
                stock.outerjoin(
                    orders,
                    and_(
                        orders.c.marketplace == stock.c.marketplace,
                        orders.c.store_slug == stock.c.store_slug,
                        orders.c.article == stock.c.article,
                        orders.c.ordered_at >= start,
                        orders.c.ordered_at < upper,
                        day <= end,
                    ),
                )
            )
            .where(
                stock.c.marketplace == Marketplace.OZON,
                stock.c.store_slug.in_(stores),
                stock.c.is_service == 0,
                stock.c.article != "",
            )
            .group_by(stock.c.store_slug, stock.c.article, day)
            .order_by(stock.c.store_slug, stock.c.article, day)
        )
        async with self.database.transaction() as connection:
            rows = (await connection.execute(statement)).all()
            keys: dict[tuple[str, str], None] = {}
            amounts: list[OzonOrderDay] = []
            for row in rows:
                keys[row.store_slug, row.article] = None
                if row.day is not None:
                    amounts.append(OzonOrderDay.from_row(row))
            if not keys:
                return []
            stale: frozenset[str] = frozenset(
                (
                    await connection.execute(
                        select(states.c.store_slug).where(
                            states.c.marketplace == Marketplace.OZON,
                            states.c.store_slug.in_(stores),
                            states.c.ok == 0,
                        )
                    )
                ).scalars()
            )

        order_states = await AsyncOrdersRepository(self.database).state_evidence(
            stores, period.start, period.end
        )
        query = OzonProductsQuery(stores=stores, period_from=period.start, period_to=period.end, article="")
        source = OzonTurnoverSource(
            scope=query, today=today, amounts=tuple(amounts), stale_stores=stale, order_states=order_states
        ).view(query)
        turnovers: list[OzonMarketplaceTurnover] = []
        for store, article in keys:
            value = period_turnover(source, store, article, period.start, period.end)
            turnovers.append(
                OzonMarketplaceTurnover(
                    store_slug=store,
                    product_key=article,
                    turnover=float(value.amount) if value.amount is not None else None,
                    turnover_coverage=value.coverage,
                )
            )
        return turnovers
