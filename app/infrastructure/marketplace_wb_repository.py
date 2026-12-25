from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Final

from sqlalchemy import CompoundSelect, func, select

from app.core.constants import Marketplace
from app.core.stores import StoreSlug
from app.dto.marketplace_read import MarketplaceProduct, WbMarketplaceTurnover, WbTurnoverCoverage
from app.economics.period import EconomicsPeriod
from app.economics.wb.calculations import money
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.economics_coverage_orm import economics_source_days
from app.infrastructure.orm import StockItemRecord, WbFunnelDailyOrderRecord, WbFunnelProductMetricRecord

_ORDERS_SOURCE: Final = "orders"
_DAILY_AMOUNT_VERSION: Final = 3
_DAILY_COVERAGE_VERSION: Final = 4
_PERIOD_AMOUNT_VERSION: Final = 2


def _nm_id(article: str) -> str:
    return article.partition(" / ")[0].strip()


def _confirmed_days(stores: tuple[StoreSlug, ...], start: str, end: str) -> CompoundSelect[str, str]:
    sources = economics_source_days.c
    daily = WbFunnelDailyOrderRecord
    return (
        select(sources.store_slug, sources.day)
        .where(
            sources.marketplace == Marketplace.WB,
            sources.store_slug.in_(stores),
            sources.source == _ORDERS_SOURCE,
            sources.day.between(start, end),
        )
        .union(
            select(daily.store_slug, daily.day).where(
                daily.store_slug.in_(stores),
                daily.day.between(start, end),
                daily.source_version >= _DAILY_COVERAGE_VERSION,
            )
        )
    )


class MarketplaceWbRepository:
    def __init__(self, database: AsyncDatabase) -> None:
        self.database = database

    async def products(self, stores: tuple[StoreSlug, ...]) -> list[MarketplaceProduct]:
        if not stores:
            return []
        stock = StockItemRecord
        async with self.database.transaction() as connection:
            rows = await connection.execute(
                select(
                    stock.store_slug,
                    stock.article,
                    stock.name,
                    stock.barcode,
                    stock.image_url,
                    stock.mp_sku,
                    stock.mp_product_id,
                )
                .where(
                    stock.store_slug.in_(stores), stock.marketplace == Marketplace.WB, stock.is_service == 0
                )
                .order_by(stock.store_slug, stock.article)
            )
            return [
                MarketplaceProduct(
                    store_slug=store,
                    article=article,
                    product_key=_nm_id(article),
                    name=name,
                    barcode=barcode or None,
                    image_url=image_url or None,
                    mp_sku=mp_sku or None,
                    mp_product_id=mp_product_id or None,
                )
                for store, article, name, barcode, image_url, mp_sku, mp_product_id in rows
            ]

    async def turnovers(
        self, stores: tuple[StoreSlug, ...], period: EconomicsPeriod, today: date
    ) -> list[WbMarketplaceTurnover]:
        if not stores:
            return []
        stock = StockItemRecord
        daily = WbFunnelDailyOrderRecord
        aggregate = WbFunnelProductMetricRecord
        start, end = period.start.isoformat(), period.end.isoformat()
        expected = [period.start + timedelta(days=index) for index in range(period.days)]
        async with self.database.transaction() as connection:
            keys = {
                (store, _nm_id(article))
                for store, article in await connection.execute(
                    select(stock.store_slug, stock.article).where(
                        stock.store_slug.in_(stores),
                        stock.marketplace == Marketplace.WB,
                        stock.is_service == 0,
                    )
                )
            }
            if not keys:
                return []
            confirmed: dict[str, set[date]] = defaultdict(set)
            for store, day_text in await connection.execute(_confirmed_days(stores, start, end)):
                confirmed[store].add(date.fromisoformat(day_text))

            first_sales = {
                (store, article): date.fromisoformat(first_sale_text)
                for store, article, first_sale_text in await connection.execute(
                    select(daily.store_slug, daily.article, func.min(daily.day))
                    .where(daily.store_slug.in_(stores), daily.orders_count > 0)
                    .group_by(daily.store_slug, daily.article)
                )
            }
            full_stores = tuple(store for store in stores if len(confirmed[store]) == period.days)
            amounts: dict[tuple[str, str], float] = {}
            if full_stores:
                exact = await connection.execute(
                    select(
                        aggregate.store_slug,
                        aggregate.article,
                        aggregate.orders_amount,
                        aggregate.cancel_amount,
                    ).where(
                        aggregate.store_slug.in_(full_stores),
                        aggregate.period_from == start,
                        aggregate.period_to == end,
                        aggregate.source_version >= _PERIOD_AMOUNT_VERSION,
                    )
                )
                amounts = {
                    (store, article): money(money(orders) - money(cancelled))
                    for store, article, orders, cancelled in exact
                    if (store, article) in keys
                    and first_sales.get((store, article), period.start) <= period.start
                }
            fallback: dict[tuple[str, str], float] = defaultdict(float)
            active_stores = tuple(store for store in stores if confirmed[store])
            if active_stores and len(amounts) < len(keys):
                days = await connection.stream(
                    select(
                        daily.store_slug, daily.article, daily.day, daily.orders_amount, daily.cancel_amount
                    ).where(
                        daily.store_slug.in_(active_stores),
                        daily.day.between(start, end),
                        daily.source_version >= _DAILY_AMOUNT_VERSION,
                    )
                )
                # The calculator rounds each day's orders and cancellations before summing the period.
                async for store, article, raw_day, orders, cancelled in days:
                    key = (store, article)
                    if key in keys and key not in amounts:
                        day = date.fromisoformat(raw_day)
                        if day in confirmed[store] and day >= first_sales.get(key, period.start):
                            fallback[key] += money(orders) - money(cancelled)

        rows: list[WbMarketplaceTurnover] = []
        coverages: dict[tuple[str, date], WbTurnoverCoverage] = {}
        for store, article in sorted(keys):
            key = (store, article)
            first = max(period.start, first_sales.get(key, period.start))
            if (store, first) not in coverages:
                known = [day for day in expected if day >= first and day in confirmed[store]]
                known_days = set(known)
                coverages[store, first] = WbTurnoverCoverage(
                    days=len(known),
                    expected_days=period.days,
                    complete=len(known) == period.days,
                    dates=known,
                    missing_dates=[day for day in expected if day not in known_days],
                    period_from=known[0] if known else None,
                    period_to=known[-1] if known else None,
                )
            coverage = coverages[store, first]
            amount = amounts.get(key)
            if amount is None and coverage.days:
                amount = money(fallback[key])
            rows.append(
                WbMarketplaceTurnover(
                    store_slug=store,
                    product_key=article,
                    turnover=amount,
                    turnover_coverage=coverage,
                )
            )
        return rows
