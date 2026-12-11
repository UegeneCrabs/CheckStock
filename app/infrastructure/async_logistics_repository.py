from collections.abc import Mapping
from datetime import UTC, date, datetime, time

from sqlalchemy import delete, select
from sqlalchemy.engine import ScalarResult
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.constants import OZON_LOGISTICS, TIME, Marketplace
from app.dto.ozon_logistics import LogisticsSnapshot, LogisticsStoreData, LogisticsStoreSnapshot
from app.infrastructure.async_database import AsyncDatabase, table_for, upsert
from app.infrastructure.orm import StockItemRecord
from app.infrastructure.ozon_cabinet_repository import OzonCabinetRepository
from app.infrastructure.ozon_logistics_orm import (
    OzonFboHandoffRecord,
    OzonLogisticsDailyRecord,
    OzonLogisticsRunRecord,
)
from app.infrastructure.ozon_product_scope import OzonProductKeys, product_key_filters
from app.ozon.cabinet_normalizer import OzonCabinetParameters


class AsyncLogisticsRepository:
    def __init__(self, database: AsyncDatabase):
        self.database = database

    async def completed(self, store: str, day: date) -> bool:
        async with self.database.transaction() as connection:
            return await self._completed(connection, store, day)

    @staticmethod
    async def _completed(connection: AsyncConnection, store: str, day: date) -> bool:
        runs = table_for(OzonLogisticsRunRecord)
        daily = table_for(OzonLogisticsDailyRecord)
        completed_at = await connection.scalar(
            select(runs.c.completed_at).where(runs.c.store_slug == store, runs.c.day == day.isoformat())
        )
        if completed_at is None:
            return False
        payload = await connection.scalar(
            select(daily.c.payload)
            .where(daily.c.store_slug == store, daily.c.day == day.isoformat())
            .limit(1)
        )
        if payload is None:
            return True
        snapshot = LogisticsSnapshot.model_validate_json(payload)
        return snapshot.version >= OZON_LOGISTICS.formula_version and snapshot.cohorts is not None

    async def articles(self, store: str) -> tuple[str, ...]:
        table = table_for(StockItemRecord)
        async with self.database.transaction() as connection:
            values: ScalarResult[str] = await connection.scalars(
                select(table.c.article)
                .distinct()
                .where(table.c.store_slug == store, table.c.marketplace == Marketplace.OZON)
            )
            return tuple(values)

    async def commit(self, snapshot: LogisticsStoreSnapshot) -> None:
        daily = table_for(OzonLogisticsDailyRecord)
        runs = table_for(OzonLogisticsRunRecord)
        async with self.database.transaction(write=True) as connection:
            if await self._completed(connection, snapshot.store_slug, snapshot.period.day):
                return
            await connection.execute(
                delete(daily).where(
                    daily.c.store_slug == snapshot.store_slug, daily.c.day == snapshot.period.day.isoformat()
                )
            )
            for posting in snapshot.handed_off_cancellations:
                await connection.execute(
                    upsert(
                        connection,
                        table_for(OzonFboHandoffRecord),
                        {
                            "store_slug": snapshot.store_slug,
                            "posting_number": posting,
                            "observed_at": snapshot.observed_at.isoformat(),
                        },
                        ("store_slug", "posting_number"),
                    )
                )
            for product in snapshot.products:
                if product.store_slug != snapshot.store_slug or product.period != snapshot.period:
                    raise ValueError("Inconsistent logistics snapshot identity")
                await connection.execute(
                    upsert(
                        connection,
                        daily,
                        {
                            "store_slug": snapshot.store_slug,
                            "day": snapshot.period.day.isoformat(),
                            "article": product.article,
                            "period_from": snapshot.period.start.isoformat(),
                            "period_to": snapshot.period.end.isoformat(),
                            "observed_at": snapshot.observed_at.isoformat(),
                            "payload": product.model_dump_json(),
                        },
                        ("store_slug", "day", "article"),
                    )
                )
            await connection.execute(
                upsert(
                    connection,
                    runs,
                    {
                        "store_slug": snapshot.store_slug,
                        "day": snapshot.period.day.isoformat(),
                        "attempted_at": snapshot.observed_at.isoformat(),
                        "completed_at": snapshot.observed_at.isoformat(),
                        "error": None,
                    },
                    ("store_slug", "day"),
                )
            )

    async def fail(self, store: str, day: date, error: str) -> None:
        table = table_for(OzonLogisticsRunRecord)
        async with self.database.transaction(write=True) as connection:
            previous = await connection.scalar(
                select(table.c.completed_at).where(
                    table.c.store_slug == store, table.c.day == day.isoformat()
                )
            )
            if previous is None or not await self._completed(connection, store, day):
                await connection.execute(
                    upsert(
                        connection,
                        table,
                        {
                            "store_slug": store,
                            "day": day.isoformat(),
                            "attempted_at": datetime.now(UTC).isoformat(),
                            "completed_at": previous,
                            "error": error,
                        },
                        ("store_slug", "day"),
                    )
                )

    async def history(
        self, stores: tuple[str, ...], start: date, end: date, article: str = ""
    ) -> tuple[LogisticsSnapshot, ...]:
        table = table_for(OzonLogisticsDailyRecord)
        query = select(table.c.payload).where(
            table.c.store_slug.in_(stores), table.c.day >= start.isoformat(), table.c.day <= end.isoformat()
        )
        if article:
            query = query.where(table.c.article == article)
        async with self.database.transaction() as connection:
            rows: ScalarResult[str] = await connection.scalars(
                query.order_by(table.c.day, table.c.store_slug, table.c.article)
            )
            return tuple(LogisticsSnapshot.model_validate_json(row) for row in rows)

    async def latest(
        self,
        stores: tuple[str, ...],
        day: date,
        cabinets: Mapping[str, OzonCabinetParameters] | None = None,
        *,
        articles: OzonProductKeys | None = None,
    ) -> tuple[LogisticsStoreData, ...]:
        if not stores:
            return ()
        if cabinets is None:
            now = datetime.combine(day, time.max, TIME.moscow_timezone)
            cabinets = await OzonCabinetRepository(self.database).parameters(stores, day, now)
        table = table_for(OzonLogisticsDailyRecord)
        runs = table_for(OzonLogisticsRunRecord)
        async with self.database.transaction() as connection:
            statement = (
                select(table.c.payload)
                .join(runs, (runs.c.store_slug == table.c.store_slug) & (runs.c.day == table.c.day))
                .where(
                    table.c.store_slug.in_(stores),
                    table.c.day == day.isoformat(),
                    runs.c.completed_at.is_not(None),
                )
            )
            payloads: list[str] = []
            for predicates in product_key_filters(table.c.store_slug, table.c.article, articles):
                payloads.extend(await connection.scalars(statement.where(*predicates)))
            attempts = {
                row.store_slug: row
                for row in await connection.execute(
                    select(runs).where(runs.c.store_slug.in_(stores), runs.c.day == day.isoformat())
                )
            }
        products: dict[str, list[LogisticsSnapshot]] = {store: [] for store in stores}
        for payload in payloads:
            snapshot = LogisticsSnapshot.model_validate_json(payload)
            products[snapshot.store_slug].append(
                snapshot.with_buyout_percent(
                    cabinets[snapshot.store_slug].logistics_buyout_percent(snapshot.article)
                )
            )
        return tuple(
            LogisticsStoreData(
                store_slug=store,
                products=tuple(products[store]),
                attempted_at=datetime.fromisoformat(attempts[store].attempted_at)
                if store in attempts
                else None,
                error=attempts[store].error if store in attempts else None,
            )
            for store in stores
        )
