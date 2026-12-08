from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from typing import cast

from sqlalchemy import Table, and_, func, or_, select
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.sql.elements import ColumnElement

from app.core.constants import OZON_CALENDAR, OZON_MARGIN, Marketplace
from app.core.request_profile import stage
from app.dto.ozon_advertising import AdvertisingPeriod
from app.dto.ozon_calendar import (
    OzonCalendarJournal,
    OzonCalendarJournals,
    OzonCalendarKey,
    OzonCalendarProduct,
    OzonCalendarProductSource,
    OzonCalendarSources,
)
from app.dto.ozon_economics import OzonProductsQuery
from app.dto.ozon_margin import OzonMarginSnapshot
from app.economics import ozon_calendar
from app.infrastructure import daily_economics_orm as daily_economics_orm
from app.infrastructure.async_advertising_repository import AsyncAdvertisingRepository
from app.infrastructure.async_database import AsyncDatabase, table_for, upsert
from app.infrastructure.async_turnover_repository import AsyncTurnoverRepository
from app.infrastructure.orm import CatalogBarcodeRecord, OrmBase, StockItemRecord
from app.infrastructure.ozon_margin_orm import OzonMarginDailyRecord
from app.ozon import tokens


def records_table() -> Table:
    return OrmBase.metadata.tables[OZON_CALENDAR.records_table]


def identity(table: Table, key: OzonCalendarKey) -> tuple[ColumnElement[bool], ...]:
    return (
        table.c.marketplace == Marketplace.OZON,
        table.c.store_slug == key.store,
        table.c.article == key.article,
        table.c.day == key.day.isoformat(),
    )


class OzonCalendarRepository:
    def __init__(self, database: AsyncDatabase):
        self.database = database

    async def days(self, store: str, day: date, article: str = "") -> OzonCalendarSources:
        catalog = table_for(StockItemRecord)
        codes = table_for(CatalogBarcodeRecord)
        snapshots = table_for(OzonMarginDailyRecord)
        records = records_table()
        catalog_scope = (
            catalog.c.marketplace == Marketplace.OZON,
            catalog.c.store_slug == store,
            catalog.c.is_service == 0,
        )
        async with self.database.transaction() as connection:
            products = tuple(
                OzonCalendarProduct.model_validate(row)
                for row in (
                    await connection.execute(
                        select(
                            catalog.c.article, catalog.c.name, catalog.c.barcode, catalog.c.image_url
                        ).where(*catalog_scope, *((catalog.c.article == article,) if article else ()))
                    )
                ).mappings()
            )
            barcodes: dict[str, list[str]] = {}
            for row in await connection.execute(
                select(catalog.c.article, codes.c.barcode)
                .join(codes, codes.c.stock_item_id == catalog.c.id)
                .where(*catalog_scope, *((catalog.c.article == article,) if article else ()))
            ):
                barcodes.setdefault(row.article, []).append(row.barcode)
            raw = tuple(
                OzonMarginSnapshot.model_validate_json(payload)
                for payload in await connection.scalars(
                    select(snapshots.c.payload).where(
                        snapshots.c.store_slug == store,
                        snapshots.c.day == day.isoformat(),
                        *((snapshots.c.article == article,) if article else ()),
                    )
                )
            )
            journals = {
                value.source.article: value
                for payload in await connection.scalars(
                    select(records.c.payload_json).where(
                        records.c.marketplace == Marketplace.OZON,
                        records.c.store_slug == store,
                        records.c.day == day.isoformat(),
                        *((records.c.article == article,) if article else ()),
                    )
                )
                for value in (OzonCalendarJournal.model_validate_json(payload),)
            }
            first_day = await connection.scalar(
                select(func.min(snapshots.c.day))
                .join(
                    catalog,
                    (catalog.c.store_slug == snapshots.c.store_slug)
                    & (catalog.c.article == snapshots.c.article),
                )
                .where(*catalog_scope)
            )
        saved = {
            item.article: journals.get(
                item.article, OzonCalendarJournal(original=item, source=item)
            ).model_copy(update={"source": item})
            for item in raw
            if item.version == OZON_MARGIN.version
        }
        period = AdvertisingPeriod(start=day, end=day)
        orders = await AsyncTurnoverRepository(self.database).load(
            OzonProductsQuery(stores=(store,), article=article, period_from=day, period_to=day)
        )
        advertising = await AsyncAdvertisingRepository(self.database).overlapping((store,), period)
        return OzonCalendarSources(
            first_day=date.fromisoformat(first_day) if first_day else None,
            turnover=orders,
            advertising=advertising,
            credentials_present=tokens.has_performance_credentials(store),
            products=tuple(
                OzonCalendarProductSource(
                    product=product.model_copy(
                        update={
                            "barcodes": tuple(
                                sorted({product.barcode, *barcodes.get(product.article, ())} - {""})
                            )
                        }
                    ),
                    journal=saved.get(product.article),
                )
                for product in products
            ),
        )

    async def read_journals(self, *groups: tuple[OzonMarginSnapshot, ...]) -> OzonCalendarJournals:
        scopes: dict[tuple[date, date, str | None], set[str]] = defaultdict(set)
        keys: set[tuple[str, str, str]] = set()
        for snapshots in groups:
            by_store: dict[str, list[OzonMarginSnapshot]] = defaultdict(list)
            for item in snapshots:
                by_store[item.store_slug].append(item)
                keys.add((item.store_slug, item.article, item.day.isoformat()))
            for store, items in by_store.items():
                days = tuple(item.day for item in items)
                first_article = items[0].article
                article = first_article if all(item.article == first_article for item in items) else None
                scopes[min(days), max(days), article].add(store)
        if not scopes:
            return {}
        table = records_table()
        statement = select(table.c.store_slug, table.c.article, table.c.day, table.c.payload_json).where(
            table.c.marketplace == Marketplace.OZON,
            or_(
                *(
                    and_(
                        table.c.store_slug.in_(tuple(sorted(stores))),
                        table.c.day.between(start.isoformat(), end.isoformat()),
                        *((table.c.article == article,) if article is not None else ()),
                    )
                    for (start, end, article), stores in scopes.items()
                )
            ),
        )
        async with self.database.transaction() as connection:
            rows = cast("Sequence[Row[str, str, str, str]]", (await connection.execute(statement)).all())
        with stage("margin.journals.decode"):
            journals: dict[tuple[str, str, date], OzonCalendarJournal] = {}
            for store_slug, product, iso_day, payload in rows:
                if (store_slug, product, iso_day) in keys:
                    journal = OzonCalendarJournal.model_validate_json(payload)
                    journals[store_slug, product, date.fromisoformat(iso_day)] = journal
        return journals

    async def apply(self, snapshots: tuple[OzonMarginSnapshot, ...]) -> tuple[OzonMarginSnapshot, ...]:
        return ozon_calendar.apply_journals(snapshots, await self.read_journals(snapshots))

    @staticmethod
    async def observe(connection: AsyncConnection, snapshot: OzonMarginSnapshot) -> None:
        key = OzonCalendarKey(store=snapshot.store_slug, article=snapshot.article, day=snapshot.day)
        table = records_table()
        payload = await connection.scalar(
            select(table.c.payload_json).where(*identity(table, key)).with_for_update()
        )
        previous = OzonCalendarJournal.model_validate_json(payload) if payload else None
        journal = (
            previous.model_copy(update={"source": snapshot, "revision": previous.revision + 1})
            if previous
            else OzonCalendarJournal(original=snapshot, source=snapshot, revision=1)
        )
        keys = {
            "marketplace": Marketplace.OZON,
            "store_slug": key.store,
            "article": key.article,
            "day": key.day.isoformat(),
        }
        await connection.execute(
            upsert(
                connection,
                table,
                {
                    **keys,
                    "revision": journal.revision,
                    "payload_json": journal.model_dump_json(),
                    "updated_at": snapshot.observed_at.isoformat(),
                },
                tuple(keys),
            )
        )
