from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import StrEnum
from typing import NamedTuple, NewType

from pydantic import BaseModel, TypeAdapter
from sqlalchemy import JSON, and_, cast, func, null, select, type_coerce
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.sql import ColumnElement

from app.core.barcodes import preferred_barcode
from app.core.constants import DatabaseDialect, Marketplace, OrderScheme
from app.core.stores import STORES, StoreSlug
from app.dto.marketplace_read import YandexMarketplaceProduct, YandexMarketplaceTurnover
from app.dto.stock_pages import StockTarget
from app.dto.yandex_unit_economics import YandexCoverage, YandexProductTag, YandexRelatedProduct
from app.economics.period import EconomicsPeriod
from app.exports.stock_sheet_inbound import summarize
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.inbound_read_repository import InboundReadRepository
from app.infrastructure.orm import (
    CatalogBarcodeRecord,
    FulfillmentStockRecord,
    MarketplaceStockRecord,
    SalesOrderLineRecord,
    SalesSyncStateRecord,
    StockItemRecord,
    UnitEconomicsYandexDailyMetricRecord,
    UnitEconomicsYandexLoadedDayRecord,
    UnitEconomicsYandexProductStatusRecord,
    UnitEconomicsYandexSnapshotRecord,
    UnitEconomicsYandexSourceValueRecord,
)
from app.infrastructure.yandex_economics_orm import yandex_economics_sources
from app.yandex.advertising_metrics import BREAKDOWN_SOURCE

MARKETPLACE = Marketplace.YANDEX_MARKET
_DateKey = NewType("_DateKey", str)
_Barcode = NewType("_Barcode", str)


class _SnapshotSource(StrEnum):
    ARCHIVE = "archive"
    REPUTATION = "reputation"
    ORDERS = "orders"
    ADVERTISING = "advertising"


class _ProductKey(NamedTuple):
    store: str
    article: str


class _CatalogIdentity(NamedTuple):
    key: _ProductKey
    barcode: str | None
    mp_sku: str | None
    mp_product_id: str | None


class _ArchivedProduct(BaseModel):
    article: str


class _Reputation(BaseModel):
    sku: str | int
    rating: float | None = None
    reviews_count: int | None = None


class _CatalogGroup(BaseModel):
    group_id: str | int | None = None


class _OrderAmount(BaseModel):
    article: str
    day: str
    orders_amount: float | None = None
    cancel_amount: float | None = None


class _AdTotals(BaseModel):
    article: str
    day: str | None = None
    spend: float | None = None


_ARCHIVE = TypeAdapter(list[_ArchivedProduct])
_REPUTATION = TypeAdapter(list[_Reputation])
_ORDER_SNAPSHOT = TypeAdapter(list[_OrderAmount])
_AD_SNAPSHOT = TypeAdapter(list[_AdTotals])


class _Snapshot(NamedTuple):
    store: str
    source: _SnapshotSource
    start: str | None
    end: str | None
    payload: str


@dataclass(frozen=True, slots=True)
class _OrderSnapshot:
    start: str | None
    end: str | None
    rows: list[_OrderAmount]

    def covers(self, day: str) -> bool:
        return self.start is not None and self.end is not None and self.start <= day <= self.end


class _LoadedDay(NamedTuple):
    store: str
    source: str
    day: _DateKey


class _AdvertisingFact(NamedTuple):
    article: str
    day: str
    spend: float
    deliveries: int


@dataclass(slots=True)
class _DailyFacts:
    orders: list[_OrderAmount] = field(default_factory=list)
    order_days: set[_DateKey] = field(default_factory=set)
    advertising: list[_AdvertisingFact] = field(default_factory=list)
    ad_days: set[_DateKey] = field(default_factory=set)
    breakdown_days: set[_DateKey] = field(default_factory=set)


class _DailyOrderAmount(NamedTuple):
    store: str
    amount: _OrderAmount


class _DailyAdvertisingFact(NamedTuple):
    store: str
    fact: _AdvertisingFact


class _ProductAmounts(NamedTuple):
    order_amount: float
    cancellation_amount: float


class _ArticleAmounts(NamedTuple):
    article: str
    amounts: _ProductAmounts


class _StoreOrderWindow(NamedTuple):
    store: str
    start: date
    end: date


@dataclass(frozen=True, slots=True)
class _InboundScope:
    candidates: set[_ProductKey]
    active: set[_ProductKey]


def _catalog_condition(stores: tuple[StoreSlug, ...]) -> ColumnElement[bool]:
    item = table_for(StockItemRecord).c
    return and_(item.marketplace == MARKETPLACE, item.store_slug.in_(stores), item.is_service == 0)


async def _snapshots(
    connection: AsyncConnection, stores: tuple[StoreSlug, ...], sources: tuple[_SnapshotSource, ...]
) -> list[_Snapshot]:
    snapshot = table_for(UnitEconomicsYandexSnapshotRecord).c
    rows = await connection.execute(
        select(
            snapshot.store_slug, snapshot.source, snapshot.period_from, snapshot.period_to, snapshot.data_json
        ).where(
            snapshot.store_slug.in_(stores), snapshot.source.in_(sources), snapshot.data_json.is_not(None)
        )
    )
    return [
        _Snapshot(row.store_slug, _SnapshotSource(row.source), row.period_from, row.period_to, row.data_json)
        for row in rows
        if row.data_json.strip() != "null"
    ]


def _archives(snapshots: list[_Snapshot]) -> set[_ProductKey]:
    return {
        _ProductKey(row.store, entry.article)
        for row in snapshots
        if row.source == "archive"
        for entry in _ARCHIVE.validate_json(row.payload)
    }


class _ItemBarcode(NamedTuple):
    item_id: int
    barcode: _Barcode


async def _barcodes(connection: AsyncConnection, stores: tuple[StoreSlug, ...]) -> list[_ItemBarcode]:
    item = table_for(StockItemRecord)
    aliases = table_for(CatalogBarcodeRecord)
    rows = await connection.execute(
        select(aliases.c.stock_item_id, aliases.c.barcode)
        .select_from(item.join(aliases, aliases.c.stock_item_id == item.c.id))
        .where(_catalog_condition(stores))
        .order_by(aliases.c.barcode)
    )
    return [_ItemBarcode(row.stock_item_id, _Barcode(row.barcode)) for row in rows]


def _product_barcode(primary: str, aliases: list[_Barcode]) -> str | None:
    return preferred_barcode([primary, *aliases]) or None


class _CatalogProduct(NamedTuple):
    product: YandexMarketplaceProduct
    group: str


async def _catalog_products(
    connection: AsyncConnection,
    stores: tuple[StoreSlug, ...],
    snapshots: list[_Snapshot],
    barcodes: list[_ItemBarcode],
) -> list[_CatalogProduct]:
    item = table_for(StockItemRecord)
    source = table_for(UnitEconomicsYandexSourceValueRecord)
    status = table_for(UnitEconomicsYandexProductStatusRecord)
    group = yandex_economics_sources
    statement = (
        select(
            item.c.id,
            item.c.store_slug,
            item.c.article,
            item.c.name,
            item.c.barcode,
            item.c.image_url,
            item.c.mp_sku,
            item.c.mp_product_id,
            status.c.status.label("product_status"),
            source.c.goal_week,
            source.c.goal_day,
            source.c.stock_status,
            source.c.stock_end_week,
            source.c.abc_code,
            source.c.fact_sales,
            source.c.plan_sales,
            group.c.payload_json,
        )
        .select_from(item)
        .outerjoin(source, and_(source.c.store_slug == item.c.store_slug, source.c.article == item.c.article))
        .outerjoin(status, and_(status.c.store_slug == item.c.store_slug, status.c.article == item.c.article))
        .outerjoin(
            group,
            and_(
                group.c.store_slug == item.c.store_slug,
                group.c.article == item.c.article,
                group.c.source == "catalog_group",
            ),
        )
        .where(_catalog_condition(stores))
        .order_by(item.c.id)
    )
    archive = _archives(snapshots)
    reputation = {
        _ProductKey(row.store, str(entry.sku)): entry
        for row in snapshots
        if row.source == "reputation"
        for entry in _REPUTATION.validate_json(row.payload)
    }
    aliases: defaultdict[int, list[_Barcode]] = defaultdict(list)
    for entry in barcodes:
        aliases[entry.item_id].append(entry.barcode)

    result: list[_CatalogProduct] = []
    for row in await connection.execute(statement):
        key = _ProductKey(row.store_slug, row.article)
        if key in archive:
            continue
        review = reputation.get(key) or reputation.get(_ProductKey(row.store_slug, row.mp_sku or ""))
        group_id = _CatalogGroup.model_validate_json(row.payload_json).group_id if row.payload_json else None
        result.append(
            _CatalogProduct(
                YandexMarketplaceProduct(
                    store_slug=row.store_slug,
                    store_name=STORES[row.store_slug].name,
                    article=row.article,
                    product_key=row.article,
                    name=row.name or row.article,
                    barcode=_product_barcode(row.barcode, aliases[row.id]),
                    image_url=row.image_url or None,
                    mp_sku=row.mp_sku or None,
                    mp_product_id=row.mp_product_id or None,
                    rating=review.rating if review else None,
                    reviews_count=review.reviews_count if review else None,
                    is_new=(row.product_status == "new") if row.product_status is not None else None,
                    tag_data=YandexProductTag(
                        goal_week=row.goal_week,
                        goal_day=row.goal_day,
                        status=row.stock_status,
                        ends=row.stock_end_week,
                        code=row.abc_code,
                        fact=row.fact_sales,
                        plan=row.plan_sales,
                    ),
                ),
                str(group_id or "").strip(),
            )
        )
    return result


async def _read_daily_facts(
    connection: AsyncConnection,
    stores: tuple[StoreSlug, ...],
    period: EconomicsPeriod,
    *,
    unit_economics: bool,
) -> list[_LoadedDay | _DailyOrderAmount | _DailyAdvertisingFact]:
    facts = table_for(UnitEconomicsYandexDailyMetricRecord).c
    loaded = table_for(UnitEconomicsYandexLoadedDayRecord).c
    start, end = period.start.isoformat(), period.end.isoformat()
    payload = (
        cast(facts.data_json, JSON)
        if connection.dialect.name == DatabaseDialect.POSTGRESQL
        else type_coerce(facts.data_json, JSON)
    )
    sources = ("orders", "advertising") if unit_economics else ("orders",)
    records = select(
        facts.store_slug,
        facts.source,
        facts.day,
        facts.article,
        payload["orders_amount"].as_float().label("orders_amount"),
        payload["cancel_amount"].as_float().label("cancel_amount"),
        (payload["spend"].as_float() if unit_economics else null()).label("spend"),
        (payload["sales_boost"]["delivered"].as_integer() if unit_economics else null()).label("deliveries"),
    ).where(facts.store_slug.in_(stores), facts.source.in_(sources), facts.day.between(start, end))
    markers = select(
        loaded.store_slug,
        loaded.source,
        loaded.day,
        null().label("article"),
        null(),
        null(),
        null(),
        null(),
    ).where(
        loaded.store_slug.in_(stores),
        loaded.day.between(start, end),
        loaded.source.in_((*sources, BREAKDOWN_SOURCE) if unit_economics else sources),
    )
    result: list[_LoadedDay | _DailyOrderAmount | _DailyAdvertisingFact] = []
    for row in await connection.execute(records.union_all(markers).order_by("day", "article")):
        if row.article is None:
            result.append(_LoadedDay(row.store_slug, row.source, _DateKey(row.day)))
        elif row.source == "orders":
            result.append(
                _DailyOrderAmount(
                    row.store_slug,
                    _OrderAmount(
                        article=row.article,
                        day=row.day,
                        orders_amount=row.orders_amount,
                        cancel_amount=row.cancel_amount,
                    ),
                )
            )
        else:
            result.append(
                _DailyAdvertisingFact(
                    row.store_slug,
                    _AdvertisingFact(
                        row.article,
                        row.day,
                        float(row.spend or 0),
                        int(row.deliveries or 0),
                    ),
                )
            )
    return result


async def _order_windows(
    connection: AsyncConnection, stores: tuple[StoreSlug, ...]
) -> list[_StoreOrderWindow]:
    state = table_for(SalesSyncStateRecord).c
    rows = await connection.execute(
        select(state.store_slug, state.last_success_at, state.lookback_days).where(
            state.marketplace == MARKETPLACE,
            state.store_slug.in_(stores),
            state.last_success_at.is_not(None),
            state.lookback_days > 0,
        )
    )
    result = []
    for row in rows:
        last_day = date.fromisoformat(row.last_success_at[:10])
        result.append(
            _StoreOrderWindow(
                row.store_slug,
                last_day - timedelta(days=row.lookback_days - 1),
                last_day,
            )
        )
    return result


async def _reserve_orders(
    connection: AsyncConnection,
    stores: tuple[StoreSlug, ...],
    period: EconomicsPeriod,
) -> list[_DailyOrderAmount]:
    if not stores:
        return []
    orders = table_for(SalesOrderLineRecord).c
    day = func.substr(orders.ordered_at, 1, 10)
    rows = await connection.execute(
        select(
            orders.store_slug,
            orders.article,
            day.label("day"),
            func.sum(orders.order_amount).label("order_amount"),
            func.sum(orders.cancelled_amount).label("cancel_amount"),
        )
        .where(
            orders.marketplace == MARKETPLACE,
            orders.store_slug.in_(stores),
            orders.article.is_not(None),
            orders.ordered_at >= period.start.isoformat(),
            orders.ordered_at < (period.end + timedelta(days=1)).isoformat(),
        )
        .group_by(orders.store_slug, orders.article, day)
        .order_by(orders.store_slug, orders.article, day)
    )
    return [
        _DailyOrderAmount(
            row.store_slug,
            _OrderAmount(
                article=row.article,
                day=row.day,
                orders_amount=row.order_amount,
                cancel_amount=row.cancel_amount,
            ),
        )
        for row in rows
    ]


async def _stock_activity(connection: AsyncConnection, stores: tuple[StoreSlug, ...]) -> set[_ProductKey]:
    mp = table_for(MarketplaceStockRecord).c
    ff = table_for(FulfillmentStockRecord).c
    response = await connection.execute(
        select(mp.store_slug, mp.article)
        .where(
            mp.store_slug.in_(stores),
            mp.marketplace == MARKETPLACE,
            mp.quantity > 0,
            mp.scheme.in_((OrderScheme.FBO, OrderScheme.FBS)),
        )
        .union(
            select(ff.store_slug, ff.article)
            .where(ff.store_slug.in_(stores), ff.marketplace == MARKETPLACE)
            .group_by(ff.store_slug, ff.article)
            .having(func.sum(ff.quantity) > 0)
        )
    )
    return {_ProductKey(row.store_slug, row.article) for row in response}


def _covered_days(
    expected: list[_DateKey], markers: set[_DateKey], windows: list[_StoreOrderWindow]
) -> list[_DateKey]:
    ranges = [(window.start.isoformat(), window.end.isoformat()) for window in windows]
    return [day for day in expected if day in markers or any(first <= day <= last for first, last in ranges)]


def _order_totals(
    daily: _DailyFacts,
    reserve: list[_OrderAmount],
    snapshot: _OrderSnapshot | None,
    first: str,
    last: str,
) -> list[_ArticleAmounts]:
    selected = {
        (row.article, row.day): row
        for row in reserve
        if row.day not in daily.order_days and (snapshot is None or not snapshot.covers(row.day))
    }
    if snapshot is not None:
        selected.update(
            {
                (row.article, row.day): row
                for row in snapshot.rows
                if first <= row.day <= last and row.day not in daily.order_days
            }
        )
    selected.update({(row.article, row.day): row for row in daily.orders})
    grouped: defaultdict[str, list[_OrderAmount]] = defaultdict(list)
    for row in selected.values():
        grouped[row.article].append(row)
    return [
        _ArticleAmounts(
            article,
            _ProductAmounts(
                round(sum(row.orders_amount or 0.0 for row in orders), 2),
                round(sum(row.cancel_amount or 0.0 for row in orders), 2),
            ),
        )
        for article, orders in grouped.items()
    ]


def _ad_activity(
    store: StoreSlug, daily: _DailyFacts, snapshot: _Snapshot | None, period: EconomicsPeriod
) -> set[_ProductKey]:
    spend: defaultdict[str, float] = defaultdict(float)
    deliveries: defaultdict[str, int] = defaultdict(int)
    legacy = None
    if (
        len(daily.ad_days) < period.days
        and snapshot
        and snapshot.start == period.start.isoformat()
        and snapshot.end == period.end.isoformat()
    ):
        rows = _AD_SNAPSHOT.validate_json(snapshot.payload)
        if not any("day" in row.model_fields_set for row in rows):
            legacy = rows
    if legacy is not None:
        for row in legacy:
            spend[row.article] += row.spend or 0
    else:
        for fact in daily.advertising:
            spend[fact.article] += fact.spend
            if fact.day in daily.ad_days and fact.day in daily.breakdown_days:
                deliveries[fact.article] += fact.deliveries
    return {_ProductKey(store, article) for article, amount in spend.items() if amount} | {
        _ProductKey(store, article) for article, quantity in deliveries.items() if quantity
    }


class MarketplaceYandexRepository:
    def __init__(self, database: AsyncDatabase) -> None:
        self.database = database

    async def products(self, stores: tuple[StoreSlug, ...]) -> list[YandexMarketplaceProduct]:
        if not stores:
            return []
        async with self.database.transaction() as connection:
            snapshots = await _snapshots(
                connection, stores, (_SnapshotSource.ARCHIVE, _SnapshotSource.REPUTATION)
            )
            barcodes = await _barcodes(connection, stores)
            entries = await _catalog_products(connection, stores, snapshots, barcodes)
        groups: defaultdict[_ProductKey, list[YandexRelatedProduct]] = defaultdict(list)
        for entry in entries:
            if entry.group:
                product = entry.product
                groups[_ProductKey(product.store_slug, entry.group)].append(
                    YandexRelatedProduct(article=product.article, name=product.name)
                )
        return [
            entry.product.model_copy(
                update={
                    "glued_products": [
                        related
                        for related in groups[_ProductKey(entry.product.store_slug, entry.group)]
                        if related.article != entry.product.article
                    ],
                }
            )
            if entry.group
            else entry.product
            for entry in entries
        ]

    async def turnovers(
        self,
        stores: tuple[StoreSlug, ...],
        period: EconomicsPeriod,
        today: date,
        *,
        unit_economics: bool = False,
    ) -> list[YandexMarketplaceTurnover]:
        if not stores:
            return []
        if period.end >= today:
            raise ValueError("Turnover period must end before today")
        sources: tuple[_SnapshotSource, ...] = (_SnapshotSource.ARCHIVE, _SnapshotSource.ORDERS)
        if unit_economics:
            sources = (*sources, _SnapshotSource.ADVERTISING)
        expected = [
            _DateKey((period.start + timedelta(days=offset)).isoformat()) for offset in range(period.days)
        ]
        daily: defaultdict[str, _DailyFacts] = defaultdict(_DailyFacts)
        windows: defaultdict[str, list[_StoreOrderWindow]] = defaultdict(list)
        reserve: defaultdict[str, list[_OrderAmount]] = defaultdict(list)
        async with self.database.transaction() as connection:
            snapshots = await _snapshots(connection, stores, sources)
            archive = _archives(snapshots)
            order_snapshots = {
                row.store: _OrderSnapshot(row.start, row.end, _ORDER_SNAPSHOT.validate_json(row.payload))
                for row in snapshots
                if row.source == "orders"
            }
            for store, snapshot in order_snapshots.items():
                if snapshot.start and snapshot.end:
                    windows[store].append(
                        _StoreOrderWindow(
                            store,
                            date.fromisoformat(snapshot.start),
                            date.fromisoformat(snapshot.end),
                        )
                    )
            for window in await _order_windows(connection, stores):
                windows[window.store].append(window)
            for entry in await _read_daily_facts(connection, stores, period, unit_economics=unit_economics):
                fact = daily[entry.store]
                if isinstance(entry, _DailyOrderAmount):
                    fact.orders.append(entry.amount)
                elif isinstance(entry, _DailyAdvertisingFact):
                    fact.advertising.append(entry.fact)
                elif entry.source == "orders":
                    fact.order_days.add(entry.day)
                elif entry.source == "advertising":
                    fact.ad_days.add(entry.day)
                else:
                    fact.breakdown_days.add(entry.day)
            needs_reserve = tuple(
                store
                for store in stores
                if not all(
                    day in daily[store].order_days
                    or (store in order_snapshots and order_snapshots[store].covers(day))
                    for day in expected
                )
            )
            for order in await _reserve_orders(connection, needs_reserve, period):
                reserve[order.store].append(order.amount)
            item = table_for(StockItemRecord).c
            projection = select(item.store_slug, item.article)
            if unit_economics:
                projection = projection.add_columns(item.id, item.barcode, item.mp_sku, item.mp_product_id)
            catalog = await connection.execute(projection.where(_catalog_condition(stores)))
            catalog_identities: list[_CatalogIdentity] = []
            if unit_economics:
                aliases: defaultdict[int, list[_Barcode]] = defaultdict(list)
                for alias in await _barcodes(connection, stores):
                    aliases[alias.item_id].append(alias.barcode)
                catalog_identities = [
                    _CatalogIdentity(
                        _ProductKey(row.store_slug, row.article),
                        _product_barcode(row.barcode, aliases[row.id]),
                        row.mp_sku,
                        row.mp_product_id,
                    )
                    for row in catalog
                ]
                keys = {entry.key for entry in catalog_identities} - archive
                active = await _stock_activity(connection, stores) & keys
            else:
                keys = {_ProductKey(row.store_slug, row.article) for row in catalog} - archive
                active = set()

        if unit_economics:
            inbound = await self._inbound_scope(stores, catalog_identities, archive)
            active.update(inbound.active)
            keys.update(inbound.candidates)
        ad_snapshots = {row.store: row for row in snapshots if row.source == "advertising"}
        result = []
        empty_amounts = _ProductAmounts(0.0, 0.0)
        keys_by_store: defaultdict[str, list[str]] = defaultdict(list)
        for key in sorted(keys):
            keys_by_store[key.store].append(key.article)
        for store in stores:
            known = _covered_days(expected, daily[store].order_days, windows[store])
            coverage = YandexCoverage(
                days=len(known),
                expected_days=period.days,
                complete=len(known) == period.days,
                dates=[date.fromisoformat(day) for day in known],
                missing_dates=[date.fromisoformat(day) for day in sorted(set(expected) - set(known))],
                period_from=period.start,
                period_to=period.end,
            )
            amounts = dict(
                _order_totals(
                    daily[store],
                    reserve[store],
                    order_snapshots.get(store),
                    expected[0],
                    expected[-1],
                )
            )
            if unit_economics:
                active.update(_ad_activity(store, daily[store], ad_snapshots.get(store), period))
            for article in keys_by_store[store]:
                orders, cancelled = amounts.get(article, empty_amounts)
                if unit_economics and _ProductKey(store, article) not in active and orders == cancelled:
                    continue
                result.append(
                    YandexMarketplaceTurnover(
                        store_slug=store,
                        product_key=article,
                        turnover=round(orders - cancelled, 2) if known else None,
                        turnover_coverage=coverage,
                    )
                )
        return result

    async def _inbound_scope(
        self,
        stores: tuple[StoreSlug, ...],
        catalog: list[_CatalogIdentity],
        archive: set[_ProductKey],
    ) -> _InboundScope:
        targets = tuple(StockTarget(store_slug=store, marketplace=MARKETPLACE) for store in stores)
        snapshots = await InboundReadRepository(self.database).snapshots(targets)
        keys: set[_ProductKey] = set()
        active: set[_ProductKey] = set()
        for snapshot in snapshots:
            if not snapshot.supplies:
                continue
            candidates = [
                {
                    "article": entry.key.article,
                    "barcode": entry.barcode,
                    "mp_sku": entry.mp_sku,
                    "mp_product_id": entry.mp_product_id,
                }
                for entry in catalog
                if entry.key.store == snapshot.store_slug and entry.key not in archive
            ]
            inbound = summarize(snapshot, candidates)
            keys.update(_ProductKey(snapshot.store_slug, str(item["article"])) for item in inbound.catalog)
            active.update(
                _ProductKey(snapshot.store_slug, article)
                for article, quantity in inbound.quantities.items()
                if (quantity if quantity is not None else inbound.confirmed_quantities.get(article, 0)) > 0
            )
        return _InboundScope(keys - archive, active - archive)
