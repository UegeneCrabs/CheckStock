from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

from sqlalchemy import case, func, select, text
from sqlalchemy.sql.elements import TextClause

from app.core.constants import TIME, DatabaseDialect, Marketplace, StockScheme
from app.dto.ozon_advertising import AdvertisingPeriod
from app.dto.ozon_analytics import OzonAnalyticsFunnelValue
from app.dto.ozon_cabinet import OzonBuyoutSnapshot
from app.dto.ozon_economics import OzonProductsQuery
from app.dto.ozon_history import (
    OzonChartSettings,
    OzonHistoryEvidence,
    OzonHistoryQuery,
    OzonPriceDay,
    OzonStockDay,
)
from app.dto.ozon_orders import optional_date
from app.economics.ozon_storage_costs import storage_order_start
from app.infrastructure.async_database import AsyncDatabase, table_for, upsert
from app.infrastructure.async_prices_repository import stored_price_values
from app.infrastructure.async_turnover_repository import AsyncTurnoverRepository
from app.infrastructure.orm import (
    FulfillmentStockDailyHistoryRecord,
    MarketplaceStockDailyHistoryRecord,
    SalesOrderLineRecord,
    StockItemRecord,
)
from app.infrastructure.ozon_analytics_orm import (
    OzonHistoryChartSettingsRecord,
)
from app.infrastructure.ozon_article_reports import article_advertising_history
from app.infrastructure.ozon_cabinet_orm import OzonBuyoutDailyRecord
from app.infrastructure.ozon_margin_repository import OzonMarginRepository
from app.infrastructure.ozon_prices_orm import OzonPriceDailyRecord
from app.infrastructure.ozon_storage_costs_repository import OzonStorageCostsRepository
from app.ozon.history_normalizer import article_funnel, posting_confirms_sku


def _report_boundary(day: date) -> str:
    return datetime.combine(day, time.min, UTC).astimezone(TIME.moscow_timezone).isoformat()


def _funnel_query(dialect: DatabaseDialect) -> TextClause:
    if dialect == DatabaseDialect.POSTGRESQL:
        payload = "CAST(payload AS jsonb)"
        products = "jsonb_array_elements(d.payload->'products')"
        traversal = "CAST(d.payload->>'traversal_complete' AS boolean)"
    else:
        payload = "payload"
        products = "json_each(d.payload, '$.products')"
        traversal = "json_extract(d.payload, '$.traversal_complete')"
    return text(f"""
        WITH reports AS MATERIALIZED (
            SELECT source_day, {payload} AS payload
            FROM ozon_analytics_funnel_daily
            WHERE store_slug = :store AND source_day BETWEEN :start AND :end
        )
        SELECT d.source_day, CAST(p.value AS TEXT) AS product, {traversal} AS traversal_complete,
               EXISTS (
                   SELECT 1 FROM {products} other
                   WHERE other.value->>'sku' = p.value->>'sku' AND other.value->>'article' <> :article
               ) AS conflict
        FROM reports d JOIN {products} p ON p.value->>'article' = :article
    """)


class OzonHistoryRepository:
    def __init__(self, database: AsyncDatabase, article_daily_path: Path | None = None):
        self.database = database
        self.article_daily_path = article_daily_path

    async def chart_settings(self, user_id: int) -> OzonChartSettings | None:
        table = table_for(OzonHistoryChartSettingsRecord)
        async with self.database.transaction() as connection:
            raw = await connection.scalar(select(table.c.payload).where(table.c.user_id == user_id))
        return OzonChartSettings.model_validate_json(raw) if raw else None

    async def save_chart_settings(self, user_id: int, prefs: OzonChartSettings) -> None:
        table = table_for(OzonHistoryChartSettingsRecord)
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                upsert(
                    connection, table, {"user_id": user_id, "payload": prefs.model_dump_json()}, ("user_id",)
                )
            )

    async def load(self, query: OzonHistoryQuery, start: date, end: date) -> OzonHistoryEvidence:
        catalog = table_for(StockItemRecord)
        stocks = table_for(MarketplaceStockDailyHistoryRecord)
        fulfillment = table_for(FulfillmentStockDailyHistoryRecord)
        prices = table_for(OzonPriceDailyRecord)
        buyouts = table_for(OzonBuyoutDailyRecord)
        async with self.database.transaction() as connection:
            product = (
                await connection.execute(
                    select(catalog.c.mp_product_id, catalog.c.mp_sku).where(
                        catalog.c.store_slug == query.store,
                        catalog.c.marketplace == Marketplace.OZON,
                        catalog.c.article == query.article,
                        catalog.c.is_service == 0,
                    )
                )
            ).first()
            if product is None:
                raise LookupError("Product not found")
            stock_days = {
                value.day: value
                for row in (
                    await connection.execute(
                        select(
                            stocks.c.day,
                            func.sum(case((stocks.c.scheme == StockScheme.FBO, stocks.c.quantity))).label(
                                "fbo"
                            ),
                            func.sum(case((stocks.c.scheme == StockScheme.FBS, stocks.c.quantity))).label(
                                "fbs"
                            ),
                        )
                        .where(
                            stocks.c.store_slug == query.store,
                            stocks.c.marketplace == Marketplace.OZON,
                            stocks.c.article == query.article,
                            stocks.c.day.between(start.isoformat(), end.isoformat()),
                            stocks.c.scheme.in_((StockScheme.FBO, StockScheme.FBS)),
                        )
                        .group_by(stocks.c.day)
                    )
                ).mappings()
                for value in (OzonStockDay.model_validate(row),)
            }
            ff_rows = (
                await connection.execute(
                    select(fulfillment.c.day, func.sum(fulfillment.c.quantity).label("fulfillment"))
                    .where(
                        fulfillment.c.store_slug == query.store,
                        fulfillment.c.marketplace == Marketplace.OZON,
                        fulfillment.c.article == query.article,
                        fulfillment.c.day.between(start.isoformat(), end.isoformat()),
                    )
                    .group_by(fulfillment.c.day)
                )
            ).mappings()
            for row in ff_rows:
                value = OzonStockDay.model_validate(row)
                stock_days[value.day] = stock_days.get(value.day, value).model_copy(
                    update={"fulfillment": value.fulfillment}
                )
            price_days = tuple(
                OzonPriceDay(
                    day=row.day,
                    value=values.black_price,
                    seller=values.seller_price,
                    base=values.base_price,
                    wallet=values.green_price,
                )
                for row in await connection.execute(
                    select(prices.c.day, prices.c.last_payload).where(
                        prices.c.store_slug == query.store,
                        prices.c.product_id == product.mp_product_id,
                        prices.c.offer_id == query.article,
                        prices.c.day.between(start.isoformat(), end.isoformat()),
                    )
                )
                for values in (stored_price_values(row.last_payload),)
            )
            funnel_rows = await connection.execute(
                _funnel_query(self.database.dialect),
                {
                    "store": query.store,
                    "article": query.article,
                    "start": start.isoformat(),
                    "end": end.isoformat(),
                },
            )
            funnel: dict[date, list[OzonAnalyticsFunnelValue]] = defaultdict(list)
            incomplete_days: set[date] = set()
            for funnel_row in funnel_rows:
                source_day = date.fromisoformat(funnel_row.source_day)
                if not funnel_row.traversal_complete or funnel_row.conflict:
                    incomplete_days.add(source_day)
                if not funnel_row.conflict:
                    funnel[source_day].append(
                        OzonAnalyticsFunnelValue.model_validate_json(funnel_row.product)
                    )
            lines = table_for(SalesOrderLineRecord)
            posting_skus: dict[date, set[str]] = {day: set() for day in funnel}
            if product.mp_sku and funnel:
                postings = select(lines.c.ordered_at, lines.c.line_key, lines.c.raw_json).where(
                    lines.c.marketplace == Marketplace.OZON,
                    lines.c.store_slug == query.store,
                    lines.c.article == query.article,
                    lines.c.ordered_at >= _report_boundary(start),
                    lines.c.ordered_at < _report_boundary(end + timedelta(days=1)),
                    lines.c.line_key != product.mp_sku,
                    lines.c.raw_json.is_not(None),
                )
                async with connection.stream(postings) as rows:
                    async for posting in rows:
                        ordered_at = optional_date(posting.ordered_at)
                        if ordered_at is None:
                            continue
                        expected = posting_skus.get(ordered_at.astimezone(UTC).date())
                        if expected is None or posting.line_key in expected:
                            continue
                        if posting_confirms_sku(posting.raw_json, posting.line_key, query.article):
                            expected.add(posting.line_key)
            sold_day = func.substr(lines.c.sold_at, 1, 10)
            sales = {
                date.fromisoformat(row.day): int(row.units)
                for row in await connection.execute(
                    select(sold_day.label("day"), func.sum(lines.c.sold_quantity).label("units"))
                    .where(
                        lines.c.marketplace == Marketplace.OZON,
                        lines.c.store_slug == query.store,
                        lines.c.article == query.article,
                        lines.c.sold_at >= start.isoformat(),
                        lines.c.sold_at < (end + timedelta(days=1)).isoformat(),
                    )
                    .group_by(sold_day)
                )
            }
            buyout_days = tuple(
                OzonBuyoutSnapshot.model_validate_json(payload)
                for payload in await connection.scalars(
                    select(buyouts.c.payload).where(
                        buyouts.c.store_slug == query.store,
                        buyouts.c.day.between(start.isoformat(), end.isoformat()),
                    )
                )
            )
        scope = OzonProductsQuery(
            stores=(query.store,),
            article=query.article,
            period_from=storage_order_start(start),
            period_to=end,
        )
        orders = await AsyncTurnoverRepository(self.database).read(scope, today=end)
        turnover = orders.view(scope)
        period = AdvertisingPeriod(start=start, end=end)
        advertising = await article_advertising_history(
            self.database, self.article_daily_path, (query.store,), period, query.article
        )
        margins = await OzonMarginRepository(self.database).history(
            (query.store,), start, end, article=query.article
        )
        if margins:
            storage = await OzonStorageCostsRepository(self.database).load(
                scope.stores,
                start,
                end,
                today=end,
                articles=frozenset({(query.store, query.article)}),
                turnover=turnover,
                order_states=orders.order_states,
            )
            margins = tuple(storage.apply(item) for item in margins)
        return OzonHistoryEvidence(
            turnover=turnover,
            advertising=advertising,
            stocks=tuple(stock_days.values()),
            prices=price_days,
            buyouts=buyout_days,
            margins=margins,
            sales=sales,
            funnel={
                day: article_funnel(
                    items,
                    catalog_sku=product.mp_sku,
                    posting_skus=posting_skus[day],
                    complete=day not in incomplete_days,
                )
                for day, items in funnel.items()
            },
        )
