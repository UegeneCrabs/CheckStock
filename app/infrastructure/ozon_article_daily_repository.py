from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    and_,
    cast,
    insert,
    literal,
    null,
    select,
    union_all,
    update,
)
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.constants import (
    OZON_ADVERTISING,
    AdvertisingAllocation,
    AdvertisingError,
    AdvertisingSource,
    DatabaseDialect,
)
from app.core.constants import AdvertisingDailyLoadState as LoadStatus
from app.dto.common import DtoModel
from app.dto.ozon_advertising import AdvertisingFact, AdvertisingPeriod, AdvertisingSnapshot
from app.infrastructure.async_database import AsyncDatabase
from app.ozon.advertising_article_days import ArticleDay, article_days, kopecks

schema = MetaData()


def article_columns() -> tuple[Column[str], Column[date], Column[str], Column[int]]:
    return (
        Column("store_slug", String, primary_key=True),
        Column("day", Date, primary_key=True),
        Column("article", String, primary_key=True),
        Column("spend_kopecks", BigInteger, nullable=False),
    )


cpo = Table("ozon_cpo_all_article_daily", schema, *article_columns())
cpc = Table(
    "ozon_cpc_article_daily",
    schema,
    *article_columns(),
    Column("impressions", BigInteger, nullable=False),
    Column("clicks", BigInteger, nullable=False),
    Column("traffic_complete", Boolean, nullable=False),
)
loads = Table(
    "ozon_advertising_daily_loads",
    schema,
    Column("store_slug", String, primary_key=True),
    Column("day", Date, primary_key=True),
    Column("source", String, primary_key=True),
    Column("status", String, nullable=False),
    Column("last_attempt_at", DateTime, nullable=False),
    Column("last_applied_at", DateTime),
    Column("source_rows", Integer),
    Column("unallocated_kopecks", BigInteger),
    Column("error_code", String),
)


history = Table(
    "ozon_advertising_article_history",
    schema,
    Column("store_slug", String, primary_key=True),
    Column("next_day", Date, nullable=False),
)


def context_key() -> tuple[Column[str], Column[date], Column[str]]:
    return (
        Column("store_slug", String, primary_key=True),
        Column("day", Date, primary_key=True),
        Column("source", String, primary_key=True),
    )


contexts = Table(
    "ozon_advertising_article_day_context",
    schema,
    *context_key(),
    Column("period_from", Date, nullable=False),
    Column("period_to", Date, nullable=False),
    Column("traffic_collected", Boolean, nullable=False),
    Column("campaign_id", String),
    Column("finalized", Boolean, nullable=False),
)
adjustments = Table(
    "ozon_advertising_article_day_adjustments",
    schema,
    *context_key(),
    Column("position", Integer, primary_key=True),
    Column("campaign_id", String, nullable=False),
    Column("kind", String, nullable=False),
    Column("amount_kopecks", BigInteger, nullable=False),
)


exceptions = Table(
    "ozon_advertising_article_day_exceptions",
    schema,
    *context_key(),
    Column("position", Integer, primary_key=True),
    Column("article", String),
    Column("raw_type", String, nullable=False),
    Column("allocation", String, nullable=False),
    Column("amount_kopecks", BigInteger, nullable=False),
    Column("impressions", BigInteger),
    Column("clicks", BigInteger),
)


Index("ix_ozon_cpo_daily_store_article_day", cpo.c.store_slug, cpo.c.article, cpo.c.day)
Index("ix_ozon_cpc_daily_store_article_day", cpc.c.store_slug, cpc.c.article, cpc.c.day)
tables = {AdvertisingSource.ALL_PRODUCTS: cpo, AdvertisingSource.CPC: cpc}


@dataclass(frozen=True, slots=True, kw_only=True)
class ArticleRow:
    source: AdvertisingSource
    day: date
    article: str
    spend_kopecks: int
    impressions: int | None
    clicks: int | None
    traffic_complete: bool | None


@dataclass(frozen=True, slots=True, kw_only=True)
class DayCoverage:
    day: date
    source: AdvertisingSource
    status: LoadStatus
    last_applied_at: datetime | None
    unallocated_kopecks: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class DailyRead:
    rows: tuple[ArticleRow, ...]
    coverage: tuple[DayCoverage, ...]


class AppliedDay(DtoModel):
    day: date
    last_applied_at: datetime | None
    last_attempt_at: datetime
    source_rows: int | None
    unallocated_kopecks: int | None
    period_from: date | None
    period_to: date | None
    finalized: bool | None
    traffic_collected: bool | None
    campaign_id: str | None

    def matches(self, version: datetime, data: ArticleDay) -> bool:
        context = data.context
        return (
            self.last_applied_at == version
            and self.source_rows == data.source_rows
            and context is not None
            and self.period_from == context.period.start
            and self.period_to == context.period.end
            and self.finalized == context.finalized
            and self.traffic_collected == context.traffic_collected
            and self.campaign_id == context.campaign_id
        )


class ArticleException(DtoModel):
    article: str | None
    raw_type: str
    allocation: AdvertisingAllocation
    amount_kopecks: int
    impressions: int | None
    clicks: int | None

    @classmethod
    def from_fact(cls, fact: AdvertisingFact) -> "ArticleException":
        return cls(
            article=fact.article,
            raw_type=fact.raw_type,
            allocation=fact.allocation,
            amount_kopecks=kopecks(fact.amount),
            impressions=fact.impressions,
            clicks=fact.clicks,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DailyAllocation:
    rows: frozenset[ArticleRow]
    details: tuple[ArticleException, ...]
    unallocated_kopecks: int | None

    @classmethod
    def from_day(cls, source: AdvertisingSource, data: ArticleDay) -> "DailyAllocation":
        traffic = source == AdvertisingSource.CPC
        return cls(
            rows=frozenset(
                ArticleRow(
                    source=source,
                    day=data.day,
                    article=article,
                    spend_kopecks=amount.spend_kopecks,
                    impressions=amount.impressions if traffic else None,
                    clicks=amount.clicks if traffic else None,
                    traffic_complete=amount.traffic_complete if traffic else None,
                )
                for article, amount in data.articles.items()
            ),
            details=tuple(ArticleException.from_fact(f) for f in data.exceptions),
            unallocated_kopecks=data.unallocated_kopecks,
        )

    def matches_partial_retry(
        self, before: AdvertisingSnapshot, after: AdvertisingSnapshot, initial: "DailyAllocation", day: date
    ) -> bool:
        applied = {row.article for row in self.rows - initial.rows}
        pairs = tuple(
            (old, new) for old, new in zip(before.facts, after.facts, strict=True) if old.day == day
        )
        skus: dict[str, set[str]] = {}
        for old, new in pairs:
            if old != new and new.article and new.article in applied and new.advertised_sku:
                skus.setdefault(new.article, set()).add(new.advertised_sku)
        if not skus:
            return False

        def matches(deferred: str | None = None) -> bool:
            facts = tuple(
                new if new.article in applied and new.advertised_sku != deferred else old
                for old, new in pairs
            )
            snapshot = before.model_copy(update={"facts": facts})
            restored = next(item for item in article_days(snapshot) if item.day == day)
            return self == DailyAllocation.from_day(before.source, restored)

        return matches() or any(matches(sku) for group in skus.values() if len(group) > 1 for sku in group)


async def _read_allocation(
    conn: AsyncConnection, store: str, source: AdvertisingSource, day: date, unallocated: int | None
) -> DailyAllocation:
    table = tables[source]
    traffic = source == AdvertisingSource.CPC
    totals = await conn.execute(select(table).filter_by(store_slug=store, day=day))
    rows = frozenset(
        ArticleRow(
            source=source,
            day=day,
            article=row.article,
            spend_kopecks=row.spend_kopecks,
            impressions=row.impressions if traffic else None,
            clicks=row.clicks if traffic else None,
            traffic_complete=row.traffic_complete if traffic else None,
        )
        for row in totals
    )
    details = await conn.execute(
        select(exceptions).filter_by(store_slug=store, day=day, source=source).order_by(exceptions.c.position)
    )
    return DailyAllocation(
        rows=rows,
        details=tuple(ArticleException.model_validate(row) for row in details),
        unallocated_kopecks=unallocated,
    )


async def _replace_day(
    conn: AsyncConnection,
    store: str,
    source: AdvertisingSource,
    data: ArticleDay,
    *,
    keep_context: bool = False,
) -> None:
    table = tables[source]
    day = data.day
    key = {"store_slug": store, "day": day, "source": source.value}
    scope = and_(table.c.store_slug == store, table.c.day == day)
    rows = []
    for article, amount in sorted(data.articles.items()):
        row: dict[str, object] = {
            "store_slug": store,
            "day": day,
            "article": article,
            "spend_kopecks": amount.spend_kopecks,
        }
        if source == AdvertisingSource.CPC:
            row.update(
                impressions=amount.impressions,
                clicks=amount.clicks,
                traffic_complete=amount.traffic_complete,
            )
        rows.append(row)
    await conn.execute(table.delete().where(scope))
    if rows:
        await conn.execute(insert(table), rows)
    await conn.execute(exceptions.delete().filter_by(**key))
    if data.exceptions and data.context is not None:
        await conn.execute(
            insert(exceptions),
            [
                dict(**key, position=i, **ArticleException.from_fact(f).model_dump(mode="json"))
                for i, f in enumerate(data.exceptions)
            ],
        )
    if keep_context:
        return
    await conn.execute(contexts.delete().filter_by(**key))
    await conn.execute(adjustments.delete().filter_by(**key))
    if data.context is not None:
        meta = data.context
        await conn.execute(
            insert(contexts).values(
                **key,
                period_from=meta.period.start,
                period_to=meta.period.end,
                traffic_collected=meta.traffic_collected,
                campaign_id=meta.campaign_id,
                finalized=meta.finalized,
            )
        )
        if meta.corrections:
            await conn.execute(
                insert(adjustments),
                [
                    dict(
                        **key,
                        position=i,
                        campaign_id=c.campaign_id,
                        kind=c.kind.value,
                        amount_kopecks=kopecks(c.amount),
                    )
                    for i, c in enumerate(meta.corrections)
                ],
            )


class ArticleDailyRepository:
    def __init__(self, database: AsyncDatabase):
        self.database = database

    async def initialize(self) -> None:
        async with self.database.transaction(write=True) as conn:
            await conn.run_sync(schema.create_all)

    async def pending_today(
        self, store: str, day: date, slot_start: datetime
    ) -> tuple[AdvertisingSource, ...]:
        since = slot_start.astimezone(UTC).replace(tzinfo=None)
        async with self.database.transaction() as conn:
            ready = set(
                await conn.scalars(
                    select(loads.c.source).where(
                        loads.c.store_slug == store,
                        loads.c.day == day,
                        loads.c.status == LoadStatus.READY,
                        loads.c.last_applied_at >= since,
                    )
                )
            )
        return tuple(source for source in tables if source not in ready)

    async def pending_history(
        self, store: str, today: date, close_through: date
    ) -> dict[AdvertisingSource, set[date]]:
        pending: dict[AdvertisingSource, set[date]] = {source: set() for source in tables}
        async with self.database.transaction(write=True) as conn:
            make_insert = (
                postgres_insert if conn.dialect.name == DatabaseDialect.POSTGRESQL else sqlite_insert
            )
            seed = today - timedelta(days=OZON_ADVERTISING.period_days)
            await conn.execute(
                make_insert(history).values(store_slug=store, next_day=seed).on_conflict_do_nothing()
            )
            start = (
                await conn.execute(select(history.c.next_day).filter_by(store_slug=store).with_for_update())
            ).scalar_one()
            if start > close_through:
                return pending
            days = {start + timedelta(days=i) for i in range((close_through - start).days + 1)}
            for source in tables:
                pending[source] = days.copy()
            key = and_(*(loads.c[col] == contexts.c[col] for col in ("store_slug", "day", "source")))
            rows = await conn.execute(
                select(
                    loads.c.source,
                    loads.c.day,
                    loads.c.status,
                    contexts.c.finalized,
                    loads.c.error_code,
                    loads.c.last_applied_at,
                )
                .select_from(loads.outerjoin(contexts, key))
                .where(loads.c.store_slug == store, loads.c.day.between(start, close_through))
            )
            for raw_source, day, status, finalized, error, applied in rows:
                source = AdvertisingSource(raw_source)
                if (status == LoadStatus.READY and finalized) or (
                    error == AdvertisingError.HISTORICAL_CAMPAIGN_ABSENT and applied is None
                ):
                    pending[source].discard(day)
            next_day = min(
                (day for missing in pending.values() for day in missing),
                default=close_through + timedelta(days=1),
            )
            if next_day != start:
                await conn.execute(update(history).filter_by(store_slug=store).values(next_day=next_day))
        return pending

    async def record(
        self,
        store: str,
        source: AdvertisingSource,
        day: date,
        version: datetime,
        data: ArticleDay | None = None,
        *,
        error: str | None = None,
    ) -> LoadStatus:
        if not store or version.utcoffset() is None or (data is None) != bool(error):
            raise ValueError("Invalid daily load")
        if data is not None and data.day != day:
            raise ValueError("Daily load date mismatch")
        timestamp = version.astimezone(UTC).replace(tzinfo=None)
        table = tables[source]
        key = {"store_slug": store, "day": day, "source": source.value}
        scope = and_(table.c.store_slug == store, table.c.day == day)
        async with self.database.transaction(write=True) as conn:
            make_insert = (
                postgres_insert if conn.dialect.name == DatabaseDialect.POSTGRESQL else sqlite_insert
            )
            initial = make_insert(loads).values(**key, status=LoadStatus.ERROR, last_attempt_at=timestamp)
            await conn.execute(initial.on_conflict_do_nothing(index_elements=list(key)))
            state = (await conn.execute(select(loads).filter_by(**key).with_for_update())).one()
            if state.last_attempt_at > timestamp:
                return LoadStatus(state.status)
            if state.last_applied_at == timestamp and (
                data is None
                or data.context is None
                or (await conn.execute(select(contexts.c.day).filter_by(**key))).first()
            ):
                return LoadStatus(state.status)
            status = LoadStatus.ERROR
            values: dict[str, object] = {"last_attempt_at": timestamp, "error_code": error}
            if data is not None:
                previous = set((await conn.scalars(select(table.c.article).where(scope))).all())
                if previous.difference(data.articles):
                    status = LoadStatus.REVIEW
                    values["error_code"] = AdvertisingError.PREVIOUS_ARTICLE_MISSING
                else:
                    status = LoadStatus.READY
                    await _replace_day(conn, store, source, data)
                    values.update(
                        last_applied_at=timestamp,
                        source_rows=data.source_rows,
                        unallocated_kopecks=data.unallocated_kopecks,
                    )
            await conn.execute(update(loads).filter_by(**key).values(**values, status=status))
            return status

    async def reconcile(
        self, before: AdvertisingSnapshot, after: AdvertisingSnapshot, days: frozenset[date]
    ) -> bool:
        store, source = before.store_slug, before.source
        if not days or before.model_copy(update={"facts": after.facts}) != after:
            return False
        initial = {item.day: item for item in article_days(before)}
        revised = {item.day: item for item in article_days(after)}
        if not days.issubset(initial) or any(initial[day].context is None for day in days):
            return False
        stamp = before.synced_at.astimezone(UTC).replace(tzinfo=None)
        key = and_(*(loads.c[col] == contexts.c[col] for col in ("store_slug", "day", "source")))
        statement = (
            select(
                loads.c.day,
                loads.c.last_applied_at,
                loads.c.last_attempt_at,
                loads.c.source_rows,
                loads.c.unallocated_kopecks,
                contexts.c.period_from,
                contexts.c.period_to,
                contexts.c.finalized,
                contexts.c.traffic_collected,
                contexts.c.campaign_id,
            )
            .select_from(loads.outerjoin(contexts, key))
            .where(loads.c.store_slug == store, loads.c.source == source, loads.c.day.in_(days))
            .order_by(loads.c.day)
            .with_for_update(of=loads)
        )
        async with self.database.transaction(write=True) as conn:
            states = {row.day: AppliedDay.from_row(row) for row in await conn.execute(statement)}
            pending = []
            for day in sorted(days):
                state = states.get(day)
                previous = await _read_allocation(
                    conn, store, source, day, state.unallocated_kopecks if state else None
                )
                if state is None or state.last_applied_at is None:
                    if previous.rows or previous.details or previous.unallocated_kopecks:
                        return False
                elif state.last_applied_at < stamp:
                    if any(row.article not in revised[day].articles for row in previous.rows):
                        if state.last_attempt_at > stamp:
                            return False
                        await conn.execute(
                            update(loads)
                            .filter_by(store_slug=store, day=day, source=source)
                            .values(
                                status=LoadStatus.REVIEW,
                                last_attempt_at=stamp,
                                error_code=AdvertisingError.PREVIOUS_ARTICLE_MISSING,
                            )
                        )
                        return False
                else:
                    if not state.matches(stamp, initial[day]):
                        return False
                    if previous == DailyAllocation.from_day(source, revised[day]):
                        continue
                    original = DailyAllocation.from_day(source, initial[day])
                    if previous != original and not previous.matches_partial_retry(
                        before, after, original, day
                    ):
                        return False
                pending.append(day)
            for day in pending:
                state = states.get(day)
                value = revised[day]
                same_version = state is not None and state.last_applied_at == stamp
                await _replace_day(conn, store, source, value, keep_context=same_version)
                scope = {"store_slug": store, "day": day, "source": source.value}
                fields: dict[str, object] = {
                    "unallocated_kopecks": value.unallocated_kopecks,
                    "source_rows": value.source_rows,
                    "last_applied_at": stamp,
                }
                if state is None or (not same_version and state.last_attempt_at <= stamp):
                    fields.update(status=LoadStatus.READY, last_attempt_at=stamp, error_code=None)
                if state is None:
                    await conn.execute(insert(loads).values(**scope, **fields))
                else:
                    await conn.execute(update(loads).filter_by(**scope).values(**fields))
        return True

    async def read(self, store: str, period: AdvertisingPeriod, article: str | None = None) -> DailyRead:
        parts = []
        for source, table in tables.items():
            has_traffic = source == AdvertisingSource.CPC
            stmt = select(
                table.c.day,
                literal(source.value),
                table.c.article,
                table.c.spend_kopecks,
                table.c.impressions if has_traffic else cast(null(), BigInteger),
                table.c.clicks if has_traffic else cast(null(), BigInteger),
                table.c.traffic_complete if has_traffic else cast(null(), Boolean),
                cast(null(), String),
                cast(null(), DateTime),
                cast(null(), BigInteger),
            ).where(table.c.store_slug == store, table.c.day.between(period.start, period.end))
            if article is not None:
                stmt = stmt.where(table.c.article == article)
            parts.append(stmt)
        coverage_query = select(
            loads.c.day,
            loads.c.source,
            null(),
            null(),
            null(),
            null(),
            null(),
            loads.c.status,
            loads.c.last_applied_at,
            loads.c.unallocated_kopecks,
        ).where(loads.c.store_slug == store, loads.c.day.between(period.start, period.end))
        async with self.database.transaction() as conn:
            records = await conn.execute(union_all(*parts, coverage_query))
            rows = []
            coverage = []
            for day, source, item, spend, views, clicks, complete, status, applied, unallocated in records:
                if item is None:
                    coverage.append(
                        DayCoverage(
                            day=day,
                            source=AdvertisingSource(source),
                            status=LoadStatus(status),
                            last_applied_at=applied,
                            unallocated_kopecks=unallocated,
                        )
                    )
                else:
                    rows.append(
                        ArticleRow(
                            day=day,
                            source=AdvertisingSource(source),
                            article=item,
                            spend_kopecks=spend,
                            impressions=views,
                            clicks=clicks,
                            traffic_complete=complete,
                        )
                    )
            return DailyRead(rows=tuple(rows), coverage=tuple(coverage))


@asynccontextmanager
async def open_article_repository(path: Path) -> AsyncIterator[ArticleDailyRepository]:
    path.parent.mkdir(parents=True, exist_ok=True)
    database = AsyncDatabase(url="", path=path)
    try:
        repository = ArticleDailyRepository(database)
        await repository.initialize()
        yield repository
    finally:
        await database.close()
