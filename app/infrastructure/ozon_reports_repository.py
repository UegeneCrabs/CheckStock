from datetime import date, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.core.constants import TIME, DatabaseDialect, Marketplace
from app.core.stores import STORES
from app.dto.ozon_economics import OzonProductsQuery
from app.dto.ozon_reports import (
    OzonProfitQuery,
    OzonReportCatalogItem,
    OzonReportEvidence,
    OzonReportIdentity,
    OzonTargetConflict,
    OzonTargetEvidence,
    OzonTargetRecord,
    OzonTargetSave,
    OzonTargetScope,
)
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_turnover_repository import AsyncTurnoverRepository
from app.infrastructure.inbound_read_repository import InboundReadRepository
from app.infrastructure.orm import (
    FulfillmentStockDailyHistoryRecord,
    MarketplaceStockDailyHistoryRecord,
    StockItemRecord,
    UnitEconomics1CProductSettingRecord,
    UnitEconomics1CSourceValueRecord,
)
from app.infrastructure.ozon_economics_repository import OzonEconomicsRepository
from app.infrastructure.ozon_list_revision import advance_store_revision
from app.infrastructure.ozon_product_scope import OzonProductKeys, product_key_filters


class OzonReportsRepository:
    def __init__(self, database: AsyncDatabase, inbound: InboundReadRepository | None = None):
        self.database = database
        self.inbound = inbound

    async def catalog(self, stores: tuple[str, ...]) -> tuple[OzonReportCatalogItem, ...]:
        catalog = table_for(StockItemRecord)
        source = table_for(UnitEconomics1CSourceValueRecord)
        async with self.database.transaction() as connection:
            rows = await connection.execute(
                select(
                    catalog.c.store_slug,
                    catalog.c.article,
                    catalog.c.name,
                    catalog.c.image_url,
                    source.c.manager,
                )
                .select_from(catalog.outerjoin(source, source.c.stock_item_id == catalog.c.id))
                .where(
                    catalog.c.marketplace == Marketplace.OZON,
                    catalog.c.store_slug.in_(stores),
                    catalog.c.is_service == 0,
                )
            )
            return tuple(
                OzonReportCatalogItem(**row, store_name=str(STORES[row["store_slug"]]["name"]))
                for row in rows.mappings()
            )

    async def has_product(self, store: str, article: str) -> bool:
        table = table_for(StockItemRecord)
        async with self.database.transaction() as connection:
            return bool(
                await connection.scalar(
                    select(table.c.id)
                    .where(
                        table.c.marketplace == Marketplace.OZON,
                        table.c.store_slug == store,
                        table.c.article == article,
                        table.c.is_service == 0,
                    )
                    .limit(1)
                )
            )

    async def evidence(
        self, query: OzonProfitQuery, stores: tuple[str, ...], *, today: date | None = None
    ) -> OzonReportEvidence:
        request = OzonProductsQuery(stores=stores, period_from=query.date_from, period_to=query.date_to)
        today = today or datetime.now(TIME.moscow_timezone).date()
        economics = OzonEconomicsRepository(self.database, inbound=self.inbound)
        source = await AsyncTurnoverRepository(self.database).read(
            economics.turnover_query(request, today), today=today
        )
        products = await economics.products(
            request,
            last_complete_day=today - timedelta(days=1),
            custom=True,
            today=today,
            turnover_source=source,
        )
        turnover = source.view(request)
        catalog = table_for(StockItemRecord)
        async with self.database.transaction() as connection:
            identities = tuple(
                OzonReportIdentity.model_validate(row)
                for row in (
                    await connection.execute(
                        select(catalog.c.store_slug, catalog.c.article).where(
                            catalog.c.marketplace == Marketplace.OZON,
                            catalog.c.store_slug.in_(stores),
                            catalog.c.is_service == 0,
                        )
                    )
                ).mappings()
            )
            stocked: set[tuple[str, str]] = set()
            for model in (MarketplaceStockDailyHistoryRecord, FulfillmentStockDailyHistoryRecord):
                table = table_for(model)
                stocked.update(
                    (row.store_slug, row.article)
                    for row in await connection.execute(
                        select(table.c.store_slug, table.c.article)
                        .where(
                            table.c.marketplace == Marketplace.OZON,
                            table.c.store_slug.in_(stores),
                            table.c.day.between(query.date_from.isoformat(), query.date_to.isoformat()),
                            table.c.quantity > 0,
                        )
                        .distinct()
                    )
                )
        return OzonReportEvidence(
            products=products.products, turnover=turnover, identities=identities, stocked=frozenset(stocked)
        )

    async def target_evidence(
        self, query: OzonProductsQuery, today: date, selected: frozenset[tuple[str, str]] | None
    ) -> OzonTargetEvidence:
        scope = OzonTargetScope(
            records=await self.targets(query.stores, query.article, selected=selected), selected=selected
        )
        economics = OzonEconomicsRepository(self.database, inbound=self.inbound)
        products = await economics.target_products(query, today, scope)
        return OzonTargetEvidence(products=products, scope=scope)

    async def targets(
        self, stores: tuple[str, ...], article: str = "", *, selected: OzonProductKeys | None = None
    ) -> dict[tuple[str, str], OzonTargetRecord]:
        if not stores or (selected is not None and not selected):
            return {}
        table = table_for(UnitEconomics1CProductSettingRecord)
        statement = select(
            table.c.store_slug,
            table.c.article,
            table.c.target_drr_percent,
            table.c.target_roi_percent,
            table.c.updated_at,
        ).where(table.c.marketplace == Marketplace.OZON, table.c.store_slug.in_(stores))
        if article:
            statement = statement.where(table.c.article == article)
        result = {}
        async with self.database.transaction() as connection:
            for predicates in product_key_filters(table.c.store_slug, table.c.article, selected):
                for row in await connection.execute(statement.where(*predicates)):
                    result[row.store_slug, row.article] = OzonTargetRecord(
                        target_drr_percent=row.target_drr_percent,
                        target_roi_percent=row.target_roi_percent,
                        revision=row.updated_at,
                    )
        return result

    async def save_target(self, command: OzonTargetSave) -> OzonTargetRecord:
        table = table_for(UnitEconomics1CProductSettingRecord)
        change = command.change
        revision = command.saved_at.isoformat()
        values = {
            "target_drr_percent": change.target_drr_percent,
            "target_roi_percent": change.target_roi_percent,
            "updated_at": revision,
            "updated_by_user_id": command.user_id,
            "updated_by_name": command.user_name,
        }
        identity = {
            "store_slug": command.store_slug,
            "marketplace": Marketplace.OZON,
            "article": change.article,
        }
        async with self.database.transaction(write=True) as connection:
            if not change.revision:
                insert = (
                    postgres_insert if self.database.dialect == DatabaseDialect.POSTGRESQL else sqlite_insert
                )
                result = await connection.execute(
                    insert(table).values({**identity, **values}).on_conflict_do_nothing()
                )
            else:
                result = await connection.execute(
                    update(table)
                    .where(
                        table.c.store_slug == command.store_slug,
                        table.c.marketplace == Marketplace.OZON,
                        table.c.article == change.article,
                        table.c.updated_at == change.revision,
                    )
                    .values(values)
                )
            if result.rowcount != 1:
                raise OzonTargetConflict()
            await advance_store_revision(connection, command.store_slug)
        return OzonTargetRecord(
            target_drr_percent=change.target_drr_percent,
            target_roi_percent=change.target_roi_percent,
            revision=revision,
        )
