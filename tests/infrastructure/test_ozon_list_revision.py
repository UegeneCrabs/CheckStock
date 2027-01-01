import asyncio
import json
import unittest
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import aiosqlite
from sqlalchemy import select

from app.core.constants import OZON_LOGISTICS
from app.dto.ozon_advertising import AdvertisingSpendDay
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.orm import MarketplaceStockDailyHistoryRecord, OrmBase
from app.infrastructure.ozon_article_daily_repository import open_article_repository
from app.infrastructure.ozon_calendar_repository import OzonCalendarRepository, records_table
from app.infrastructure.ozon_list_cache import ListKey
from app.infrastructure.ozon_list_revision import OzonListRevisionReader
from app.infrastructure.ozon_margin_orm import OzonMarginDailyRecord
from app.infrastructure.ozon_table_publications import OzonTablePublications
from tests.economics.ozon_advertising_fixture import DAY, AdvertisingFixture
from tests.economics.ozon_margin_fixture import D, S, saved
from tests.web.ozon_margin_api import XLSX, E, P, margin_api
from tests.web.ozon_stock_fixture import temporary_postgres
from tests.web.test_ozon_margin_api import cpc, rows_by_article, workbook_rows


def previous_scope(key):
    selection = key.selection.model_dump(mode="json")
    selection["stores"] = sorted(set(key.selection.stores))
    scope = [
        key.namespace,
        OZON_LOGISTICS.formula_version,
        key.access,
        selection,
        key.custom,
        key.today.isoformat(),
        key.gzip_level,
    ]
    return sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()


class MarginReadingTests(unittest.IsolatedAsyncioTestCase):
    async def prepare(self, *, postgres=False, daily=False):
        asyncio.get_running_loop().set_debug(False)
        folder = Path(self.enterContext(TemporaryDirectory()))
        url = self.enterContext(temporary_postgres()) if postgres else ""
        if postgres and not url:
            self.skipTest("Нужна изолированная CHECKSTOCK_TEST_OZON_STOCK_POSTGRES_URL")
        self.db = AsyncDatabase(url=url, path=folder / "main.db")
        self.addAsyncCleanup(self.db.close)
        self.path = folder / "days.db" if daily else None
        sidecar = await self.enterAsyncContext(open_article_repository(self.path)) if daily else None
        self.revision = OzonListRevisionReader(self.db, None, advertising_daily=self.path)
        async with self.db.transaction(write=True) as conn:
            await conn.run_sync(OrmBase.metadata.create_all)
            for article in ("A", "B"):
                item = saved(article)
                await conn.execute(
                    table_for(OzonMarginDailyRecord)
                    .insert()
                    .values(
                        store_slug=S,
                        article=article,
                        day=str(D),
                        observed_at=item.observed_at.isoformat(),
                        payload=item.model_dump_json(exclude_none=True),
                    )
                )
                await OzonCalendarRepository.observe(conn, item)
                await conn.execute(
                    table_for(MarketplaceStockDailyHistoryRecord)
                    .insert()
                    .values(
                        store_slug=S,
                        marketplace="OZON",
                        article=article,
                        scheme="fbo",
                        day=str(D),
                        quantity=1,
                        captured_at=item.observed_at.isoformat(),
                    )
                )
        self.fx = AdvertisingFixture(self.db, sidecar, store=S)
        await self.fx.seed()
        self.original = await self.inputs()
        self.received = (await self.fx.read()).snapshot.synced_at

    async def inputs(self):
        async with self.db.transaction() as conn:
            snapshots = (await conn.execute(select(table_for(OzonMarginDailyRecord)))).all()
            journal = (await conn.execute(select(records_table()))).all()
            return sorted(snapshots), sorted(journal)

    def server(self):
        return margin_api(database=self.db, daily_path=self.path)

    async def read(self, api, *, assigned):
        profit = 4487.18 if assigned else 4547.12
        spend = 3012.82 if assigned else 2952.88
        total = 9940.06 if assigned else 10000
        for path in (E, E + "/products", E + "/metrics"):
            response = await api.get(path)
            self.assertEqual(response.status_code, 200, response.text[:300])
            data = response.json()
            rows = rows_by_article(data["products"])
            self.assertEqual(rows["A"]["economics_7d"]["margin"], profit, path)
            self.assertEqual(rows["B"]["economics_7d"]["margin"], 5452.88)
            if path == E:
                report_version = response.headers["X-Ozon-Report-Version"]
                day = rows["A"]["economics_7d"]["daily"][0]
                self.assertEqual(float(day["advertising_spend"]), spend)
                self.assertEqual(
                    float(cpc(data["advertising_unallocated"][0]["unallocated"])["amount"]),
                    0 if assigned else 59.94,
                )
        card = await api.client.get(
            E,
            params={"store": S, "article": "A", "date_from": D, "date_to": D},
            headers={"X-Ozon-Report-Version": report_version},
        )
        self.assertEqual(card.status_code, 200)
        self.assertEqual(card.json()["product"]["economics_7d"]["margin"], profit)
        chart = await api.get(E + "/history", article="A", days=7)
        self.assertEqual(chart.status_code, 200, chart.text[:300])
        point = next(day for day in chart.json()["days"] if day["date"] == str(D))
        self.assertEqual(float(point["margin_rub"]), profit)
        self.assertEqual(float(point["margin_percent"]), 37.39 if assigned else 37.89)
        report = await api.get(P, daily_details=True)
        self.assertEqual(report.status_code, 200, report.text[:300])
        self.assertEqual(report.json()["totals"]["margin"], total)
        self.assertEqual((await api.get(P, article="B")).json()["totals"]["margin"], 5452.88)
        details = await api.agent("ozon-profit-details")
        self.assertEqual(details["context"]["website_totals"]["margin"], total)
        export = await api.get(XLSX, daily_details=True)
        self.assertEqual(export.status_code, 200)
        sheets = workbook_rows(export.content)
        self.assertEqual(sheets["Юниточная прибыль Ozon"][0]["Прибыль периода, ₽"], total)
        self.assertEqual(await self.inputs(), self.original)

    async def transfer(self):
        before = await self.revision()
        async with self.server() as api:
            await self.read(api, assigned=False)
            await self.fx.sync()
            source = await self.fx.read()
            self.assertEqual(source.snapshot.synced_at, self.received)
            self.assertEqual(
                sum(f.amount for f in source.snapshot.facts if f.article == "A"), Decimal("1259.94")
            )
            self.assertNotEqual(before.stores, (await self.revision()).stores)
            await api.resources.ozon_list_cache._refresh_reports()
            await self.read(api, assigned=True)
        async with self.server() as api:
            await self.read(api, assigned=True)

    # Тест-кейс: SQLite без дневного файла.
    # allureid: 6a486781-490d-4bb8-8f59-635734b0a070
    async def test_sqlite(self):
        """Тест-кейс: SQLite без дневного файла.
        Ожидается смена итога с 10 000 на 9 940,06 ₽ без перезаписи истории и генерации отчёта.
        """
        # Given
        await self.prepare(postgres=False, daily=False)
        # When
        await self.transfer()
        # Then
        self.assertEqual(await self.inputs(), self.original)
        self.assertFalse(self.fx.performance)

    # Тест-кейс: SQLite с дневной SQLite.
    # allureid: ae6daff3-0a54-404c-9663-6e5d364a363c
    async def test_sqlite_daily(self):
        """Тест-кейс: SQLite с дневной SQLite.
        Ожидается смена итога с 10 000 на 9 940,06 ₽ без перезаписи истории и генерации отчёта.
        """
        # Given
        await self.prepare(postgres=False, daily=True)
        # When
        await self.transfer()
        # Then
        self.assertEqual(await self.inputs(), self.original)
        self.assertFalse(self.fx.performance)

    # Тест-кейс: PostgreSQL без дневного файла.
    # allureid: 58c29e6d-1d20-4669-896f-78ec36f58816
    async def test_postgres(self):
        """Тест-кейс: PostgreSQL без дневного файла.
        Ожидается смена итога с 10 000 на 9 940,06 ₽ без перезаписи истории и генерации отчёта.
        """
        # Given
        await self.prepare(postgres=True, daily=False)
        # When
        await self.transfer()
        # Then
        self.assertEqual(await self.inputs(), self.original)
        self.assertFalse(self.fx.performance)

    # Тест-кейс: PostgreSQL с дневной SQLite.
    # allureid: 18d8f90e-9b97-4007-aee8-1ddd525f5091
    async def test_postgres_daily(self):
        """Тест-кейс: PostgreSQL с дневной SQLite.
        Ожидается смена итога с 10 000 на 9 940,06 ₽ без перезаписи истории и генерации отчёта.
        """
        # Given
        await self.prepare(postgres=True, daily=True)
        # When
        await self.transfer()
        # Then
        self.assertEqual(await self.inputs(), self.original)
        self.assertFalse(self.fx.performance)

    # Тест-кейс: GET при доступной связи.
    # allureid: 22c98237-229a-446d-a849-81f14dc80152
    async def test_read_only(self):
        """Тест-кейс: GET при доступной связи.
        Ожидается повторное чтение без привязки и изменений источников.
        """
        # Given
        await self.prepare(daily=True)
        before = await self.fx.statuses(), await self.fx.cursor(), await self.fx.daily.read(S, DAY)
        # When
        async with self.server() as api:
            await self.read(api, assigned=False)
            await self.read(api, assigned=False)
        # Then
        self.assertEqual(
            (await self.fx.statuses(), await self.fx.cursor(), await self.fx.daily.read(S, DAY)), before
        )
        self.assertFalse(self.fx.lookups or self.fx.performance)
        self.fx.catalog.assert_not_awaited()

    # Тест-кейс: Обновление через WAL.
    # allureid: c0b1c6fe-3c0a-487e-806f-2bfff83ec67b
    async def test_wal(self):
        """Тест-кейс: Обновление через WAL.
        Ожидается смена ревизий при записи в WAL до контрольной точки.
        """
        # Given
        await self.prepare(daily=True)
        writer = await self.enterAsyncContext(aiosqlite.connect(self.path))
        await writer.execute_fetchall("PRAGMA journal_mode=WAL")
        await writer.execute_fetchall("PRAGMA wal_autocheckpoint=0")
        await writer.execute_fetchall("PRAGMA wal_checkpoint(TRUNCATE)")
        before = await self.revision()
        # When
        async with self.server() as api:
            await self.read(api, assigned=False)
            await self.fx.sync()
            after = await self.revision()
            await api.resources.ozon_list_cache._refresh_reports()
            await self.read(api, assigned=True)
            await writer.execute_fetchall("PRAGMA wal_checkpoint(TRUNCATE)")
            await api.resources.ozon_list_cache._refresh_reports()
            await self.read(api, assigned=True)
        # Then
        self.assertEqual(before.advertising.daily, after.advertising.daily)
        self.assertNotEqual(before.advertising.wal, after.advertising.wal)
        self.assertNotEqual(before.stores, after.stores)

    # Тест-кейс: Старая публикация до смены правила.
    # allureid: 9c476a5e-ddb5-4c23-a5e7-342b562eff92
    async def test_old_publications(self):
        """Тест-кейс: Старая публикация до смены правила.
        Ожидается отказ от старой публикации без изменения входов или очистки БД.
        """
        # Given
        await self.prepare()
        publications = OzonTablePublications(self.db)
        paths = (E, E + "/metrics")
        versions = {}
        with (
            patch.object(ListKey, "publication_scope", previous_scope),
            patch.object(
                AdvertisingSpendDay,
                "margin_spend",
                property(lambda day: day.amount if day.complete else None),
                create=True,
            ),
        ):
            async with margin_api(cache_enabled=True) as api:
                api.resources.ozon_list_cache.publications = publications
                for path in paths:
                    response = await api.get(path)
                    self.assertEqual(response.status_code, 200)
                    self.assertIsNone(response.json()["products"][0]["economics_7d"]["margin"])
                    versions[path] = response.headers["X-Ozon-Report-Version"]
        # When
        for _ in range(2):
            async with margin_api(cache_enabled=True) as api:
                api.resources.ozon_list_cache.publications = publications
                for path in paths:
                    api.client.headers["X-Ozon-Report-Version"] = versions[path]
                    response = await api.get(path)
                    self.assertEqual(response.status_code, 200)
                    self.assertNotEqual(response.headers["X-Ozon-Report-Version"], versions[path])
                    item = rows_by_article(response.json()["products"])["A"]
                    self.assertEqual(item["current_economics"]["margin"], 1515.71)
                    self.assertEqual(item["economics_7d"]["margin"], 4547.12)
        # Then
        self.assertEqual(await self.inputs(), self.original)
