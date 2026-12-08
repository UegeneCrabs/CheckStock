from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from sys import getsizeof
from types import MappingProxyType

from sqlalchemy import ColumnElement, case, func, select

from app.application.loading_cache import BuildCapacity, CacheInvalidated, LoadingCache
from app.config import Settings
from app.core.constants import (
    INBOUND_SCHEDULE,
    OZON_REPORTS,
    OZON_WAREHOUSES,
    Marketplace,
    OzonHistoryPeriod,
    WarehouseGroup,
)
from app.core.request_profile import cache_state, current_profile, stage
from app.dto.inbound_supplies import InboundSupply
from app.dto.ozon_warehouses import (
    IncomingStock,
    OzonWarehouseQuery,
    StockAtWarehouse,
    WarehouseEvidence,
    WarehouseOrders,
)
from app.dto.stock_pages import StockTarget
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.inbound_read_repository import (
    InboundContentKey,
    InboundReadRepository,
    inbound_limits,
)
from app.infrastructure.orm import (
    FulfillmentRecord,
    MarketplaceStockRecord,
    MarketplaceWarehouseStockRecord,
    SalesOrderLineRecord,
    StockItemRecord,
    SyncHealthRecord,
)
from app.infrastructure.ozon_cabinet_orm import OzonEconomicsRevisionRecord
from app.infrastructure.ozon_fulfillment_stock import read_ozon_fulfillment_stock
from app.stock.fulfillment_names import fulfillment_lookup

_INDEX_GROUP = "ozon.inbound.warehouse_index.v1"


def timestamp(value: str) -> datetime:
    stamp = datetime.fromisoformat(value)
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=UTC)


def inbound_fresh(updated: str) -> bool:
    return datetime.now(UTC) - timestamp(updated) <= timedelta(seconds=INBOUND_SCHEDULE.stale_after_seconds)


@dataclass(frozen=True, slots=True)
class WarehouseCatalogVersion:
    store_version: str | None
    checked_at: str | None


@dataclass(frozen=True, slots=True)
class InboundIndexKey:
    publication: InboundContentKey
    catalog: WarehouseCatalogVersion


@dataclass(frozen=True, slots=True)
class InboundIndex:
    by_article: Mapping[str, tuple[IncomingStock, ...]]
    complete: bool
    weight: int


def index_inbound(
    supplies: tuple[InboundSupply, ...],
    articles: set[str],
    aliases: dict[str, set[str]],
) -> InboundIndex:
    quantities: dict[str, dict[tuple[str | None, bool], int]] = defaultdict(lambda: defaultdict(int))
    complete = True
    for supply in supplies:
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
    by_article = {
        article: tuple(IncomingStock(name, cluster, qty) for (name, cluster), qty in rows.items())
        for article, rows in quantities.items()
    }
    weight = getsizeof(by_article) + sum(
        getsizeof(article) + getsizeof(rows) + sum(getsizeof(row) + getsizeof(row.warehouse) for row in rows)
        for article, rows in by_article.items()
    )
    return InboundIndex(MappingProxyType(by_article), complete, weight)


@dataclass(frozen=True, slots=True)
class ArticleIncoming:
    rows: tuple[IncomingStock, ...] = ()
    complete: bool = False
    updated: str | None = None


class OzonWarehouseRepository:
    def __init__(
        self,
        database: AsyncDatabase,
        inbound: InboundReadRepository | None = None,
        config: Settings | None = None,
    ):
        self.database = database
        self.inbound_reader = inbound if inbound is not None else InboundReadRepository(database)
        self.index_cache: LoadingCache[InboundIndexKey, InboundIndex] | None = None
        self.timeout = config.ozon_inbound_cache_timeout if config is not None else None
        if config is not None and config.ozon_inbound_cache_enabled and config.ozon_inbound_cache_seconds:
            limits = replace(
                inbound_limits(config),
                bytes=config.ozon_inbound_index_bytes,
                entry_bytes=config.ozon_inbound_index_entry_bytes,
            )
            self.index_cache = LoadingCache(
                limits,
                lambda value: value.weight,
                capacity=BuildCapacity(
                    limits.slots,
                    limits.queue,
                    queue_seconds=config.ozon_inbound_cache_timeout,
                    build_seconds=config.ozon_inbound_cache_timeout,
                ),
                refresh_retry=OZON_REPORTS.report_retry_seconds,
            )

    async def _catalog_version(self, store: str) -> WarehouseCatalogVersion:
        revision = table_for(OzonEconomicsRevisionRecord).c
        health = table_for(SyncHealthRecord).c
        async with self.database.transaction() as connection:
            row = (
                await connection.execute(
                    select(
                        select(revision.version).where(revision.store_slug == store).scalar_subquery(),
                        select(health.checked_at)
                        .where(
                            health.store_slug == store,
                            health.marketplace == Marketplace.OZON,
                            health.scope == OZON_WAREHOUSES.catalog_scope,
                        )
                        .scalar_subquery(),
                    )
                )
            ).one()
        return WarehouseCatalogVersion(row[0], row[1])

    async def _build_inbound_index(self, store: str, supplies: tuple[InboundSupply, ...]) -> InboundIndex:
        product = table_for(StockItemRecord).c
        async with self.database.transaction() as conn:
            catalog = (
                await conn.execute(
                    select(product.article, product.mp_sku, product.mp_product_id, product.barcode).where(
                        product.store_slug == store, product.marketplace == Marketplace.OZON
                    )
                )
            ).all()
        with stage("inbound.catalog_index"):
            articles: set[str] = set()
            aliases: dict[str, set[str]] = defaultdict(set)
            for item in catalog:
                articles.add(item.article)
                for key in (item.article.partition(" / ")[0], item.mp_sku, item.mp_product_id, item.barcode):
                    if key:
                        aliases[key].add(item.article)
        with stage("inbound.warehouse_index"):
            return index_inbound(supplies, articles, aliases)

    async def inbound(
        self, query: OzonWarehouseQuery, catalog_version: WarehouseCatalogVersion
    ) -> ArticleIncoming:
        target = StockTarget(store_slug=query.store, marketplace=Marketplace.OZON)
        (observed,) = await self.inbound_reader.observations((target,), published_only=True)
        snapshot = observed.snapshot
        if not snapshot.last_success:
            return ArticleIncoming()

        cache = self.index_cache
        if cache is None:
            index = await self._build_inbound_index(query.store, snapshot.supplies)
        else:
            key = InboundIndexKey(observed.key, catalog_version)

            async def build() -> InboundIndex:
                index = await self._build_inbound_index(query.store, snapshot.supplies)
                if (
                    not await self.inbound_reader.is_current(observed.key)
                    or await self._catalog_version(query.store) != catalog_version
                ):
                    raise CacheInvalidated
                return index

            result = await cache.get_or_load(
                key, frozenset((_INDEX_GROUP,)), build, timeout=self.timeout, value_ttl=lambda _: float("inf")
            )
            index = result.value
            cache_state("inbound_index", result.state)
            if (profile := current_profile.get()) is not None:
                profile.cache_metrics["inbound_index_bytes"] = cache.stats.size
                profile.cache_metrics["inbound_index_wait_ms"] = round(result.wait_ms, 3)
        return ArticleIncoming(
            index.by_article.get(query.article, ()),
            index.complete
            and inbound_fresh(snapshot.last_success)
            and snapshot.status in ("ok", "running")
            and not snapshot.error,
            snapshot.last_success,
        )

    async def close(self) -> None:
        if self.index_cache is not None:
            await self.index_cache.close()

    async def load(self, query: OzonWarehouseQuery, today: date) -> WarehouseEvidence:
        catalog_table = table_for(StockItemRecord)
        catalog = catalog_table.c
        stock = table_for(MarketplaceWarehouseStockRecord).c
        order = table_for(SalesOrderLineRecord).c
        totals_table = table_for(MarketplaceStockRecord)
        totals = totals_table.c
        revision = table_for(OzonEconomicsRevisionRecord).c

        def start(days: int) -> str:
            return (today - timedelta(days=days)).isoformat()

        def window(days: int) -> ColumnElement[int]:
            return func.sum(case((order.ordered_at >= start(days), order.quantity), else_=0))

        async with self.database.transaction() as conn:
            stocks_health_table = table_for(SyncHealthRecord).alias("stocks_health")
            stocks_health = stocks_health_table.c
            catalog_health_table = table_for(SyncHealthRecord).alias("catalog_health")
            catalog_health = catalog_health_table.c
            product_rows = (
                await conn.execute(
                    select(
                        catalog.mp_updated_at,
                        stocks_health.checked_at.label("stocks_checked_at"),
                        stocks_health.ok.label("stocks_ok"),
                        catalog_health.checked_at.label("catalog_checked_at"),
                        select(revision.version)
                        .where(revision.store_slug == query.store)
                        .scalar_subquery()
                        .label("catalog_version"),
                        totals.scheme,
                        totals.quantity,
                    )
                    .select_from(catalog_table)
                    .outerjoin(
                        stocks_health_table,
                        (stocks_health.store_slug == catalog.store_slug)
                        & (stocks_health.marketplace == catalog.marketplace)
                        & (stocks_health.scope == OZON_WAREHOUSES.stocks_scope),
                    )
                    .outerjoin(
                        catalog_health_table,
                        (catalog_health.store_slug == catalog.store_slug)
                        & (catalog_health.marketplace == catalog.marketplace)
                        & (catalog_health.scope == OZON_WAREHOUSES.catalog_scope),
                    )
                    .outerjoin(
                        totals_table,
                        (totals.store_slug == catalog.store_slug)
                        & (totals.marketplace == catalog.marketplace)
                        & (totals.article == catalog.article)
                        & totals.scheme.in_((WarehouseGroup.FBO, *OZON_WAREHOUSES.seller_schemes)),
                    )
                    .where(
                        catalog.store_slug == query.store,
                        catalog.marketplace == Marketplace.OZON,
                        catalog.article == query.article,
                    )
                )
            ).all()
            if not product_rows:
                raise LookupError(query.article)
            product = product_rows[0]
            confirmed = bool(
                product.stocks_ok
                and product.stocks_checked_at
                and product.mp_updated_at
                and timestamp(product.stocks_checked_at) >= timestamp(product.mp_updated_at)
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
            for row in product_rows:
                if row.scheme is not None:
                    group = WarehouseGroup.FBO if row.scheme == WarehouseGroup.FBO else WarehouseGroup.FBS
                    aggregate[group] += row.quantity
            for group, quantity in aggregate.items():
                if quantity > known[group]:
                    stock_rows.append(StockAtWarehouse(group, "", quantity - known[group]))
            stock_rows.extend(
                StockAtWarehouse(WarehouseGroup.FULFILLMENT, row.name, row.quantity)
                for row in await read_ozon_fulfillment_stock(conn, (query.store,), query.article)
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
        incoming = await self.inbound(
            query, WarehouseCatalogVersion(product.catalog_version, product.catalog_checked_at)
        )
        return WarehouseEvidence(
            tuple(stock_rows),
            confirmed,
            product.stocks_checked_at,
            orders,
            incoming.rows,
            incoming.complete,
            incoming.updated,
            ff_names,
        )
