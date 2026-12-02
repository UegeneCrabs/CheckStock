import asyncio
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from pydantic import TypeAdapter
from sqlalchemy import ColumnElement, case, func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.constants import (
    INBOUND_SCHEDULE,
    OZON_WAREHOUSES,
    Marketplace,
    OzonHistoryPeriod,
    WarehouseGroup,
)
from app.dto.inbound_supplies import InboundSupply
from app.dto.ozon_warehouses import (
    IncomingStock,
    OzonWarehouseQuery,
    StockAtWarehouse,
    WarehouseEvidence,
    WarehouseOrders,
)
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.orm import (
    FulfillmentRecord,
    FulfillmentStockRecord,
    InboundSupplySnapshotRecord,
    MarketplaceStockRecord,
    MarketplaceWarehouseStockRecord,
    SalesOrderLineRecord,
    StockItemRecord,
    SyncHealthRecord,
)
from app.stock.fulfillment_names import fulfillment_lookup

_SUPPLIES = TypeAdapter(tuple[InboundSupply, ...])


def timestamp(value: str) -> datetime:
    stamp = datetime.fromisoformat(value)
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=UTC)


@dataclass(slots=True)
class InboundIndex:
    version: str | None
    catalog_version: str | None
    by_article: dict[str, tuple[IncomingStock, ...]]
    complete: bool


def index_inbound(
    raw: str,
    version: str | None,
    catalog_version: str | None,
    articles: set[str],
    aliases: dict[str, set[str]],
) -> InboundIndex:
    quantities: dict[str, dict[tuple[str | None, bool], int]] = defaultdict(lambda: defaultdict(int))
    complete = True
    for supply in _SUPPLIES.validate_json(raw):
        if supply.stage in ("planned", "completed", "cancelled"):
            continue
        if not supply.listed_status or not supply.composition_confirmed or supply.unavailable:
            complete = False
        for item in supply.items:
            remaining = supply.remaining_for(item)
            if remaining == 0:
                continue
            if remaining is None:
                complete = False
                continue
            article = item.article
            if article not in articles:
                matches = aliases.get(item.sku) or aliases.get(item.article) or aliases.get(item.barcode)
                if not matches or len(matches) != 1:
                    complete = False
                    continue
                article = next(iter(matches))
            destination = supply.direction.strip() or None
            quantities[article][destination, bool(destination and not supply.warehouse)] += remaining
    return InboundIndex(
        version,
        catalog_version,
        {
            article: tuple(IncomingStock(name, cluster, qty) for (name, cluster), qty in rows.items())
            for article, rows in quantities.items()
        },
        complete,
    )


@dataclass(frozen=True, slots=True)
class ArticleIncoming:
    rows: tuple[IncomingStock, ...] = ()
    complete: bool = False
    updated: str | None = None


class OzonWarehouseRepository:
    def __init__(self, database: AsyncDatabase):
        self.database = database
        self.inbound_cache: dict[str, InboundIndex] = {}
        self.inbound_locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def inbound(
        self, conn: AsyncConnection, query: OzonWarehouseQuery, catalog_version: str | None
    ) -> ArticleIncoming:
        t = table_for(InboundSupplySnapshotRecord).c
        cached = self.inbound_cache.get(query.store)
        payload: ColumnElement[str | None] = t.payload_json
        if cached and cached.version is not None and cached.catalog_version == catalog_version:
            payload = case((t.last_success == cached.version, None), else_=payload)
        snap = (
            await conn.execute(
                select(t.last_success, t.status, t.error, payload.label("payload")).where(
                    t.store_slug == query.store, t.marketplace == Marketplace.OZON
                )
            )
        ).first()
        if not snap or not snap.last_success:
            return ArticleIncoming()
        if snap.payload is not None:
            product = table_for(StockItemRecord).c
            catalog = await conn.execute(
                select(product.article, product.mp_sku, product.mp_product_id, product.barcode).where(
                    product.store_slug == query.store, product.marketplace == Marketplace.OZON
                )
            )
            articles: set[str] = set()
            aliases: dict[str, set[str]] = defaultdict(set)
            for item in catalog:
                articles.add(item.article)
                for key in (item.article.partition(" / ")[0], item.mp_sku, item.mp_product_id, item.barcode):
                    if key:
                        aliases[key].add(item.article)
            cached = index_inbound(snap.payload, snap.last_success, catalog_version, articles, aliases)
            self.inbound_cache[query.store] = cached
        if cached is None:
            return ArticleIncoming()
        stamp = timestamp(snap.last_success)
        fresh = datetime.now(UTC) - stamp <= timedelta(seconds=INBOUND_SCHEDULE.stale_after_seconds)
        return ArticleIncoming(
            cached.by_article.get(query.article, ()),
            cached.complete and fresh and snap.status in ("ok", "running") and not snap.error,
            snap.last_success,
        )

    async def load(self, query: OzonWarehouseQuery, today: date) -> WarehouseEvidence:
        catalog = table_for(StockItemRecord).c
        stock = table_for(MarketplaceWarehouseStockRecord).c
        ff = table_for(FulfillmentStockRecord).c
        order = table_for(SalesOrderLineRecord).c
        health = table_for(SyncHealthRecord).c
        totals = table_for(MarketplaceStockRecord).c

        def start(days: int) -> str:
            return (today - timedelta(days=days)).isoformat()

        def window(days: int) -> ColumnElement[int]:
            return func.sum(case((order.ordered_at >= start(days), order.quantity), else_=0))

        async with self.database.transaction() as conn:
            product = (
                await conn.execute(
                    select(catalog.mp_updated_at).where(
                        catalog.store_slug == query.store,
                        catalog.marketplace == Marketplace.OZON,
                        catalog.article == query.article,
                    )
                )
            ).first()
            if product is None:
                raise LookupError(query.article)
            health_rows = {
                r.scope: r
                for r in await conn.execute(
                    select(health.scope, health.checked_at, health.ok).where(
                        health.store_slug == query.store,
                        health.marketplace == Marketplace.OZON,
                        health.scope.in_((OZON_WAREHOUSES.stocks_scope, "catalog")),
                    )
                )
            }
            last = health_rows.get(OZON_WAREHOUSES.stocks_scope)
            confirmed = bool(
                last
                and last.ok
                and product.mp_updated_at
                and timestamp(last.checked_at) >= timestamp(product.mp_updated_at)
            )
            stock_rows = [
                StockAtWarehouse(
                    WarehouseGroup.FBO if r.scheme == WarehouseGroup.FBO else WarehouseGroup.FBS,
                    r.warehouse,
                    r.quantity,
                )
                for r in await conn.execute(
                    select(stock.scheme, stock.warehouse, stock.quantity).where(
                        stock.store_slug == query.store,
                        stock.marketplace == Marketplace.OZON,
                        stock.article == query.article,
                        stock.scheme.in_(("fbo", *OZON_WAREHOUSES.seller_schemes)),
                    )
                )
            ]
            known: dict[WarehouseGroup, int] = defaultdict(int)
            for location in stock_rows:
                known[location.group] += location.quantity
            aggregate: dict[WarehouseGroup, int] = defaultdict(int)
            for r in await conn.execute(
                select(totals.scheme, totals.quantity).where(
                    totals.store_slug == query.store,
                    totals.marketplace == Marketplace.OZON,
                    totals.article == query.article,
                    totals.scheme.in_(("fbo", *OZON_WAREHOUSES.seller_schemes)),
                )
            ):
                group = WarehouseGroup.FBO if r.scheme == WarehouseGroup.FBO else WarehouseGroup.FBS
                aggregate[group] += r.quantity
            for group, quantity in aggregate.items():
                if quantity > known[group]:
                    stock_rows.append(StockAtWarehouse(group, "", quantity - known[group]))
            stock_rows.extend(
                StockAtWarehouse(WarehouseGroup.FULFILLMENT, r.fulfillment, r.quantity)
                for r in await conn.execute(
                    select(ff.fulfillment, ff.quantity).where(
                        ff.store_slug == query.store,
                        ff.marketplace == Marketplace.OZON,
                        ff.article == query.article,
                    )
                )
            )
            orders = tuple(
                WarehouseOrders(WarehouseGroup(r.scheme), r.dispatch_warehouse, r.week, r.fortnight, r.month)
                for r in await conn.execute(
                    select(
                        order.scheme,
                        order.dispatch_warehouse,
                        window(OzonHistoryPeriod.WEEK).label("week"),
                        window(OzonHistoryPeriod.FORTNIGHT).label("fortnight"),
                        func.sum(order.quantity).label("month"),
                    )
                    .where(
                        order.store_slug == query.store,
                        order.marketplace == Marketplace.OZON,
                        order.article == query.article,
                        order.scheme.in_(("fbo", "fbs")),
                        order.ordered_at >= start(OzonHistoryPeriod.MONTH),
                        order.ordered_at < today.isoformat(),
                    )
                    .group_by(order.scheme, order.dispatch_warehouse)
                )
            )
            ff_names = fulfillment_lookup(list(await conn.scalars(select(FulfillmentRecord.name))))
            catalog_health = health_rows.get("catalog")
            async with self.inbound_locks[query.store]:
                incoming = await self.inbound(
                    conn, query, catalog_health.checked_at if catalog_health else None
                )
        return WarehouseEvidence(
            tuple(stock_rows),
            confirmed,
            last.checked_at if last else None,
            orders,
            incoming.rows,
            incoming.complete,
            incoming.updated,
            ff_names,
        )
