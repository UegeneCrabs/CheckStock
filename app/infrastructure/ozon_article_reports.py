from collections import defaultdict
from collections.abc import Awaitable, Callable, Sequence
from contextlib import AsyncExitStack
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from time import perf_counter

import aiosqlite
from anyio import Path as AsyncPath

from app.core.constants import (
    OZON_ADVERTISING,
    AdvertisingAllocation,
    AdvertisingDailyLoadState,
    AdvertisingError,
    AdvertisingKind,
    AdvertisingSource,
    AdvertisingState,
)
from app.core.request_profile import current_profile
from app.dto.ozon_advertising import (
    AdvertisingCorrection,
    AdvertisingFact,
    AdvertisingPeriod,
    AdvertisingSnapshot,
    AdvertisingSourceStatus,
    PerformanceCampaign,
)
from app.dto.ozon_advertising import (
    AdvertisingReportVersion as ReportVersion,
)
from app.infrastructure.async_advertising_repository import AsyncAdvertisingRepository
from app.infrastructure.async_database import AsyncDatabase
from app.ozon.advertising_article_days import ARTICLE_SOURCES


@dataclass(frozen=True, slots=True)
class ArticleReports:
    statuses: tuple[AdvertisingSourceStatus, ...] = ()
    covered: tuple[ReportVersion, ...] = ()


async def article_advertising_history(
    database: AsyncDatabase,
    path: Path | None,
    stores: tuple[str, ...],
    period: AdvertisingPeriod,
    article: str,
) -> tuple[AdvertisingSourceStatus, ...]:
    daily = await read_article_reports(path, stores, period, article) if path else ArticleReports()
    legacy = await AsyncAdvertisingRepository(database).overlapping(stores, period, covered=daily.covered)
    return (*legacy, *daily.statuses)


def utc_stamp(value: str) -> datetime:
    return datetime.fromisoformat(value).replace(tzinfo=UTC)


async def sidecar_query[T](execute: Callable[..., Awaitable[T]], sql: str, params: Sequence[str] = ()) -> T:
    profile = current_profile.get()
    if profile is None or profile.closed:
        return await execute(sql, params)
    start = perf_counter()
    failed = True
    try:
        result = await execute(sql, params)
        failed = False
        return result
    finally:
        profile.record_sql(sql, params, perf_counter() - start, failed=failed, source="sidecar")


async def read_article_reports(
    path: Path, stores: tuple[str, ...], period: AdvertisingPeriod, article: str
) -> ArticleReports:
    if not stores or not await AsyncPath(path).is_file():
        return ArticleReports()
    markers = ",".join("?" for _ in stores)
    scope = f"store_slug IN ({markers}) AND day BETWEEN ? AND ?"
    params = (*stores, period.start.isoformat(), period.end.isoformat())
    async with AsyncExitStack() as stack:
        try:
            conn = await stack.enter_async_context(
                aiosqlite.connect(path.absolute().as_uri() + "?mode=ro", uri=True)
            )
        except aiosqlite.OperationalError:
            if not await AsyncPath(path).is_file():
                return ArticleReports()
            raise
        await sidecar_query(conn.execute, "BEGIN")
        if not await sidecar_query(
            conn.execute_fetchall,
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ozon_advertising_article_day_exceptions'",
        ):
            return ArticleReports()
        metadata = await sidecar_query(
            conn.execute_fetchall,
            f"""
            SELECT store_slug,day,source,status,last_attempt_at,last_applied_at,error_code,
                   period_from,period_to,traffic_collected,campaign_id,finalized
            FROM ozon_advertising_daily_loads LEFT JOIN ozon_advertising_article_day_context USING(store_slug,day,source)
            WHERE {scope} AND (period_from IS NOT NULL OR last_applied_at IS NULL)""",
            params,
        )
        if not metadata:
            return ArticleReports()
        stores_with_data = tuple(sorted({row[0] for row in metadata}))
        parts = [
            f"""SELECT store_slug,day,source,article,amount_kopecks,impressions,clicks,raw_type,allocation
            FROM ozon_advertising_article_day_exceptions WHERE {scope}"""
            + (" AND (article=? OR article IS NULL)" if article else ""),
        ]
        fact_params = list((*params, article) if article else params)
        where_stores = ",".join("?" for _ in stores_with_data)
        for source, table in (
            (AdvertisingSource.CPC, "ozon_cpc_article_daily"),
            (AdvertisingSource.ALL_PRODUCTS, "ozon_cpo_all_article_daily"),
        ):
            counters = "impressions, clicks" if source == AdvertisingSource.CPC else "NULL, NULL"
            parts.append(
                f"SELECT store_slug,day,?,article,spend_kopecks,{counters},NULL,NULL "
                f"FROM {table} WHERE store_slug IN ({where_stores}) AND day BETWEEN ? AND ?"
                + (" AND article=?" if article else "")
            )
            fact_params.extend(
                (source.value, *stores_with_data, period.start.isoformat(), period.end.isoformat())
            )
            if article:
                fact_params.append(article)
        rows = await sidecar_query(conn.execute_fetchall, " UNION ALL ".join(parts), fact_params)
        corrections = await sidecar_query(
            conn.execute_fetchall,
            f"""
            SELECT store_slug,day,source,campaign_id,kind,amount_kopecks FROM ozon_advertising_article_day_adjustments
            WHERE {scope} ORDER BY store_slug,day,source,position""",
            params,
        )
    if (profile := current_profile.get()) is not None and not profile.closed:
        profile.cache_metrics.update(
            advertising_sidecar_rows=len(rows) + len(metadata) + len(corrections),
            advertising_sidecar_facts=len(rows),
            advertising_sidecar_statuses=len(metadata),
        )
    facts: dict[tuple[str, str, str], list[AdvertisingFact]] = defaultdict(list)
    adjustments: dict[tuple[str, str, str], list[AdvertisingCorrection]] = defaultdict(list)
    money = Decimal(OZON_ADVERTISING.money_quantum)
    replaced = {
        (store, day, source, item)
        for store, day, source, item, _, _, _, _, allocation in rows
        if allocation is not None
    }
    for store, day, raw_source, item, cents, views, clicks, raw, allocation in rows:
        if allocation is None and (store, day, raw_source, item) in replaced:
            continue
        source = AdvertisingSource(raw_source)
        facts[store, day, source].append(
            AdvertisingFact(
                day=date.fromisoformat(day),
                kind=ARTICLE_SOURCES[source],
                article=item,
                amount=cents * money,
                impressions=views,
                clicks=clicks,
                allocation=AdvertisingAllocation(allocation)
                if allocation is not None
                else AdvertisingAllocation.DIRECT,
                raw_type=raw
                if raw is not None
                else (
                    OZON_ADVERTISING.sku_type
                    if source == AdvertisingSource.CPC
                    else OZON_ADVERTISING.all_type
                ),
            )
        )
    for store, day, source, campaign, kind, cents in corrections:
        adjustments[store, day, source].append(
            AdvertisingCorrection(campaign_id=campaign, kind=AdvertisingKind(kind), amount=cents * money)
        )
    reports = []
    coverage: dict[ReportVersion, int] = defaultdict(int)
    for (
        store,
        day,
        raw_source,
        status,
        attempt,
        applied,
        error,
        start,
        end,
        traffic,
        campaign,
        finalized,
    ) in metadata:
        source = AdvertisingSource(raw_source)
        day_period = AdvertisingPeriod(start=date.fromisoformat(day), end=date.fromisoformat(day))
        if applied is None:
            reports.append(
                AdvertisingSourceStatus(
                    store_slug=store,
                    source=source,
                    period=day_period,
                    state=AdvertisingState.MISSING
                    if error
                    in (AdvertisingError.CAMPAIGN_NOT_FOUND, AdvertisingError.HISTORICAL_CAMPAIGN_ABSENT)
                    else AdvertisingState.ERROR,
                    attempted_at=utc_stamp(attempt),
                    error=error,
                    historical_campaign_absent=error == AdvertisingError.HISTORICAL_CAMPAIGN_ABSENT,
                )
            )
            continue
        version = ReportVersion(
            store,
            source,
            AdvertisingPeriod(start=date.fromisoformat(start), end=date.fromisoformat(end)),
            utc_stamp(applied),
        )
        coverage[version] += 1
        snapshot = AdvertisingSnapshot(
            store_slug=store,
            source=source,
            period=version.period,
            facts=tuple(facts[store, day, source]),
            corrections=tuple(adjustments[store, day, source]),
            campaigns=(
                PerformanceCampaign(
                    id=campaign,
                    advObjectType=OZON_ADVERTISING.sku_type,
                    payment_type=OZON_ADVERTISING.cpc_payment,
                ),
            )
            if campaign
            else (),
            traffic_collected=bool(traffic),
            finalized=bool(finalized),
            synced_at=version.synced_at,
        )
        reports.append(
            AdvertisingSourceStatus(
                store_slug=store,
                source=source,
                period=day_period,
                state=AdvertisingState.READY
                if status == AdvertisingDailyLoadState.READY
                else AdvertisingState.ERROR,
                attempted_at=utc_stamp(attempt),
                error=error,
                snapshot=snapshot,
            )
        )
    covered = tuple(
        key
        for key, n in coverage.items()
        if n == (min(key.period.end, period.end) - max(key.period.start, period.start)).days + 1
    )
    if (profile := current_profile.get()) is not None and not profile.closed:
        profile.cache_metrics["advertising_covered_versions"] = len(covered)
    return ArticleReports(tuple(reports), covered)
