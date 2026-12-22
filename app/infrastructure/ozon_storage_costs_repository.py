from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.constants import OZON_STORAGE, TIME, OzonBuyoutState
from app.dto.orders import OzonOrderStateEvidence
from app.dto.ozon_cabinet import OzonBuyoutSnapshot, OzonFboCostBasis
from app.dto.ozon_economics import OzonProductsQuery, OzonTurnoverData
from app.dto.ozon_newness import OzonNewness
from app.dto.ozon_storage import StorageData, StoragePeriod, StorageSnapshot
from app.economics.ozon_storage_costs import (
    StorageCosts,
    StorageReportCosts,
    StorageReports,
    confirmed_windows,
    storage_order_start,
)
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.async_turnover_repository import AsyncTurnoverRepository
from app.infrastructure.ozon_cabinet_orm import OzonBuyoutDailyRecord
from app.infrastructure.ozon_newness_repository import OzonNewnessRepository
from app.infrastructure.ozon_product_scope import OzonProductKeys, product_key_filters
from app.infrastructure.ozon_storage_orm import OzonStorageDailyRecord, OzonStorageRunRecord
from app.ozon.cabinet_normalizer import BuyoutParameters, OzonCabinetParameters, confirmed_buyout


def _with_basis(item: StorageSnapshot, basis: OzonFboCostBasis) -> StorageSnapshot:
    if (
        item.version == OZON_STORAGE.formula_version
        and item.per_unit is not None
        and (item.cost_basis is None or item.cost_basis.expected_units is None)
    ):
        return item.model_copy(update={"cost_basis": basis})
    return item.with_cost_basis(basis)


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageContext:
    cabinets: Mapping[str, OzonCabinetParameters] = field(default_factory=dict)
    newness: Mapping[tuple[str, str], OzonNewness] | None = None


@dataclass(slots=True, kw_only=True)
class _ReportReader:
    today: date
    context: StorageContext
    calendar: dict[tuple[str, date], StorageData] = field(default_factory=dict, init=False)
    bases: dict[tuple[str, date, str], OzonFboCostBasis] = field(default_factory=dict, init=False)

    async def _calendar(
        self, connection: AsyncConnection, stores: tuple[str, ...], start: date, end: date
    ) -> None:
        runs = table_for(OzonStorageRunRecord).c
        latest: dict[str, StorageData] = {}
        changes = {}
        for row in await connection.execute(
            select(runs.store_slug, runs.day, runs.completed_at, runs.attempted_at, runs.error)
            .where(runs.store_slug.in_(stores), runs.day <= end.isoformat())
            .order_by(runs.day)
        ):
            day = date.fromisoformat(row.day)
            period = latest[row.store_slug].report_period if row.store_slug in latest else None
            if row.completed_at is not None:
                completed = datetime.fromisoformat(row.completed_at)
                if completed.tzinfo is None or completed.astimezone(TIME.moscow_timezone).date() > day:
                    continue
                period = StoragePeriod.for_day(day)
            latest[row.store_slug] = StorageData(
                report_period=period,
                attempted_at=datetime.fromisoformat(row.attempted_at),
                error=row.error,
                stale=row.error is not None,
            )
            changes[row.store_slug, max(day, start)] = latest[row.store_slug]
        latest.clear()
        for n in range((end - start).days + 1):
            day = start + timedelta(days=n)
            for store in stores:
                if (store, day) in changes:
                    latest[store] = changes[store, day]
                if store in latest:
                    self.calendar[store, day] = latest[store]

    async def _historical_bases(self, connection: AsyncConnection, periods: set[tuple[str, str]]) -> None:
        table = table_for(OzonBuyoutDailyRecord).c
        for row in await connection.execute(
            select(table.store_slug, table.day, table.payload).where(
                tuple_(table.store_slug, table.day).in_(tuple(periods))
            )
        ):
            source = OzonBuyoutSnapshot.model_validate_json(row.payload)
            if (
                source.store_slug != row.store_slug
                or source.day.isoformat() != row.day
                or source.observed_at.tzinfo is None
                or source.observed_at.astimezone(TIME.moscow_timezone).date() != source.day
                or source.state != OzonBuyoutState.AVAILABLE
                or source.missing_dates
                or source.error
            ):
                continue
            rule = BuyoutParameters.from_snapshot(source, source.observed_at, None)
            if not rule.matches:
                continue
            for item in source.products:
                if (
                    item.fbo_ordered is None
                    or item.fbo_cancelled is None
                    or not 0 <= item.fbo_cancelled <= item.fbo_ordered
                    or min(item.received, item.returned, item.cancelled, item.unknown_cancelled) < 0
                    or item.returned > item.received
                    or item.percent is not None
                    and item.percent != confirmed_buyout(item.received, item.cancelled, item.returned)
                ):
                    continue
                self.bases[source.store_slug, source.day, item.article] = OzonFboCostBasis(
                    ordered=item.fbo_ordered,
                    cancelled=item.fbo_cancelled,
                    buyout_percent=rule.resolve(item).percent,
                )

    async def read(
        self,
        connection: AsyncConnection,
        stores: tuple[str, ...],
        start: date,
        end: date,
        articles: OzonProductKeys | None,
    ) -> StorageReports:
        await self._calendar(connection, stores, start, end)
        periods = {
            (store, data.report_period.day): data.report_period
            for (store, _), data in self.calendar.items()
            if data.report_period
        }
        if not periods:
            return StorageReports(calendar=self.calendar, reports={})
        daily = table_for(OzonStorageDailyRecord).c
        query = select(daily.store_slug, daily.day, daily.article, daily.payload).where(
            tuple_(daily.store_slug, daily.day).in_(tuple((store, day.isoformat()) for store, day in periods))
        )
        missing = set()
        rows: dict[tuple[str, date], list[StorageSnapshot]] = defaultdict(list)
        for predicates in product_key_filters(daily.store_slug, daily.article, articles):
            for row in await connection.execute(query.where(*predicates)):
                item = StorageSnapshot.model_validate_json(row.payload)
                day = item.period.day
                if (
                    (item.store_slug, item.article, day.isoformat()) != (row.store_slug, row.article, row.day)
                    or item.observed_at.tzinfo is None
                    or item.observed_at.astimezone(TIME.moscow_timezone).date() > day
                ):
                    continue
                cabinet = self.context.cabinets.get(item.store_slug) if day == self.today else None
                basis = (
                    cabinet.cost_basis(item.article) if cabinet and item.article in cabinet.products else None
                )
                if basis is not None and basis.expected_units is not None:
                    item = _with_basis(item, basis)
                elif item.cost_basis is None or item.cost_basis.expected_units is None:
                    missing.add((row.store_slug, row.day))
                elif item.per_unit is None or item.version != OZON_STORAGE.formula_version:
                    item = item.with_cost_basis(item.cost_basis)
                rows[item.store_slug, day].append(item)
        if missing:
            await self._historical_bases(connection, missing)
        reports = {}
        for (store, day), period in periods.items():
            products = []
            for item in rows[store, day]:
                if item.cost_basis is None or item.cost_basis.expected_units is None:
                    basis = self.bases.get((store, day, item.article))
                    if basis is not None and basis.expected_units is not None:
                        item = _with_basis(item, basis)
                    elif item.version != OZON_STORAGE.formula_version:
                        item = item.with_cost_basis(item.cost_basis)
                products.append(item)
            reports[store, day] = StorageReportCosts.build(period, tuple(products))
        return StorageReports(calendar=self.calendar, reports=reports)


class OzonStorageCostsRepository:
    def __init__(self, database: AsyncDatabase) -> None:
        self.database = database

    async def observed(
        self,
        stores: tuple[str, ...],
        day: date,
        context: StorageContext,
    ) -> StorageReports:
        async with self.database.transaction() as connection:
            return await _ReportReader(today=day, context=context).read(connection, stores, day, day, None)

    async def load(
        self,
        stores: tuple[str, ...],
        start: date,
        end: date,
        *,
        today: date,
        articles: OzonProductKeys | None = None,
        turnover: OzonTurnoverData | None = None,
        order_states: OzonOrderStateEvidence | None = None,
        context: StorageContext | None = None,
        now: datetime | None = None,
    ) -> StorageCosts:
        first = storage_order_start(start)
        if order_states is None:
            order_states = await AsyncOrdersRepository(self.database).state_evidence(
                stores, first if turnover is None else today, end
            )
        if turnover is None:
            article = next(iter(articles))[1] if articles and len(articles) == 1 else ""
            turnover = await AsyncTurnoverRepository(self.database).load(
                OzonProductsQuery(stores=stores, article=article, period_from=first, period_to=end),
                order_states=order_states,
                today=today,
            )
        context = context or StorageContext()
        newness = context.newness
        if newness is None:
            newness = await OzonNewnessRepository(self.database).load(stores, end, articles=articles)
        needs_average = any(
            value.observed_since is not None and (start - value.observed_since).days <= value.threshold_days
            for value in newness.values()
        )
        async with self.database.transaction() as connection:
            reports = await _ReportReader(today=today, context=context).read(
                connection, stores, start, end, None if needs_average else articles
            )
        return StorageCosts(
            history=reports,
            orders=turnover,
            confirmed=confirmed_windows(
                turnover, order_states, today, now or datetime.now(TIME.moscow_timezone)
            ),
            newness=newness,
        )
