from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import case, func, select, text

from app.core.constants import DatabaseDialect, Marketplace, StockScheme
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
                    select(catalog.c.mp_product_id).where(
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
            if connection.dialect.name == DatabaseDialect.POSTGRESQL:
                expansion = "LATERAL jsonb_array_elements(CAST(d.payload AS jsonb)->'products') p(value)"
                article_filter = "p.value->>'article'"
                complete = "CAST(CAST(d.payload AS jsonb)->>'mapping_complete' AS boolean)"
            else:
                expansion = "json_each(d.payload, '$.products') p"
                article_filter = "json_extract(p.value, '$.article')"
                complete = "json_extract(d.payload, '$.mapping_complete')"
            funnel_rows = await connection.execute(
                text(f"""
                SELECT d.source_day, CAST(p.value AS TEXT) AS product, {complete} AS complete
                FROM ozon_analytics_funnel_daily d JOIN {expansion} ON {article_filter} = :article
                WHERE d.store_slug = :store AND d.source_day BETWEEN :start AND :end
            """),
                {
                    "store": query.store,
                    "article": query.article,
                    "start": start.isoformat(),
                    "end": end.isoformat(),
                },
            )
            funnel: dict[date, list[OzonAnalyticsFunnelValue]] = defaultdict(list)
            complete_days: set[date] = set()
            for funnel_row in funnel_rows:
                source_day = date.fromisoformat(funnel_row.source_day)
                funnel[source_day].append(OzonAnalyticsFunnelValue.model_validate_json(funnel_row.product))
                if funnel_row.complete:
                    complete_days.add(source_day)
            lines = table_for(SalesOrderLineRecord)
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
        turnover = await AsyncTurnoverRepository(self.database).load(
            OzonProductsQuery(stores=(query.store,), article=query.article, period_from=start, period_to=end),
            today=end,
        )
        period = AdvertisingPeriod(start=start, end=end)
        advertising = await article_advertising_history(
            self.database, self.article_daily_path, (query.store,), period, query.article
        )
        margins = await OzonMarginRepository(self.database).history(
            (query.store,), start, end, article=query.article
        )
        return OzonHistoryEvidence(
            turnover=turnover,
            advertising=advertising,
            stocks=tuple(stock_days.values()),
            prices=price_days,
            buyouts=buyout_days,
            margins=margins,
            sales=sales,
            funnel={day: tuple(items) for day, items in funnel.items()},
            complete_funnel_days=frozenset(complete_days),
        )
