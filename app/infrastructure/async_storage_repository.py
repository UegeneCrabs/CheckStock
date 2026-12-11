from collections import defaultdict
from collections.abc import Mapping
from datetime import UTC, date, datetime, time

from sqlalchemy import func, select, tuple_
from sqlalchemy.engine import ScalarResult

from app.core.constants import TIME, Marketplace
from app.dto.ozon_storage import (
    StoragePeriod,
    StorageReportTicket,
    StorageSnapshot,
    StorageStoreData,
    StorageStoreSnapshot,
)
from app.infrastructure.async_database import AsyncDatabase, table_for, upsert
from app.infrastructure.orm import StockItemRecord
from app.infrastructure.ozon_cabinet_repository import OzonCabinetRepository
from app.infrastructure.ozon_product_scope import OzonProductKeys, product_key_filters
from app.infrastructure.ozon_storage_orm import (
    OzonStorageDailyRecord,
    OzonStorageReportRecord,
    OzonStorageRunRecord,
)
from app.ozon.cabinet_normalizer import OzonCabinetParameters


class AsyncStorageRepository:
    def __init__(self, database: AsyncDatabase):
        self.database = database

    async def ticket(self, store: str, day: date) -> StorageReportTicket:
        table = table_for(OzonStorageReportRecord)
        async with self.database.transaction() as connection:
            row = (
                (
                    await connection.execute(
                        select(table).where(table.c.store_slug == store, table.c.day == day.isoformat())
                    )
                )
                .mappings()
                .one_or_none()
            )
            return (
                StorageReportTicket(code=row["code"], attempts=row["attempts"])
                if row
                else StorageReportTicket()
            )

    async def save_ticket(self, store: str, day: date, ticket: StorageReportTicket) -> None:
        table = table_for(OzonStorageReportRecord)
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                upsert(
                    connection,
                    table,
                    {
                        "store_slug": store,
                        "day": day.isoformat(),
                        "code": ticket.code,
                        "attempts": ticket.attempts,
                    },
                    ("store_slug", "day"),
                )
            )

    async def completed(self, store: str, day: date) -> bool:
        table = table_for(OzonStorageRunRecord)
        async with self.database.transaction() as connection:
            value = await connection.scalar(
                select(table.c.completed_at).where(
                    table.c.store_slug == store, table.c.day == day.isoformat()
                )
            )
            return value is not None

    async def articles(self, store: str) -> tuple[str, ...]:
        table = table_for(StockItemRecord)
        async with self.database.transaction() as connection:
            values: ScalarResult[str] = await connection.scalars(
                select(table.c.article)
                .distinct()
                .where(table.c.store_slug == store, table.c.marketplace == Marketplace.OZON)
            )
            return tuple(values)

    async def commit(self, snapshot: StorageStoreSnapshot) -> None:
        daily = table_for(OzonStorageDailyRecord)
        runs = table_for(OzonStorageRunRecord)
        async with self.database.transaction(write=True) as connection:
            previous = await connection.scalar(
                select(runs.c.completed_at).where(
                    runs.c.store_slug == snapshot.store_slug, runs.c.day == snapshot.period.day.isoformat()
                )
            )
            if previous is not None:
                return
            for product in snapshot.products:
                if product.store_slug != snapshot.store_slug or product.period != snapshot.period:
                    raise ValueError("Inconsistent storage snapshot identity")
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
        table = table_for(OzonStorageRunRecord)
        async with self.database.transaction(write=True) as connection:
            previous = await connection.scalar(
                select(table.c.completed_at).where(
                    table.c.store_slug == store, table.c.day == day.isoformat()
                )
            )
            if previous is None:
                await connection.execute(
                    upsert(
                        connection,
                        table,
                        {
                            "store_slug": store,
                            "day": day.isoformat(),
                            "attempted_at": datetime.now(UTC).isoformat(),
                            "completed_at": None,
                            "error": error,
                        },
                        ("store_slug", "day"),
                    )
                )

    async def history(
        self, stores: tuple[str, ...], start: date, end: date, article: str = ""
    ) -> tuple[StorageSnapshot, ...]:
        table = table_for(OzonStorageDailyRecord)
        query = select(table.c.payload).where(
            table.c.store_slug.in_(stores), table.c.day >= start.isoformat(), table.c.day <= end.isoformat()
        )
        if article:
            query = query.where(table.c.article == article)
        async with self.database.transaction() as connection:
            rows: ScalarResult[str] = await connection.scalars(
                query.order_by(table.c.day, table.c.store_slug, table.c.article)
            )
            return tuple(StorageSnapshot.model_validate_json(row) for row in rows)

    async def latest(
        self,
        stores: tuple[str, ...],
        day: date,
        cabinets: Mapping[str, OzonCabinetParameters] | None = None,
        *,
        articles: OzonProductKeys | None = None,
        exact_day: bool = False,
    ) -> tuple[StorageStoreData, ...]:
        if not stores:
            return ()
        table = table_for(OzonStorageDailyRecord)
        runs = table_for(OzonStorageRunRecord)
        dates = (
            select(
                runs.c.store_slug,
                func.max(runs.c.day).label("attempt_day"),
                func.max(runs.c.day).filter(runs.c.completed_at.is_not(None)).label("report_day"),
            )
            .where(
                runs.c.store_slug.in_(stores),
                runs.c.day == day.isoformat() if exact_day else runs.c.day <= day.isoformat(),
            )
            .group_by(runs.c.store_slug)
            .subquery()
        )
        async with self.database.transaction() as connection:
            attempts = {
                row.store_slug: row
                for row in await connection.execute(
                    select(runs.c.store_slug, runs.c.attempted_at, runs.c.error, dates.c.report_day).join(
                        dates, (runs.c.store_slug == dates.c.store_slug) & (runs.c.day == dates.c.attempt_day)
                    )
                )
            }
            report_days = {store: row.report_day for store, row in attempts.items() if row.report_day}
            statement = select(table.c.payload).where(
                tuple_(table.c.store_slug, table.c.day).in_(tuple(report_days.items()))
            )
            payloads: list[str] = []
            for predicates in product_key_filters(table.c.store_slug, table.c.article, articles):
                payloads.extend(await connection.scalars(statement.where(*predicates)))
        periods = {
            store: StoragePeriod.for_day(date.fromisoformat(value)) for store, value in report_days.items()
        }
        parameters = dict(cabinets or {})
        by_day: dict[date, list[str]] = defaultdict(list)
        for store, period in periods.items():
            if period.day != day or store not in parameters:
                by_day[period.day].append(store)
        cabinet_repo = OzonCabinetRepository(self.database)
        for report_day, group in by_day.items():
            now = datetime.combine(report_day, time.max, TIME.moscow_timezone)
            parameters.update(await cabinet_repo.parameters(tuple(group), report_day, now))
        products: dict[str, list[StorageSnapshot]] = {store: [] for store in stores}
        for payload in payloads:
            snapshot = StorageSnapshot.model_validate_json(payload)
            basis = snapshot.cost_basis
            if snapshot.period.day == day or basis is None or basis.buyout_percent is None:
                basis = parameters[snapshot.store_slug].cost_basis(snapshot.article)
            products[snapshot.store_slug].append(snapshot.with_cost_basis(basis))
        return tuple(
            StorageStoreData(
                store_slug=store,
                report_period=periods.get(store),
                products=tuple(products[store]),
                attempted_at=datetime.fromisoformat(attempts[store].attempted_at)
                if store in attempts
                else None,
                error=attempts[store].error if store in attempts else None,
            )
            for store in stores
        )
