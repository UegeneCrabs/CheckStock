import asyncio
import io
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from httpx import ASGITransport, AsyncClient
from openpyxl import load_workbook
from sqlalchemy import insert, select

from app.application.ozon_reports import OzonReportsService
from app.config import settings
from app.core.constants import (
    JOBS,
    OZON_ADVERTISING,
    OZON_NEW_PRODUCT_LOGISTICS,
    OZON_REPORTS,
    AdvertisingAllocation,
    AdvertisingKind,
    AdvertisingSource,
    AdvertisingState,
    Marketplace,
    OzonStorageState,
)
from app.dto.ozon_advertising import (
    AdvertisingCorrection,
    AdvertisingFact,
    AdvertisingPeriod,
    AdvertisingSnapshot,
    AdvertisingSourceStatus,
)
from app.dto.ozon_cabinet import OzonCabinetSave, OzonCabinetUpdate
from app.dto.ozon_calendar import OzonCalendarCorrection, OzonCalendarJournal, OzonCalendarKey
from app.dto.ozon_commissions import FboCommissionValue
from app.dto.ozon_economics import OzonProductsQuery
from app.dto.ozon_logistics import LogisticsPeriod, LogisticsSnapshot, LogisticsStoreSnapshot
from app.dto.ozon_margin import OzonMarginInputs, OzonMarginSnapshot
from app.dto.ozon_prices import PriceValues
from app.dto.ozon_reports import OzonProfitQuery, OzonTargetChange, OzonTargetRecord, OzonTargetSave
from app.dto.ozon_storage import StorageStoreSnapshot
from app.economics import ozon_calendar
from app.economics.ozon_target_prices import target_row
from app.infrastructure.async_advertising_repository import AsyncAdvertisingRepository
from app.infrastructure.async_commissions_repository import AsyncCommissionsRepository
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_job_repository import STATES
from app.infrastructure.async_logistics_repository import AsyncLogisticsRepository
from app.infrastructure.async_prices_repository import AsyncPricesRepository
from app.infrastructure.async_storage_repository import AsyncStorageRepository
from app.infrastructure.orm import OrmBase, SalesOrderLineRecord, StockItemRecord
from app.infrastructure.ozon_article_daily_repository import open_article_repository
from app.infrastructure.ozon_article_reports import article_advertising_history, read_article_reports
from app.infrastructure.ozon_cabinet_repository import OzonCabinetRepository
from app.infrastructure.ozon_calendar_repository import OzonCalendarRepository, records_table
from app.infrastructure.ozon_commissions_orm import OzonFboCommissionCurrentRecord
from app.infrastructure.ozon_list_cache import OzonListCache, calculation_day
from app.infrastructure.ozon_list_revision import OzonListRevisionReader
from app.infrastructure.ozon_logistics_orm import OzonLogisticsDailyRecord
from app.infrastructure.ozon_margin_orm import OzonMarginDailyRecord
from app.infrastructure.ozon_margin_repository import OzonMarginRepository
from app.infrastructure.ozon_prices_orm import OzonPriceCurrentRecord
from app.infrastructure.ozon_reports_repository import OzonReportsRepository
from app.infrastructure.ozon_storage_orm import OzonStorageRunRecord
from app.main import create_app
from app.ozon.advertising_article_days import article_days
from app.ozon.advertising_normalizer import (
    breakdown,
    breakdowns,
    source_days,
    spend_days,
    spend_summary,
    window_adjustments,
)
from app.ozon.advertising_read_index import AdvertisingReadIndex
from app.ozon.margin_normalizer import day_margin
from tests.web.ozon_target_fixture import seed

API = OZON_REPORTS.api + "/target-price"


async def change_in_other_process():
    db = AsyncDatabase(url=os.environ.get("TARGET_TEST_CHILD_DB", ""), path=Path(sys.argv[1]))
    try:
        await OzonReportsRepository(db).save_target(
            OzonTargetSave(
                store_slug="trusthome",
                change=OzonTargetChange(article="one", target_roi_percent=48),
                user_id=1,
                user_name="fixture",
                saved_at=datetime.now(UTC),
            )
        )
    finally:
        await db.close()


class TargetPriceTests(unittest.IsolatedAsyncioTestCase):
    database_url = ""

    async def asyncSetUp(self):
        self.now = datetime.now(UTC)
        self.today = calculation_day()
        self.stores = ("trusthome", "tris")
        self.directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(self.directory) / "test.db"
        self.db = AsyncDatabase(url=self.database_url, path=self.path)
        self.addAsyncCleanup(self.db.close)
        async with self.db.transaction(write=True) as conn:
            await conn.run_sync(OrmBase.metadata.create_all)
        await seed(self.db, self.today, self.now)
        config = settings.model_copy(
            update={
                "ozon_target_cache_enabled": True,
                "ozon_list_cache_slots": 1,
                "ozon_json_gzip": True,
                "json_gzip_min_bytes": 0,
            }
        )
        self.cache = OzonListCache(config, OzonListRevisionReader(self.db, None))
        self.addAsyncCleanup(self.cache.close)
        self.enterContext(patch("app.main.settings", config))
        self.enterContext(patch("app.web.routers.ozon_reports.require_preview"))
        self.enterContext(
            patch("app.web.routers.ozon_reports.accessible_stores", side_effect=lambda *a: self.stores)
        )
        self.enterContext(patch("app.ozon.tokens.has_performance_credentials", return_value=True))
        user = SimpleNamespace(is_active=True, id=1, full_name="fixture")
        app = create_app(
            SimpleNamespace(
                identity=SimpleNamespace(
                    user_for_token=Mock(side_effect=lambda token: user if token.value == "local" else None)
                )
            )
        )
        app.state.async_resources = SimpleNamespace(database=self.db, ozon_list_cache=self.cache)
        self.client = AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test", cookies={"paketa_session": "local"}
        )
        self.addAsyncCleanup(self.client.aclose)

    async def get(self, query="store=trusthome&article=one", **kwargs):
        return await self.client.get(API + "?" + query, **kwargs)

    # Тест-кейс: смена московского дня в ожидании адресного допуска.
    async def test_midnight_while_queued_rebuilds_for_new_day(self):
        """Тест-кейс: запрос ждёт до следующего дня. Ожидается свежий период и одна сборка."""
        # Given
        day = self.today
        self.cache.today = lambda: self.today

        # When
        async with self.cache.addressed.slot():
            pending = asyncio.create_task(self.get())
            async with asyncio.timeout(2):
                while self.cache.addressed.accepted < 2:
                    await asyncio.sleep(0)
            self.today += timedelta(days=1)
        response = await pending

        # Then
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["period_to"], (self.today - timedelta(days=1)).isoformat())
        self.assertGreater(self.today, day)
        self.assertEqual(self.cache.addressed.accepted, 0)
        self.assertEqual(self.cache.target_cache.entries, 1)

    # Тест-кейс: общий Product ID и разные кабинеты в ограниченной выборке.
    async def test_addressed_product_sources(self):
        """Тест-кейс: большой набор ключей и отсутствующий ID. Ожидается выборка только заданных пар."""
        # Given
        prices = AsyncPricesRepository(self.db)
        commission = AsyncCommissionsRepository(self.db)
        goals = OzonCabinetRepository(self.db)
        [value] = await prices.load(("trusthome",))
        products = frozenset({("trusthome", "123"), *(("tris", f"missing-{i}") for i in range(910))})
        await OzonReportsRepository(self.db).save_target(
            OzonTargetSave(
                store_slug="trusthome",
                change=OzonTargetChange(article="one", target_roi_percent=48),
                user_id=1,
                user_name="fixture",
                saved_at=self.now,
            )
        )
        # When
        scoped = await prices.load(self.stores, products=products)
        scoped_commissions = await commission.load(self.stores, products=products)
        scoped_goals = await goals.product_goals(self.stores, articles=frozenset({("trusthome", "one")}))
        # Then
        self.assertEqual(scoped, (value,))
        self.assertEqual([(r.store_slug, r.product_id) for r in scoped_commissions], [("trusthome", 123)])
        self.assertEqual(scoped_goals["trusthome", "one"].target_roi_percent, 48)
        self.assertEqual(await prices.load(self.stores, products=frozenset()), ())
        self.assertEqual(await commission.load(self.stores, products=frozenset()), ())
        self.assertEqual(len(await prices.load(self.stores)), 2)

        stock_items = table_for(StockItemRecord)
        current_prices = table_for(OzonPriceCurrentRecord)
        current_commissions = table_for(OzonFboCommissionCurrentRecord)
        zero_price = value.prices.model_copy(
            update={"seller_price": value.prices.seller_price.model_copy(update={"amount": Decimal(0)})}
        )
        old_commission = scoped_commissions[0].value.model_copy(
            update={"received_at": self.now - timedelta(days=2)}
        )
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                current_prices.update()
                .where(current_prices.c.store_slug == "trusthome")
                .values(payload=zero_price.model_dump_json())
            )
            await conn.execute(
                current_commissions.update()
                .where(current_commissions.c.store_slug == "trusthome")
                .values(payload=old_commission.model_dump_json())
            )
        requested = OzonProductsQuery(
            stores=("trusthome",),
            article="one",
            period_from=self.today - timedelta(days=7),
            period_to=self.today - timedelta(days=1),
        )
        repo = OzonReportsRepository(self.db)
        [zero] = (await repo.target_evidence(requested, self.today, None)).products
        self.assertEqual(zero.price.seller_price.amount, Decimal(0))
        self.assertEqual(zero.commission.amount, Decimal(0))
        self.assertTrue(zero.commission.stale)
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                stock_items.update()
                .where(stock_items.c.store_slug == "trusthome", stock_items.c.article == "one")
                .values(mp_product_id=None)
            )
        [missing] = (await repo.target_evidence(requested, self.today, None)).products
        self.assertIsNone(missing.price.seller_price.amount)
        self.assertIsNone(missing.commission.percent)
        self.assertIsNone(missing.commission.amount)

    # Тест-кейс: последний успешный день логистики и магазинный расчёт хранения.
    async def test_addressed_product_preserves_store_context(self):
        """Тест-кейс: недоступный снимок товара и частичная строка соседа. Ожидаются актуальные ошибки и расчёт магазина."""
        # Given
        store = "trusthome"
        scope = frozenset({(store, "one")})
        logistics = AsyncLogisticsRepository(self.db)
        storage = AsyncStorageRepository(self.db)
        [log_store] = await logistics.latest((store,), self.today)
        [stock_store] = await storage.latest((store,), self.today)
        [stored] = stock_store.products
        cabinet = OzonCabinetRepository(self.db)
        [buyout] = await cabinet.buyouts((store,), self.today)
        [one] = buyout.products
        await cabinet.save_buyout(
            buyout.model_copy(
                update={
                    "products": (
                        one.model_copy(update={"fbo_cancelled": 10}),
                        one.model_copy(update={"article": "neighbor", "fbo_ordered": 25, "fbo_cancelled": 5}),
                    )
                }
            )
        )
        requested = stored.model_copy(update={"per_unit": None, "retained_units": 0, "expenses": Decimal(0)})
        neighbor = stored.model_copy(
            update={"article": "neighbor", "retained_units": 11, "expenses": Decimal("12.34")}
        )
        query = OzonProductsQuery(
            stores=(store,),
            article="one",
            period_from=self.today - timedelta(days=7),
            period_to=self.today - timedelta(days=1),
        )
        reports = OzonReportsRepository(self.db)
        later = self.today + timedelta(days=1)
        logistics_window = LogisticsPeriod.for_day(later)
        await logistics.commit(
            LogisticsStoreSnapshot(
                store_slug=store,
                period=logistics_window,
                observed_at=self.now,
                products=(
                    log_store.products[0].model_copy(
                        update={"period": logistics_window, "article": "neighbor"}
                    ),
                ),
            )
        )
        failed_day = later + timedelta(days=1)
        await logistics.fail(store, failed_day, "logistics_fixture")
        # When
        [fresh] = await logistics.latest((store,), failed_day, articles=scope)
        rows = StorageStoreSnapshot(
            store_slug=store,
            period=stored.period,
            observed_at=self.now + timedelta(seconds=1),
            products=(requested, neighbor),
        )
        runs = table_for(OzonStorageRunRecord)
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                runs.delete().where(runs.c.store_slug == store, runs.c.day == self.today.isoformat())
            )
        await storage.commit(rows)
        [product] = (await reports.target_evidence(query, self.today, scope)).products
        partial_neighbor = neighbor.model_copy(update={"state": OzonStorageState.PARTIAL})
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                runs.delete().where(runs.c.store_slug == store, runs.c.day == self.today.isoformat())
            )
        await storage.commit(
            rows.model_copy(
                update={
                    "observed_at": self.now + timedelta(seconds=2),
                    "products": (requested, partial_neighbor),
                }
            )
        )
        [partial] = (await reports.target_evidence(query, self.today, scope)).products
        # Then
        self.assertEqual(fresh.products, ())
        self.assertEqual(fresh.error, "logistics_fixture")
        self.assertIsNotNone(fresh.attempted_at)
        self.assertTrue(product.is_new)
        self.assertIsNone(product.storage.snapshot.per_unit)
        self.assertEqual(product.new_product_costs.storage.expected_units, 16)
        self.assertEqual(product.new_product_costs.storage.expenses, Decimal("12.34"))
        self.assertIsNone(partial.new_product_costs.storage if partial.new_product_costs else None)

    # Тест-кейс: один журнал на исторический и текущий снимки с одинаковым артикулом в разных кабинетах.
    async def test_margin_history_and_journals(self):
        """Тест-кейс: адресное чтение и ручные поправки. Ожидается изоляция исходных снимков."""
        # Given
        day = self.today - timedelta(days=3)
        margin = OzonMarginRepository(self.db)
        calendar = OzonCalendarRepository(self.db)
        original = OzonMarginSnapshot(
            store_slug="trusthome",
            article="one",
            day=day,
            observed_at=self.now - timedelta(days=3),
            buyout_percent=80,
            inputs=OzonMarginInputs(
                seller_price=250,
                purchase=100,
                fulfillment=10,
                commission_amount=15,
                logistics_amount=20,
                storage_amount=3,
                acquiring_amount=2,
                team_amount=4,
                vat_amount=5,
                usn_amount=6,
            ),
        )
        other_store = original.model_copy(update={"store_slug": "tris"})
        other_article = original.model_copy(update={"article": "two"})
        old = original.model_copy(update={"day": day - timedelta(days=1), "version": original.version - 1})
        latest = original.model_copy(
            update={
                "inputs": original.inputs.model_copy(
                    update={
                        "seller_price": Decimal("270"),
                        "purchase": Decimal("120"),
                        "commission_amount": Decimal("17.20"),
                        "logistics_amount": Decimal("22.34"),
                        "storage_amount": Decimal("0"),
                    }
                )
            }
        )
        key = OzonCalendarKey(store="trusthome", article="one", day=day)
        table = records_table()
        daily = table_for(OzonMarginDailyRecord)
        purchase = OzonCalendarCorrection(
            **key.model_dump(), field="purchase", value=0, token="fixture", reason="fixture"
        )
        buyout = OzonCalendarCorrection(
            **key.model_dump(), field="buyout_percent", value=50, token="fixture", reason="fixture"
        )
        journal = ozon_calendar.changed(
            ozon_calendar.changed(
                OzonCalendarJournal(
                    original=original,
                    source=original,
                ),
                purchase,
            ),
            buyout,
        )
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                insert(daily),
                [
                    dict(
                        store_slug=s.store_slug,
                        article=s.article,
                        day=s.day.isoformat(),
                        observed_at=s.observed_at.isoformat(),
                        payload=s.model_dump_json(),
                    )
                    for s in (original, other_store, other_article, old)
                ],
            )
            await OzonCalendarRepository.observe(conn, other_article)
            await conn.execute(
                insert(table).values(
                    marketplace=Marketplace.OZON,
                    store_slug=key.store,
                    article=key.article,
                    day=day.isoformat(),
                    revision=journal.revision,
                    payload_json=journal.model_dump_json(),
                    updated_at=self.now.isoformat(),
                )
            )
        # When
        raw = await margin.read_history(self.stores, old.day, day, article="one")
        journals = await calendar.read_journals(raw, (latest,))
        archived = ozon_calendar.apply_journals(raw, journals)
        (effective,) = ozon_calendar.apply_journals((latest,), journals)
        # Then
        self.assertCountEqual(raw, (original, other_store))
        self.assertEqual(len(journals), 1)
        self.assertCountEqual(archived, await margin.history(self.stores, old.day, day, article="one"))
        self.assertEqual(await calendar.apply((latest,)), (effective,))
        self.assertCountEqual(
            await margin.read_history(self.stores, old.day, day, article=""),
            (original, other_store, other_article),
        )
        self.assertIn(other_store, archived)
        saved = next(s for s in archived if s.store_slug == "trusthome")
        self.assertEqual(saved.inputs.seller_price, Decimal("250"))
        self.assertEqual(effective.inputs.seller_price, Decimal("270"))
        self.assertEqual(effective.inputs.commission_amount, Decimal("17.20"))
        self.assertEqual(effective.inputs.logistics_amount, Decimal("22.34"))
        self.assertEqual(effective.inputs.storage_amount, 0)
        self.assertEqual(saved.inputs.commission_amount, 15)
        self.assertEqual(saved.inputs.logistics_amount, 20)
        self.assertEqual(saved.inputs.storage_amount, 3)
        self.assertEqual(effective.inputs.purchase, 0)
        self.assertEqual(effective.buyout_percent, 50)
        self.assertEqual(original.inputs.purchase, 100)
        self.assertEqual(latest.inputs.purchase, 120)
        undone = purchase.model_copy(update={"undo": True, "value": None})
        restored = ozon_calendar.changed(journal, undone).model_copy(update={"source": latest})
        self.assertEqual(ozon_calendar.effective(restored).inputs.purchase, 120)
        self.assertEqual(ozon_calendar.effective(restored).buyout_percent, 50)
        saved_result = day_margin(day, saved, 4, Decimal("9.25"))
        self.assertGreater(saved_result.profit, 0)
        self.assertIsNone(saved_result.roi)
        zero = day_margin(day, original, 0, Decimal(0))
        self.assertEqual(zero.profit, Decimal(0))
        self.assertIsNone(zero.margin)
        self.assertIsNone(day_margin(day, original, None, Decimal(0)).profit)
        self.assertIsNone(day_margin(day, original, 4, None).profit)
        loss = day_margin(day, original, 4, Decimal("1000"))
        self.assertLess(loss.profit, 0)
        self.assertLess(loss.roi, 0)

    # Тест-кейс: публикация снимка обновляет версию только после успешной записи.
    async def test_margin_publication_revision(self):
        """Тест-кейс: независимый писатель, ошибка и повтор. Ожидается атомарная ревизия."""
        # Given
        independent = AsyncDatabase(url=self.database_url, path=self.path)
        self.addAsyncCleanup(independent.close)
        writer = OzonMarginRepository(independent)
        reader = OzonMarginRepository(self.db)
        revision = OzonListRevisionReader(self.db, None)
        now = datetime.combine(self.today, time(9), tzinfo=UTC)
        item = OzonMarginSnapshot(
            store_slug="trusthome",
            article="one",
            day=self.today,
            observed_at=now,
            inputs=OzonMarginInputs(seller_price=200, purchase=80),
        )
        previous = await revision()
        # When
        with patch(
            "app.infrastructure.ozon_margin_repository.advance_store_revision", side_effect=RuntimeError
        ):
            with self.assertRaises(RuntimeError):
                await writer.save((item,), now)
        self.assertEqual(await revision(), previous)
        self.assertEqual(await reader.read_history(self.stores, self.today, self.today, article="one"), ())
        self.assertFalse(await OzonCalendarRepository(self.db).read_journals((item,)))
        await writer.save((item,), now)
        published = await revision()
        await writer.save((item,), now)
        # Then
        self.assertEqual(await revision(), published)
        self.assertNotEqual(published.scoped(("trusthome",)), previous.scoped(("trusthome",)))
        self.assertEqual(published.scoped(("tris",)), previous.scoped(("tris",)))
        (seen,) = await reader.history(self.stores, self.today, self.today, article="one")
        self.assertEqual(seen.inputs, item.inputs)
        self.assertEqual(seen.observed_at, now)

    # Тест-кейс: полная и адресная сборка двух кабинетов с реальными финансовыми данными.
    async def test_daily_and_legacy_advertising_versions(self):
        day = self.today - timedelta(days=45)
        period = AdvertisingPeriod(start=day, end=day)
        advertising = AsyncAdvertisingRepository(self.db)
        sidecar = Path(self.directory) / "ads.db"
        fact = AdvertisingFact(
            day=day,
            kind=AdvertisingKind.CPC,
            amount=Decimal("12.34"),
            raw_type=OZON_ADVERTISING.sku_type,
            allocation=AdvertisingAllocation.DIRECT,
            article="one",
            impressions=20,
            clicks=3,
        )
        snapshot = AdvertisingSnapshot(
            store_slug="trusthome",
            source=AdvertisingSource.CPC,
            period=period,
            synced_at=self.now,
            facts=(
                fact,
                fact.model_copy(update={"amount": Decimal("1.11"), "raw_type": "exception"}),
                fact.model_copy(
                    update={
                        "amount": Decimal("7.89"),
                        "article": None,
                        "allocation": AdvertisingAllocation.UNALLOCATED,
                    }
                ),
                fact.model_copy(update={"amount": Decimal("8.76"), "article": "two"}),
            ),
            corrections=(AdvertisingCorrection(campaign_id="123", kind=AdvertisingKind.CPC, amount="-0.25"),),
            traffic_collected=True,
        )
        await advertising.save(snapshot)
        [daily] = article_days(snapshot)
        async with open_article_repository(sidecar) as writer:
            await writer.record("trusthome", snapshot.source, day, self.now, daily)

        inputs = await read_article_reports(sidecar, self.stores, period, "one")
        self.assertEqual(len(inputs.covered), 1)
        self.assertEqual(
            await article_advertising_history(self.db, sidecar, self.stores, period, "one"),
            inputs.statuses,
        )
        self.assertEqual(await advertising.overlapping(self.stores, period, covered=inputs.covered * 2), ())
        states = await article_advertising_history(self.db, sidecar, self.stores, period, "one")
        index = AdvertisingReadIndex(source_days(period, states))
        projected = index.article("one")
        [template] = spend_days((day,), index.unallocated(), article="", credentials_present=True)
        defaults = {day: template}
        summary = spend_summary(period, projected, article="one", credentials_present=True)
        reused = spend_summary(period, projected, article="one", credentials_present=True, defaults=defaults)
        self.assertEqual(reused.model_dump_json(), summary.model_dump_json())
        self.assertEqual(
            breakdowns(period, projected, article="one", credentials_present=True, spending=reused),
            tuple(
                breakdown(kind, period, projected, article="one", credentials_present=True)
                for kind in AdvertisingKind
            ),
        )
        other_sources = index.article("without_facts")
        self.assertEqual(other_sources, index.unallocated())
        unchanged = spend_summary(
            period, other_sources, article="without_facts", credentials_present=True, defaults=defaults
        )
        self.assertIs(unchanged.days[0], template)
        self.assertIsNone(unchanged.amount)
        self.assertEqual(unchanged.partial_dates, ())
        self.assertEqual(summary.amount, Decimal("13.45"))
        self.assertEqual(summary.partial_dates, (day,))
        self.assertFalse(summary.stale)
        self.assertEqual(
            [c.amount for a in window_adjustments(projected) for c in a.corrections], [Decimal("-0.25")]
        )
        for kind in AdvertisingKind:
            self.assertEqual(
                breakdown(kind, period, projected, article="one", credentials_present=True, spending=summary),
                breakdown(kind, period, projected, article="one", credentials_present=True),
            )

        revision = OzonListRevisionReader(self.db, None)
        ready = await revision()
        error = AdvertisingSourceStatus(
            store_slug="trusthome",
            source=snapshot.source,
            period=period,
            state=AdvertisingState.ERROR,
            attempted_at=self.now + timedelta(seconds=1),
            error="test_error",
        )
        await advertising.fail(error)
        failed = await revision()
        self.assertNotEqual(failed, ready)
        self.assertEqual(failed.scoped(("tris",)), ready.scoped(("tris",)))
        await advertising.fail(error)
        self.assertEqual(await revision(), failed)
        states = await article_advertising_history(self.db, sidecar, self.stores, period, "one")
        self.assertEqual(len(states), 2)
        days = source_days(period, states)
        cpc = next(item for item in days if item.source == AdvertisingSource.CPC)
        self.assertEqual(cpc.error, "test_error")
        stale = spend_summary(period, days, article="one", credentials_present=True)
        self.assertTrue(stale.stale)
        self.assertEqual(stale.amount, summary.amount)

        updated = snapshot.model_copy(
            update={
                "synced_at": self.now + timedelta(seconds=2),
                "facts": (fact.model_copy(update={"amount": Decimal(0)}),),
            }
        )
        await advertising.save(updated)
        states = await article_advertising_history(self.db, sidecar, self.stores, period, "one")
        zero = spend_summary(period, source_days(period, states), article="one", credentials_present=True)
        self.assertEqual(zero.amount, Decimal(0))
        self.assertFalse(zero.stale)
        other = fact.model_copy(update={"amount": Decimal("33.30")})
        await advertising.save(updated.model_copy(update={"store_slug": "tris", "facts": (other,)}))
        other_states = await article_advertising_history(self.db, None, ("tris",), period, "one")
        other_amount = spend_summary(
            period, source_days(period, other_states), article="one", credentials_present=True
        )
        self.assertEqual(other_amount.amount, Decimal("33.30"))
        wider = AdvertisingPeriod(start=day - timedelta(days=1), end=day)
        selected = fact.model_copy(
            update={
                "kind": AdvertisingKind.CPO_SELECTED,
                "raw_type": "cpo_selected",
                "amount": Decimal("4.56"),
            }
        )
        await advertising.save(
            AdvertisingSnapshot(
                store_slug="trusthome",
                source=AdvertisingSource.SELECTED,
                period=wider,
                synced_at=self.now,
                facts=(selected,),
                over_expenses=Decimal("3.01"),
            )
        )
        mixed = await article_advertising_history(self.db, sidecar, ("trusthome",), wider, "one")
        mixed_days = source_days(wider, mixed)
        mixed_spend = spend_summary(wider, mixed_days, article="one", credentials_present=True)
        self.assertEqual([x.amount for x in mixed_spend.days], [Decimal(0), Decimal("4.56")])
        self.assertEqual(
            [
                x.over_expenses
                for x in window_adjustments(mixed_days)
                if x.source == AdvertisingSource.SELECTED
            ],
            [Decimal("3.01")],
        )

        missing = spend_summary(period, source_days(period, ()), article="one", credentials_present=False)
        self.assertIsNone(missing.amount)

    async def test_advertising_file_revision_observes_wal_and_replacement(self):
        ads = Path(self.directory) / "ads.db"
        credentials = Path(self.directory) / "performance.json"
        reader = OzonListRevisionReader(
            self.db, None, advertising_daily=ads, advertising_credentials=credentials
        )
        original = await reader()
        with closing(sqlite3.connect(ads)) as writer:
            writer.execute("PRAGMA journal_mode = WAL")
            writer.execute("PRAGMA wal_autocheckpoint = 0")
            writer.execute("CREATE TABLE publication (version INTEGER)")
            writer.commit()
            created = await reader()
            writer.execute("INSERT INTO publication VALUES (1)")
            writer.commit()
            updated = await reader()
        self.assertNotEqual(original.advertising.daily, created.advertising.daily)
        self.assertEqual(created.advertising.daily, updated.advertising.daily)
        self.assertNotEqual(created.advertising.wal, updated.advertising.wal)

        credentials.write_text("first", encoding="utf-8")
        before = await reader()
        replacement = credentials.with_name("replacement.json")
        replacement.write_text("other", encoding="utf-8")
        stamp = credentials.stat()
        os.utime(replacement, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        replacement.replace(credentials)
        self.assertNotEqual((await reader()).advertising.credentials, before.advertising.credentials)
        ads.unlink()
        self.assertIsNone((await reader()).advertising.daily)

    async def test_financial_parity(self):
        """Тест-кейс: прибыль, убыток и неполное покрытие. Ожидается равенство всех полей старого и нового пути."""
        # Given
        repo = OzonReportsRepository(self.db)
        service = OzonReportsService(repo, lambda: self.now, AsyncMock(return_value=()))
        query = OzonProfitQuery(
            date_from=self.today - timedelta(days=7), date_to=self.today - timedelta(days=1)
        )
        legacy = await repo.evidence(query, self.stores)
        saved = await repo.targets(self.stores)
        expected = [
            target_row(p, saved.get((p.store_slug, p.article), OzonTargetRecord()))
            for p in legacy.products
            if (p.stock.total or 0) > 0 or (p.stock.inbound or 0) > 0 or (p.economics_7d.turnover or 0) > 0
        ]
        expected.sort(key=lambda row: row.orders_amount or 0, reverse=True)
        # When
        actual = await service.targets(self.stores)
        # Then
        self.assertEqual(list(actual.rows), expected)
        for store in self.stores:
            (row,) = (await service.targets((store,), "one")).rows
            self.assertEqual(row, next(r for r in expected if r.article == "one" and r.store_slug == store))
            self.assertEqual(row.orders_amount, 10000)
            self.assertTrue(row.weekly.complete)
            self.assertEqual(row.weekly.spend, 144)
            self.assertEqual(row.weekly.advertising_per_unit, 18 if store == "trusthome" else 24)
            self.assertEqual(row.source_values.logistics_amount, 50)
            self.assertEqual(row.source_values.storage_amount, 3)
            self.assertEqual(row.source_values.commission_amount, 150)
            self.assertGreater(row.target_price, 0)
            self.assertGreaterEqual(row.target_actual_roi, 25)
            self.assertEqual(row.current_roi, 225.50 if store == "trusthome" else -46.25)
        partial = next(r for r in actual.rows if r.article == "partial")
        self.assertIsNone(partial.target_price)
        self.assertTrue(partial.current_missing)
        self.assertFalse(any(r.article == "inactive" for r in actual.rows))

    # Тест-кейс: прогретый ответ, права, область выбора и семантика периода.
    async def test_scope_and_representation(self):
        """Тест-кейс: повторное чтение с другим кодированием. Ожидается тот же отчёт без вычислений."""
        # Given
        cold = await self.get()
        # When
        with (
            patch.object(OzonReportsRepository, "target_evidence", side_effect=AssertionError),
            patch("gzip.compress", side_effect=AssertionError),
        ):
            hit = await self.get(
                "store=trusthome&article=one&date_from=2001-02-01&date_to=2001-02-02",
                headers={"Accept-Encoding": "identity"},
            )
        # Then
        self.assertEqual(cold.status_code, 200)
        self.assertEqual(cold.headers["content-encoding"], "gzip")
        self.assertEqual(cold.content, hit.content)
        self.assertEqual(len((await self.get("article=one")).json()["rows"]), 2)
        self.assertEqual((await self.get("article=absent")).json()["rows"], [])
        self.stores = ("tris",)
        self.assertEqual((await self.get()).status_code, 403)
        self.assertEqual([r["store_slug"] for r in (await self.get("article=one")).json()["rows"]], ["tris"])
        self.assertEqual(
            (await self.get("store=tris", headers={"Accept-Encoding": "*;q=0"})).status_code, 406
        )
        self.client.cookies.clear()
        anonymous = await self.get("store=tris")
        self.assertEqual(anonymous.status_code, 303)
        self.assertIn("login", anonymous.headers["location"])

    # Тест-кейс: редактирование цели, нулевой ROI, сброс и выбранные строки экспорта.
    async def test_preview_write_reset_export(self):
        """Тест-кейс: сценарии и optimistic lock. Ожидаются раздельные preview, сохранённая цель и корректная книга."""
        # Given
        original = (await self.get()).json()["rows"][0]
        params = dict(article="one", target_roi_percent=0, target_drr_percent=5)
        # When
        preview = (await self.client.post(API + "/trusthome/preview", json=params)).json()["rows"][0]
        # Then
        self.assertEqual(preview["target_roi"], 0)
        self.assertLess(preview["target_price"], original["target_price"])
        self.assertEqual((await self.get()).json()["rows"][0], original)
        margin = original["current_roi"] * float(original["source_values"]["purchase"]) / 100
        cost = Decimal(original["source_values"]["purchase"]) + Decimal(str(round(margin, 2)))
        flat = (
            await self.client.post(
                API + "/trusthome/preview", json=params | {"values": {"purchase": str(cost)}}
            )
        ).json()["rows"][0]
        self.assertEqual(flat["current_roi"], 0)
        self.assertEqual(
            (
                await self.client.post(API + "/trusthome/preview", json=params | {"article": "absent"})
            ).status_code,
            404,
        )
        settings_path = API + "/settings/trusthome"
        defaults = (await self.client.get(settings_path)).json()
        update = defaults["values"] | dict(revision=defaults["revision"], target_roi_percent=40)
        self.assertEqual((await self.client.put(settings_path, json=update)).status_code, 200)
        self.assertEqual((await self.get()).json()["rows"][0]["target_roi"], 40)
        saved = await self.client.put(API + "/trusthome/targets", json=params)
        self.assertEqual(saved.status_code, 200)
        self.assertEqual((await self.client.put(API + "/trusthome/targets", json=params)).status_code, 409)
        changed = (await self.get()).json()["rows"][0]
        self.assertTrue(changed["target_overridden"])
        self.assertEqual(changed["target_price"], preview["target_price"])
        self.assertEqual(
            (
                await self.client.delete(
                    API + "/trusthome/targets",
                    params={"article": "one", "revision": saved.json()["revision"]},
                )
            ).status_code,
            200,
        )
        reset = (await self.get()).json()["rows"][0]
        self.assertFalse(reset["target_overridden"])
        self.assertEqual(reset["target_roi"], 40)
        for rows, count in (
            ([], 1),
            ([{"store_slug": "tris", "article": "one"}], 2),
            (
                [{"store_slug": "tris", "article": "one"}, {"store_slug": "trusthome", "article": "partial"}],
                3,
            ),
        ):
            book = await self.client.post(API + ".xlsx", json={"rows": rows})
            self.assertEqual(book.status_code, 200)
            workbook = load_workbook(io.BytesIO(book.content))
            sheet = workbook.active
            self.assertEqual(sheet.max_row, count)
            self.assertEqual(sheet.freeze_panes, "D2")
            if count == 2:
                self.assertIn("TRIS", [cell.value for cell in sheet[2]])
            workbook.close()

    # Тест-кейс: параллельные читатели и изменение ревизии до публикации.
    async def test_singleflight_generation(self):
        """Тест-кейс: отмена одного клиента и запись во время сборки. Ожидается один повтор для остальных."""
        # Given
        real = OzonReportsService.target_report
        read = asyncio.Event()
        resume = asyncio.Event()
        calls = 0

        async def hold(service, *args, **kwargs):
            nonlocal calls
            calls += 1
            result = await real(service, *args, **kwargs)
            if calls == 1:
                read.set()
                await resume.wait()
            return result

        # When
        with patch.object(OzonReportsService, "target_report", hold):
            requests = [asyncio.create_task(self.get()) for _ in range(10)]
            try:
                await asyncio.wait_for(read.wait(), 15)
                requests[0].cancel()
                await OzonReportsRepository(self.db).save_target(
                    OzonTargetSave(
                        store_slug="trusthome",
                        change=OzonTargetChange(article="one", target_roi_percent=31),
                        user_id=1,
                        user_name="fixture",
                        saved_at=self.now,
                    )
                )
            finally:
                resume.set()
            result = await asyncio.gather(*requests, return_exceptions=True)
        # Then
        self.assertIsInstance(result[0], asyncio.CancelledError)
        self.assertTrue(all(r.json()["rows"][0]["target_roi"] == 31 for r in result[1:]))
        self.assertEqual(calls, 2)
        self.assertEqual((self.cache.capacity.peak, self.cache.addressed.peak), (0, 1))

    # Тест-кейс: записывающий процесс не имеет доступа к памяти читающего процесса.
    async def test_external_writer(self):
        """Тест-кейс: PUT-репозиторий в независимом процессе. Новую цель публикует фоновая сборка."""
        # Given
        self.assertEqual((await self.get()).json()["rows"][0]["target_roi"], 25)
        command = "import asyncio;from tests.web.test_ozon_target_price import change_in_other_process;asyncio.run(change_in_other_process(),loop_factory=asyncio.SelectorEventLoop)"
        # When
        await asyncio.to_thread(
            subprocess.run,
            [sys.executable, "-c", command, str(self.path)],
            check=True,
            timeout=45,
            env=os.environ | {"TARGET_TEST_CHILD_DB": self.database_url},
        )
        # Then
        self.assertEqual((await self.get()).json()["rows"][0]["target_roi"], 25)
        await self.cache._refresh_reports()
        self.assertEqual((await self.get()).json()["rows"][0]["target_roi"], 48)

    # Тест-кейс: общий слот занят, квота исчерпана, кеш отключён.
    async def test_capacity_limits_and_bypass(self):
        """Тест-кейс: холодный и прогретый GET. Ожидаются независимый HIT, контролируемый таймаут и восстановление."""
        # Given
        before = await self.get()
        self.cache.capacity.queue_seconds = 0.03
        # When
        async with self.cache.capacity.slot():
            warm = await self.get()
            cold = await self.get("store=tris")
        # Then
        self.assertEqual(warm.content, before.content)
        self.assertEqual(cold.status_code, 503)
        self.assertIn("retry-after", cold.headers)
        cache = self.cache.target_cache
        cache.limits = replace(cache.limits, entry_bytes=20)
        for _ in range(2):
            self.assertEqual((await self.get("store=tris")).status_code, 200)
        self.assertEqual(cache.stats.oversized, 2)
        self.cache.target_enabled = False
        for _ in range(2):
            self.assertEqual((await self.get()).json(), before.json())
        self.assertEqual(self.cache.capacity.peak, 1)

    # Тест-кейс: изменения реальных финансовых входов и сигнал успешной выгрузки.
    async def test_source_revisions(self):
        """Тест-кейс: настройка кабинета и публикация цен. Новые значения видны после пересборки."""
        # Given
        original = (await self.get()).json()["rows"][0]
        repo = OzonCabinetRepository(self.db)
        # When
        for revision, change in (
            (1, {"buyout": {"default_percent": 50}}),
            (
                2,
                {
                    "expenses": {
                        "acquiring_percent": 3,
                        "unallocated_percent": 1,
                        "vat_percent": 5,
                        "usn_percent": 2,
                    }
                },
            ),
        ):
            await repo.save(
                OzonCabinetSave(
                    store_slug="trusthome",
                    user_name="fixture",
                    saved_at=self.now,
                    change=OzonCabinetUpdate(revision=revision, **change),
                )
            )
            await self.cache._refresh_reports()
            row = (await self.get()).json()["rows"][0]
            self.assertEqual(row["weekly"]["buyout_percent"], 50)
        # Then
        self.assertNotEqual(row["current_roi"], original["current_roi"])
        self.assertEqual(Decimal(row["source_values"]["acquiring_percent"]), 3)
        prices = table_for(OzonPriceCurrentRecord)
        commission = table_for(OzonFboCommissionCurrentRecord)
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                prices.update()
                .where(prices.c.store_slug == "trusthome")
                .values(
                    payload=PriceValues.model_validate(
                        {
                            k: {"amount": v, "state": "available", "received_at": self.now}
                            for k, v in (("seller_price", 2000), ("black_price", 1800), ("green_price", 1600))
                        }
                    ).model_dump_json()
                )
            )
            await conn.execute(
                commission.update()
                .where(commission.c.store_slug == "trusthome")
                .values(
                    payload=FboCommissionValue(
                        percent=12, received_at=self.now, state="available"
                    ).model_dump_json()
                )
            )
        self.assertEqual((await self.get()).json()["rows"][0]["current_price"], 800)
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                STATES.insert().values(
                    name=JOBS.ozon_prices.name,
                    last_success_at=self.now.isoformat(),
                    updated_at=self.now.isoformat(),
                )
            )
        await self.cache._refresh_reports()
        updated = (await self.get()).json()["rows"][0]
        self.assertEqual(updated["current_price"], 1600)
        self.assertEqual(Decimal(updated["source_values"]["commission_amount"]), 240)

    # Тест-кейс: расчётная логистика использует доли всего кабинета и тариф текущего процесса.
    async def test_store_locality_and_tariff(self):
        """Тест-кейс: нет выкупов в выборке доставки. Ожидается модель с двумя маршрутами и обновление по TTL."""
        # Given
        logistics = table_for(OzonLogisticsDailyRecord)
        where = (logistics.c.store_slug == "trusthome", logistics.c.article == "one")
        sales = table_for(SalesOrderLineRecord)
        async with self.db.transaction(write=True) as conn:
            raw = await conn.scalar(select(logistics.c.payload).where(*where))
            snapshot = LogisticsSnapshot.model_validate_json(raw)
            assert snapshot.cohorts is not None
            snapshot = snapshot.model_copy(
                update={
                    "cohorts": snapshot.cohorts.model_copy(update={"retained_units": 0}),
                    "volume_l": Decimal("1"),
                }
            )
            await conn.execute(logistics.update().where(*where).values(payload=snapshot.model_dump_json()))
            await conn.execute(
                sales.update()
                .where(sales.c.store_slug == "trusthome")
                .values(raw_json='{"financial_data":{"cluster_from":"A","cluster_to":"A"}}')
            )
            await conn.execute(
                sales.insert().values(
                    store_slug="trusthome",
                    marketplace="OZON",
                    order_key="other",
                    line_key="1",
                    article="unrelated",
                    scheme="fbo",
                    ordered_at=(self.today - timedelta(days=1)).isoformat() + "T11:00:00+03:00",
                    synced_at=self.now.isoformat(),
                    raw_json='{"financial_data":{"cluster_from":"A","cluster_to":"B"}}',
                )
            )
        tick = Mock(return_value=1000.0)
        self.cache.target_cache.clock = tick
        # When
        row = (await self.get()).json()["rows"][0]
        locality = row["source_values"]["new_product_costs"]["logistics"]["locality"]
        self.assertEqual((locality["local"], locality["nonlocal_count"]), (1, 1))
        self.assertIsNotNone(row["target_price"])
        with patch(
            "app.economics.ozon_new_product_costs.OZON_NEW_PRODUCT_LOGISTICS",
            replace(OZON_NEW_PRODUCT_LOGISTICS, last_mile_estimate=Decimal(45)),
        ):
            self.assertEqual((await self.get()).json()["rows"][0], row)
            tick.return_value += self.cache.refresh_seconds + 1
            self.assertEqual((await self.get()).json()["rows"][0], row)
            await self.cache._refresh_reports()
            adjusted = (await self.get()).json()["rows"][0]
        # Then
        self.assertGreater(adjusted["target_price"], row["target_price"])
        self.assertLess(adjusted["current_roi"], row["current_roi"])
