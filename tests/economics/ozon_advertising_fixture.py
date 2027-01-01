from contextlib import contextmanager
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import httpx
from sqlalchemy import select

from app.core.constants import OZON_ADVERTISING, OZON_API, AdvertisingKind, AdvertisingSource
from app.dto.orders import OzonArticleIndex, OzonCatalogArticle, OzonCredentials
from app.dto.ozon_advertising import AdvertisingPeriod
from app.dto.ozon_limits import PerformanceIdentity, PerformanceReservation
from app.economics import ozon_advertising_breakdown as breakdown
from app.infrastructure.async_advertising_repository import AsyncAdvertisingRepository
from app.infrastructure.ozon_article_daily_repository import history
from app.ozon.advertising_article_days import ARTICLE_SOURCES, article_days
from app.ozon.advertising_normalizer import kind_source, source_days
from tests.economics.ozon_margin_fixture import NOW, D, T, fact, reports

DAY = AdvertisingPeriod(start=D, end=D)
PREVIOUS = D - timedelta(days=1)


def candidate(kind=AdvertisingKind.CPC, amount="59.94", *, day=D, sku="9001", **changes):
    return fact(day, kind, amount, None, sku).model_copy(update=changes)


def index(*pairs):
    return OzonArticleIndex(
        items=tuple(OzonCatalogArticle(sku=sku, article=article) for sku, article in pairs)
    )


def snapshot(source, day=D, store="trusthome", extra=()):
    status = next(item for item in reports(day, store, extra=()) if item.source == source)
    facts = tuple(
        f.model_copy(update={"raw_type": "SKU" if source == AdvertisingSource.CPC else "ALL_SKU_PROMO"})
        if source in ARTICLE_SOURCES
        else f
        for f in (*status.snapshot.facts, *extra)
    )
    return status.snapshot.model_copy(update={"facts": facts})


class AdvertisingFixture:
    def __init__(self, db, daily, store="trusthome"):
        self.db = db
        self.daily = daily
        self.store = store
        self.reports = AsyncAdvertisingRepository(db)
        self.catalog = AsyncMock(return_value=index(("1001", "A"), ("9001", "A"), ("9002", "B")))
        self.seller = httpx.Response(200, json={"items": []})
        self.lookups = []
        self.performance = []
        self.responses = {}
        limits = AsyncMock()
        limits.report = MagicMock()
        limits.reserve_performance.side_effect = lambda request: PerformanceReservation(
            id=uuid4().hex, export_units=request.export_units
        )
        self.resources = SimpleNamespace(
            database=db,
            advertising=self.reports,
            catalog=SimpleNamespace(get_ozon_articles=self.catalog),
            http=self,
            ozon_limits=limits,
        )

    async def request(self, method, url, *, json, **kwargs):
        if url == OZON_API.base_url + OZON_API.product_info_path:
            self.lookups.append(json["sku"])
            return self.seller
        path = url.removeprefix(OZON_ADVERTISING.base_url)
        self.performance.append(path)
        return httpx.Response(200, json=self.responses.get(path, {}))

    async def save(self, data, *, sidecar=True):
        await self.reports.save(data)
        if sidecar and self.daily is not None and data.source in ARTICLE_SOURCES:
            for day in article_days(data):
                await self.daily.record(self.store, data.source, day.day, data.synced_at, day)

    async def seed(self, *extra, skip=(), today=True, cursor=True):
        if not extra:
            extra = (candidate(),)
        for offset in range(7, -1 if today else 0, -1):
            day = T - timedelta(days=offset)
            for source in AdvertisingSource:
                if (day, source) in skip:
                    continue
                rows = tuple(f for f in extra if f.day == day and kind_source(f.kind) == source)
                data = snapshot(source, day, self.store, rows)
                if day not in (PREVIOUS, D):
                    data = data.model_copy(update={"facts": rows})
                await self.save(data)
        if self.daily is not None and cursor:
            await self.daily.pending_history(self.store, T, T - timedelta(days=1))

    async def statuses(self, period=DAY):
        return await self.reports.overlapping((self.store,), period)

    async def read(self, source=AdvertisingSource.CPC, day=D):
        period = AdvertisingPeriod(start=day, end=day)
        days = source_days(period, await self.statuses(period))
        return next(item for item in days if item.source == source)

    async def cursor(self):
        async with self.daily.database.transaction() as conn:
            return await conn.scalar(select(history.c.next_day).filter_by(store_slug=self.store))

    @contextmanager
    def environment(self, at=NOW, *, today_only=False):
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return at.astimezone(tz)

        with (
            patch.object(breakdown, "datetime", Clock),
            patch("app.ozon.advertising_normalizer.datetime", Clock),
            patch("app.ozon.async_performance.datetime", Clock),
            patch.object(
                breakdown, "settings", SimpleNamespace(ozon_advertising_articles_today_only=today_only)
            ),
            patch.object(breakdown.tokens, "has_performance_credentials", return_value=True),
            patch.object(breakdown.tokens, "get_performance_credentials", return_value=("test", "test")),
            patch.object(breakdown.tokens, "has_credentials", return_value=True),
            patch.object(
                breakdown.tokens, "get_order_credentials", return_value=OzonCredentials("test", "test")
            ),
            patch.object(
                breakdown,
                "performance_identity",
                side_effect=lambda store, _: PerformanceIdentity(
                    store_slug=store,
                    account_scope=store,
                    organization_scope=store,
                ),
            ),
        ):
            yield

    async def run(self):
        return await breakdown.sync_store(self.store, self.resources, None, intraday=True, daily=self.daily)

    async def sync(self, at=NOW, *, today_only=False):
        with self.environment(at, today_only=today_only):
            return await self.run()
