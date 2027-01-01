from dataclasses import dataclass
from datetime import date, timedelta
from functools import partial

from pydantic import ValidationError

from app.core.constants import (
    OZON_ADVERTISING,
    AdvertisingDailyLoadState,
    AdvertisingError,
    AdvertisingSource,
    AdvertisingState,
    HTTPMethod,
)
from app.dto.ozon_advertising import (
    AdvertisingImport,
    AdvertisingPeriod,
    AdvertisingSnapshot,
    AdvertisingSourceStatus,
    AllProductsOrdersReport,
    PerformanceReportRequest,
)
from app.economics.ozon_advertising_articles import AdvertisingArticleResolver
from app.infrastructure.async_advertising_repository import AsyncAdvertisingRepository
from app.infrastructure.ozon_article_daily_repository import ArticleDailyRepository
from app.ozon.advertising_article_days import ARTICLE_SOURCES, article_days, attach_report_articles
from app.ozon.advertising_normalizer import kind_source, needs_article, period_days, source_days
from app.ozon.async_performance import request_key


async def saved_articles(
    reports: AsyncAdvertisingRepository, snapshot: AdvertisingSnapshot
) -> AdvertisingSnapshot:
    if snapshot.source != AdvertisingSource.ALL_PRODUCTS or not any(
        not fact.article and fact.advertised_sku and fact.advertised_sku == fact.purchased_sku
        for fact in snapshot.facts
    ):
        return snapshot
    request = PerformanceReportRequest(
        method=HTTPMethod.GET,
        path=OZON_ADVERTISING.all_products_path,
        period=snapshot.period,
        refresh_slot=snapshot.refresh_slot,
    )
    raw = await reports.response(snapshot.store_slug, request_key(request))
    if raw is None:
        return snapshot
    try:
        report = AllProductsOrdersReport.model_validate_json(raw)
    except ValidationError:
        return snapshot
    return attach_report_articles(snapshot, report)


@dataclass(frozen=True, slots=True, kw_only=True)
class ArticleRetry:
    snapshot: AdvertisingSnapshot
    positions: tuple[int, ...]

    async def reconcile(
        self,
        resolver: AdvertisingArticleResolver,
        reports: AsyncAdvertisingRepository,
        daily: ArticleDailyRepository | None,
    ) -> bool:
        before = self.snapshot
        requested = tuple(before.facts[position] for position in self.positions)
        mapped = await resolver.attach(before.model_copy(update={"facts": requested}))
        fallback = (
            await saved_articles(reports, before) if any(not row.article for row in mapped.facts) else before
        )
        facts = list(before.facts)
        changed: set[date] = set()
        for position, row in zip(self.positions, mapped.facts, strict=True):
            replacement = row if row.article else fallback.facts[position]
            if replacement.article:
                facts[position] = replacement
                changed.add(replacement.day)
        if not changed:
            return True

        async def apply(current: AdvertisingSnapshot, days: frozenset[date]) -> AdvertisingSnapshot | None:
            rows = tuple(facts[i] if row.day in days else row for i, row in enumerate(current.facts))
            after = current.model_copy(update={"facts": rows})
            apply_daily = (
                partial(daily.reconcile, current, after, days)
                if daily is not None and current.source in ARTICLE_SOURCES
                else None
            )
            if await reports.reconcile(current, after, days, apply_daily=apply_daily):
                return after
            return None

        if await apply(before, frozenset(changed)) is not None:
            return True
        if len(changed) == 1:
            return False
        complete = True
        for day in sorted(changed):
            updated = await apply(before, frozenset({day}))
            if updated is None:
                complete = False
            else:
                before = updated
        return complete


def article_retries(
    statuses: tuple[AdvertisingSourceStatus, ...],
    period: AdvertisingPeriod,
    today: date,
    close_through: date,
    slot: str,
) -> tuple[ArticleRetry, ...]:
    versions = {
        (item.source, item.day, snapshot.period, snapshot.synced_at)
        for item in source_days(period, statuses)
        if (snapshot := item.snapshot) is not None
        and (
            (item.day <= close_through and snapshot.finalized)
            or (item.day == today and snapshot.refresh_slot == slot)
        )
    }
    retries = []
    for status in statuses:
        snapshot = status.snapshot
        if snapshot is None:
            continue
        positions = tuple(
            position
            for position, row in enumerate(snapshot.facts)
            if needs_article(row)
            and row.kind not in snapshot.unavailable_kinds
            and (kind_source(row.kind), row.day, snapshot.period, snapshot.synced_at) in versions
        )
        if positions:
            retries.append(ArticleRetry(snapshot=snapshot, positions=positions))
    return tuple(retries)


class ArticleDailyImport:
    def __init__(
        self,
        repository: ArticleDailyRepository,
        reports: AsyncAdvertisingRepository,
        store: str,
        today: date,
        pending: dict[AdvertisingSource, set[date]],
    ) -> None:
        self.repository = repository
        self.reports = reports
        self.store = store
        self.today = today
        self.pending = pending
        for days in self.pending.values():
            days.add(today)

    async def older_statuses(self, before: date) -> tuple[AdvertisingSourceStatus, ...]:
        found: list[AdvertisingSourceStatus] = []
        for source, dates in self.pending.items():
            for item in self.windows(source, {day for day in dates if day < before}):
                found.extend(await self.reports.overlapping((self.store,), item.period, source=source))
        return tuple(found)

    async def save(self, snapshot: AdvertisingSnapshot, days: set[date]) -> bool:
        if not days:
            return True
        snapshot = await saved_articles(self.reports, snapshot)
        success = True
        try:
            by_day = article_days(snapshot)
        except ValueError:
            for day_key in days:
                await self.repository.record(
                    self.store,
                    snapshot.source,
                    day_key,
                    snapshot.synced_at,
                    error=AdvertisingError.INVALID_RESPONSE,
                )
            return False
        for day in by_day:
            if day.day in days:
                status = await self.repository.record(
                    self.store, snapshot.source, day.day, snapshot.synced_at, day
                )
                success &= status == AdvertisingDailyLoadState.READY
                self.pending[snapshot.source].discard(day.day)
        return success

    def needed(self, source: AdvertisingSource, period: AdvertisingPeriod) -> set[date]:
        return self.pending.get(source, set()).intersection(period_days(period))

    async def restore(
        self,
        statuses: tuple[AdvertisingSourceStatus, ...],
        scheduled: tuple[AdvertisingImport, ...],
        slot: str,
    ) -> bool:
        reserved = {source: set[date]() for source in self.pending}
        for item in scheduled:
            if item.source in reserved:
                reserved[item.source].update(period_days(item.period))
        success = True
        for state in sorted(statuses, key=lambda s: s.attempted_at, reverse=True):
            snapshot = state.snapshot
            if state.source not in reserved or state.state != AdvertisingState.READY or snapshot is None:
                continue
            days = self.needed(state.source, snapshot.period) - reserved[state.source]
            if not snapshot.finalized:
                days &= {self.today} if snapshot.refresh_slot == slot else set()
            else:
                days.discard(self.today)
            if state.source == AdvertisingSource.CPC and not snapshot.traffic_collected:
                continue
            success &= await self.save(snapshot, days)
        return success

    def windows(self, source: AdvertisingSource, days: set[date]) -> tuple[AdvertisingImport, ...]:
        windows = []
        missing = days.copy()
        yesterday = self.today - timedelta(days=1)
        while missing:
            start = end = min(missing)
            missing.remove(start)
            while (
                end + timedelta(days=1) in missing
                and (end - start).days + 1 < OZON_ADVERTISING.period_days
                and end + timedelta(days=1) < yesterday
            ):
                end += timedelta(days=1)
                missing.remove(end)
            windows.append(AdvertisingImport(source=source, period=AdvertisingPeriod(start=start, end=end)))
        return tuple(windows)

    def unfinished_imports(self, scheduled: tuple[AdvertisingImport, ...]) -> tuple[AdvertisingImport, ...]:
        result = []
        for item in scheduled:
            if item.source not in self.pending:
                result.append(item)
            else:
                result.extend(self.windows(item.source, self.needed(item.source, item.period)))
        return tuple(result)

    def extra_imports(self, scheduled: tuple[AdvertisingImport, ...]) -> tuple[AdvertisingImport, ...]:
        extra: list[AdvertisingImport] = []
        for source, pending in self.pending.items():
            missing = pending.copy()
            for item in scheduled:
                if item.source == source:
                    missing.difference_update(period_days(item.period))
            extra.extend(self.windows(source, missing))
        return tuple(extra)
