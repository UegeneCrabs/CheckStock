import asyncio
import gzip
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from httpx import ASGITransport, AsyncClient, MockTransport, Response
from sqlalchemy.exc import TimeoutError as PoolTimeout

from app.application.json_representation import JsonBytes, joined_thread
from app.application.loading_cache import (
    BuildCapacity,
    CacheBusy,
    CacheInvalidated,
    CacheLimits,
    LoadingCache,
)
from app.application.ozon_products_cache import OzonProductsCache
from app.application.ozon_promotions import OzonPromotionsCache, OzonPromotionsService
from app.config import settings
from app.core.constants import (
    INBOUND_SCHEDULE,
    OZON_CABINET,
    OZON_TARIFFS,
    Marketplace,
    OrderSyncStage,
)
from app.core.request_profile import CacheState
from app.dto.agent_query import ReportQuery
from app.dto.identity import User
from app.dto.inbound_supplies import InboundSupply
from app.dto.orders import OrderPeriod, OrderSaveBatch, OrderSyncIssue, OzonCredentials, OzonOrderDayState
from app.dto.ozon_cabinet import (
    OzonBuyoutProduct,
    OzonBuyoutSnapshot,
    OzonCabinetGoals,
    OzonCabinetSave,
    OzonCabinetUpdate,
    OzonProductGoals,
)
from app.dto.ozon_economics import OzonProducts, OzonProductsQuery, OzonReportRequest
from app.dto.ozon_history import OzonChartSettings, OzonHistory, OzonHistoryQuery
from app.dto.ozon_logistics import LogisticsDimensions, LogisticsPeriod
from app.dto.ozon_new_product_costs import OzonFboLocality, OzonNewLogisticsSource, OzonNewProductCosts
from app.dto.ozon_product_list import OzonProductList
from app.dto.ozon_promotions import OzonPromotions
from app.dto.ozon_related import OzonRelatedItem, OzonRelatedProducts
from app.dto.ozon_reports import (
    OzonProfitMetrics,
    OzonProfitQuery,
    OzonProfitReport,
    OzonReportFilters,
    OzonTargetChange,
    OzonTargetConflict,
    OzonTargetSave,
)
from app.dto.ozon_warehouses import OzonWarehouseQuery
from app.dto.stock import StockIncrement
from app.dto.stock_pages import StockTarget
from app.exports.stock_sheet_inbound import summarize
from app.infrastructure import inbound_read_repository
from app.infrastructure.agent_ozon_repository import AgentOzonRepository
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_http import AsyncHttp
from app.infrastructure.async_job_repository import STATES
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.async_turnover_repository import AsyncTurnoverRepository
from app.infrastructure.database import Database
from app.infrastructure.economics_coverage_orm import ozon_order_days
from app.infrastructure.inbound_read_repository import InboundReadRepository
from app.infrastructure.inbound_repository import AsyncSqlAlchemyInboundRepository
from app.infrastructure.orm import (
    FulfillmentRecord,
    FulfillmentStockRecord,
    InboundSupplySnapshotRecord,
    MarketplaceStockRecord,
    MarketplaceWarehouseStockRecord,
    OrmBase,
    SalesOrderLineRecord,
    StockItemRecord,
    SyncHealthRecord,
    UnitEconomics1CProductSettingRecord,
)
from app.infrastructure.ozon_cabinet_orm import OzonCabinetRecord, OzonEconomicsRevisionRecord
from app.infrastructure.ozon_cabinet_repository import OzonCabinetRepository
from app.infrastructure.ozon_economics_repository import OzonEconomicsRepository
from app.infrastructure.ozon_history_repository import OzonHistoryRepository
from app.infrastructure.ozon_list_cache import OzonListCache, calculation_day
from app.infrastructure.ozon_list_revision import ListRevision, OzonListRevisionReader, advance_store_revision
from app.infrastructure.ozon_reports_repository import OzonReportsRepository
from app.infrastructure.ozon_source_revisions import (
    RevisionReport,
    migrate_source_revisions,
    source_revisions_ready,
)
from app.infrastructure.ozon_tariff_catalog import CATALOG
from app.infrastructure.ozon_warehouse_cache import OzonWarehouseCache
from app.infrastructure.ozon_warehouse_repository import OzonWarehouseRepository
from app.infrastructure.stock_repository import SqlAlchemyStockUnitOfWork
from app.main import create_app
from app.ozon.api import OzonApiError
from app.ozon.async_categories import AsyncCategoryReader
from app.ozon.async_related import AsyncRelatedReader
from app.ozon.reference_cache import reference_capacity
from app.ozon.turnover_normalizer import period_turnover
from app.repositories.schema import _migrate_inbound_version
from app.web.json_gzip import OZON_API, OZON_PAGE
from app.web.ozon_cached_response import IdentityResponse
from tests.web.ozon_target_fixture import seed
from tests.web.test_ozon_product_list import product


async def wait_for_background_cache(cache):
    async with asyncio.timeout(5):
        while cache.flights:
            await asyncio.sleep(0.005)


class SettingsCacheTests(unittest.IsolatedAsyncioTestCase):
    database_url = ""

    async def asyncSetUp(self):
        self.now = datetime.now(UTC)
        self.day = calculation_day()
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "settings.db"
        self.reader = AsyncDatabase(url=self.database_url, path=self.path)
        self.writer = AsyncDatabase(url=self.database_url, path=self.path)
        self.addAsyncCleanup(self.reader.close)
        self.addAsyncCleanup(self.writer.close)
        async with self.writer.transaction(write=True) as conn:
            await conn.run_sync(OrmBase.metadata.create_all)
        await seed(self.writer, self.day, self.now)
        self.scopes = {1: ("trusthome",), 2: ("tris",)}
        self.users = {
            f"fixture-{user_id}": User(
                id=user_id,
                full_name=f"Fixture {user_id}",
                login=f"user-{user_id}",
                created_at=self.now,
            )
            for user_id in self.scopes
        }
        config = settings.model_copy(update={"economics_preview_enabled": True, "ozon_json_gzip": True})
        self.enterContext(patch("app.access.economics_preview.settings", config))
        self.enterContext(patch("app.main.settings", config))
        for module in ("ozon_economics", "ozon_reports"):
            self.enterContext(
                patch(
                    f"app.web.routers.{module}.accessible_stores",
                    side_effect=lambda user, _: self.scopes[user.id],
                )
            )
        app = create_app(
            SimpleNamespace(
                identity=SimpleNamespace(user_for_token=lambda token: self.users.get(token.value))
            )
        )
        app.state.async_resources = SimpleNamespace(database=self.reader)
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    async def request(self, method, path, user=1, **kwargs):
        headers = {"Accept": "application/json", "Cookie": f"paketa_session=fixture-{user}"}
        headers.update(kwargs.pop("headers", {}))
        return await self.client.request(method, OZON_API + path, headers=headers, **kwargs)

    # Тест-кейс: доступ и актуальность настроек при чтении из двух соединений.
    async def test_cabinet_projection_and_access(self):
        """Тест-кейс: два кабинета и новая цель. Ожидается совпадение проекций в разрешённой области."""
        # Given
        repository = OzonCabinetRepository(self.writer)
        old = (await repository.settings(("trusthome",)))[0]
        self.assertEqual((await repository.settings(("missing",)))[0].revision, 0)
        goal = OzonCabinetGoals(target_roi_percent=0, target_drr_percent=0)

        # When
        await repository.save(
            OzonCabinetSave(
                store_slug="trusthome",
                change=OzonCabinetUpdate(revision=old.revision, goals=goal),
                user_name="edited",
                saved_at=self.now,
            )
        )
        one = await self.request("GET", "/cabinets/trusthome")
        listing = await self.request("GET", "/cabinets")
        goals = await self.request("GET", "/reports/target-price/settings/trusthome")
        other = await self.request("GET", "/cabinets", user=2)
        self.scopes[1] = ()
        denied = await self.request("GET", "/cabinets/trusthome")

        # Then
        self.assertEqual(one.status_code, 200)
        self.assertEqual(listing.json()["items"][0]["values"], one.json()["values"])
        self.assertEqual(listing.json()["items"][0]["team_commission"]["percent"], 2)
        self.assertEqual(
            goals.json(), {"ok": True, "revision": old.revision + 1, "values": goal.model_dump(mode="json")}
        )
        self.assertEqual([item["store_slug"] for item in other.json()["items"]], ["tris"])
        self.assertEqual(denied.status_code, 403)

    # Тест-кейс: личные настройки графика, отзыв сессии и откат.
    async def test_preferences_do_not_change_store_revision(self):
        """Тест-кейс: запись настроек двух пользователей. Ожидается личная область и атомарность."""
        # Given
        revisions = OzonListRevisionReader(self.reader, None)
        revision = await revisions()
        self.assertIsNone((await self.request("GET", "/history/settings")).json())
        writer = OzonHistoryRepository(self.writer)
        transaction = self.writer.transaction

        @asynccontextmanager
        async def rollback(**kwargs):
            async with transaction(**kwargs) as connection:
                yield connection
                raise RuntimeError("rollback fixture")

        # When
        prefs = OzonChartSettings(enabled=False)
        await writer.save_chart_settings(1, prefs)
        own = await self.request("GET", "/history/settings")
        other = await self.request("GET", "/history/settings", user=2)
        saved = await self.request("PUT", "/history/settings", user=2, json={"enabled": True})
        with patch.object(self.writer, "transaction", rollback), self.assertRaises(RuntimeError):
            await writer.save_chart_settings(1, OzonChartSettings(enabled=True))
        rolled_back = await self.request("GET", "/history/settings")
        self.users.pop("fixture-1")
        signed_out = await self.request("GET", "/history/settings")

        # Then
        self.assertEqual(own.json(), prefs.model_dump(mode="json"))
        self.assertIsNone(other.json())
        self.assertEqual(saved.status_code, 200)
        self.assertTrue((await writer.chart_settings(2)).enabled)
        self.assertEqual(rolled_back.json(), own.json())
        self.assertEqual(signed_out.status_code, 401)
        self.assertEqual(await revisions(), revision)

    # Тест-кейс: запись и ошибка выкупа меняют версию в транзакции.
    async def test_buyout_freshness_and_rollback(self):
        """Тест-кейс: два клиента БД. Ожидается согласованность снапшота, ошибки и ревизии."""
        # Given
        snapshot = OzonBuyoutSnapshot(
            store_slug="trusthome",
            day=self.day,
            period_from=self.day - timedelta(days=OZON_CABINET.default_period_days),
            period_to=self.day - timedelta(days=1),
            observed_at=self.now,
            formula_version=OZON_CABINET.buyout_formula_version,
            state="available",
            products=(OzonBuyoutProduct(article="one", received=5, cancelled=1, percent=0),),
        )
        reader = OzonCabinetRepository(self.reader)
        writer = OzonCabinetRepository(self.writer)
        revisions = OzonListRevisionReader(self.reader, None)
        old = await revisions()

        # When
        await writer.save_buyout(snapshot)
        saved = await revisions()
        with (
            patch(
                "app.infrastructure.ozon_cabinet_repository.advance_store_revision", side_effect=RuntimeError
            ),
            self.assertRaises(RuntimeError),
        ):
            await writer.fail_buyout("trusthome", "transient")
        rolled_back = await revisions()
        after_rollback = await reader.buyouts(("trusthome",), self.day)
        await writer.fail_buyout("trusthome", "transient")
        resolved = await reader.parameters(("trusthome", "tris"), self.day, self.now)

        # Then
        self.assertNotEqual(old, saved)
        self.assertEqual(saved, rolled_back)
        self.assertEqual(after_rollback, (snapshot,))
        self.assertNotEqual(await revisions(), saved)
        buyout = resolved["trusthome"].for_product("one", None, OzonProductGoals()).buyout
        self.assertTrue(buyout.stale)
        self.assertEqual((buyout.actual_percent, buyout.percent, buyout.error), (0, 80, "transient"))
        self.assertEqual(resolved["tris"].for_product("one", None, OzonProductGoals()).buyout.percent, 60)

    # Тест-кейс: готовый JSON тарифов под обычной политикой HTTP-сжатия.
    async def test_static_tariffs_encoding(self):
        """Тест-кейс: разные Accept-Encoding и Range. Ожидается тот же JSON с контролем доступа."""
        # Given
        expected = CATALOG.model_dump(mode="json")

        # When
        identity = await self.request("GET", "/tariffs", headers={"Accept-Encoding": "identity"})
        gzip = await self.request("GET", "/tariffs", headers={"Accept-Encoding": "gzip"})
        ranged = await self.request(
            "GET", "/tariffs", headers={"Accept-Encoding": "gzip", "Range": "bytes=0-5"}
        )
        denied = await self.request("GET", "/tariffs", user=3)

        # Then
        self.assertEqual(identity.json(), expected)
        self.assertEqual(gzip.json(), expected)
        self.assertEqual(gzip.headers["content-encoding"], "gzip")
        self.assertNotIn("content-encoding", ranged.headers)
        self.assertEqual(ranged.json(), expected)
        self.assertEqual(identity.headers["cache-control"], "private, no-store")
        self.assertEqual(denied.status_code, 401)


class ReferenceCacheTests(unittest.IsolatedAsyncioTestCase):
    # Тест-кейс: после истечения интервала категория остаётся доступной до ответа API.
    async def test_category_refresh_keeps_the_published_type(self):
        """Тест-кейс: изменение типа товара. Ожидается один запрос в фоне и замена готового ответа."""
        # Given
        started = asyncio.Event()
        release = asyncio.Event()
        product_calls = 0
        elapsed = 0

        async def upstream(request):
            nonlocal product_calls
            if request.url.path == OZON_TARIFFS.category_tree_path:
                return Response(
                    200,
                    json={
                        "result": [
                            {"type_id": 1, "type_name": "Первый"},
                            {"type_id": 2, "type_name": "Второй"},
                        ]
                    },
                )
            product_calls += 1
            if product_calls > 1:
                started.set()
                await release.wait()
            return Response(200, json={"items": [{"offer_id": "one", "type_id": product_calls}]})

        http = AsyncClient(transport=MockTransport(upstream))
        self.addAsyncCleanup(http.aclose)
        reader = AsyncCategoryReader(AsyncHttp(http), reference_capacity())
        self.addAsyncCleanup(reader.close)
        reader._products.clock = lambda: elapsed
        credentials = OzonCredentials("client", "first")
        await reader.product("trusthome", credentials, "one")
        # When
        elapsed = reader._products.limits.ttl + 1
        stale = await reader.product("trusthome", credentials, "one")
        await asyncio.wait_for(started.wait(), 2)
        repeats = await asyncio.gather(*(reader.product("trusthome", credentials, "one") for _ in range(5)))
        release.set()
        await asyncio.gather(*reader._refreshes.values())
        updated = await reader.product("trusthome", credentials, "one")
        # Then
        self.assertEqual(stale.type_name, "Первый")
        self.assertEqual([item.type_name for item in repeats], ["Первый"] * 5)
        self.assertEqual((updated.type_name, product_calls), ("Второй", 2))

    # Тест-кейс: фоновое чтение акций и обязательная свежая проверка перед записью.
    async def test_promotions_refresh_keeps_the_published_result(self):
        """Тест-кейс: обновление списка после интервала. Ожидаются старый ответ и один фоновый вызов."""
        # Given
        cache = OzonPromotionsCache(BuildCapacity(1, 2))
        self.addCleanup(cache.close)
        started = asyncio.Event()
        release = asyncio.Event()
        elapsed = 0
        client = SimpleNamespace(product_id=AsyncMock(side_effect=(1, 2)), actions=AsyncMock())
        catalog = OzonRelatedProducts(items=(OzonRelatedItem(article="one", name="Один"),))
        service = OzonPromotionsService(
            client, AsyncMock(return_value=catalog), cache, "fixture", lambda: datetime.now(UTC)
        )

        async def actions():
            if client.actions.await_count == 2:
                started.set()
                await release.wait()
            return ()

        client.actions.side_effect = actions
        # When
        with patch("app.application.ozon_promotions.monotonic", side_effect=lambda: elapsed):
            await service.promotions("one")
            elapsed = settings.ozon_promotions_cache_seconds + 1
            stale = await service.promotions("one")
            await asyncio.wait_for(started.wait(), 2)
            again = await service.promotions("one")
            release.set()
            await asyncio.gather(*cache.refreshes.values())
            ready = await service.promotions("one")
            forced = await service.for_product("one", 3)
        # Then
        self.assertEqual(
            (stale.product_id, again.product_id, ready.product_id, forced.product_id), (1, 1, 2, 3)
        )
        self.assertEqual(client.actions.await_count, 3)

    # Тест-кейс: полоса занятого магазина оставляет сетевой слот другим справочникам.
    async def test_waiting_category_leaves_network_slot_free(self):
        """Тест-кейс: четыре разные категории одного магазина. Ожидается независимый ответ Related."""
        # Given
        entered = asyncio.Event()
        release = asyncio.Event()
        category_calls = []

        async def upstream(request):
            if request.url.path == OZON_TARIFFS.category_tree_path:
                return Response(200, json={"result": [{"type_id": 1, "type_name": "Тип"}]})
            offers = json.loads(request.content)["offer_id"]
            if "related" not in offers:
                category_calls.extend(offers)
                entered.set()
                await release.wait()
            return Response(200, json={"items": [{"offer_id": key, "type_id": 1} for key in offers]})

        http = AsyncClient(transport=MockTransport(upstream))
        self.addAsyncCleanup(http.aclose)
        capacity = BuildCapacity(2, 6, queue_seconds=2, build_seconds=2)
        categories = AsyncCategoryReader(AsyncHttp(http), capacity)
        related = AsyncRelatedReader(AsyncHttp(http), capacity)
        self.addAsyncCleanup(categories.close)
        self.addAsyncCleanup(related.close)
        credentials = OzonCredentials("client", "fixture")

        # When
        requests = [
            asyncio.create_task(categories.product("trusthome", credentials, str(index)))
            for index in range(4)
        ]
        try:
            await entered.wait()
            async with asyncio.timeout(1):
                while capacity.accepted < 4:
                    await asyncio.sleep(0)
                product = await related.load("tris", credentials, ("related",))
            blocked = tuple(category_calls)
        finally:
            release.set()
            await asyncio.gather(*requests, return_exceptions=True)

        # Then
        self.assertEqual(len(blocked), 1)
        self.assertEqual(product.items[0].offer_id, "related")
        self.assertEqual(capacity.peak, 2)
        self.assertEqual(capacity.accepted, 0)

    # Тест-кейс: единая загрузка категории, изоляция доступов и повторное чтение.
    async def test_parallel_category_and_credentials(self):
        """Тест-кейс: десять читателей одной категории. Ожидается один вызов на загрузку и независимые ключи."""
        # Given
        pending = asyncio.Event()
        started = asyncio.Event()
        calls = []

        async def upstream(request):
            calls.append(request.url.path)
            if request.url.path == OZON_TARIFFS.category_tree_path:
                return Response(200, json={"result": [{"type_id": 1, "type_name": "Тип"}]})
            started.set()
            await pending.wait()
            return Response(200, json={"items": [{"offer_id": "one", "type_id": 1}]})

        http = AsyncClient(transport=MockTransport(upstream))
        self.addAsyncCleanup(http.aclose)
        reader = AsyncCategoryReader(AsyncHttp(http), reference_capacity())
        self.addAsyncCleanup(reader.close)
        credentials = OzonCredentials("client", "first")

        # When
        users = [asyncio.create_task(reader.product("trusthome", credentials, "one")) for _ in range(10)]
        await started.wait()
        users[0].cancel()
        pending.set()
        results = await asyncio.gather(*users, return_exceptions=True)
        repeat = await reader.products("trusthome", credentials, ("one",))
        initial_calls = len(calls)
        await reader.products("trusthome", OzonCredentials("client", "rotated"), ("one",))
        await reader.products("tris", credentials, ("one",))

        # Then
        self.assertIsInstance(results[0], asyncio.CancelledError)
        self.assertTrue(all(item.type_name == "Тип" for item in results[1:]))
        self.assertEqual(initial_calls, 2)
        self.assertEqual(repeat[0].type_name, "Тип")
        self.assertEqual(len(calls), 6)

    # Тест-кейс: частичный ответ о связанных товарах и истечение TTL.
    async def test_related_does_not_store_partial_offers(self):
        """Тест-кейс: пропуск артикула, затем полные данные. Ожидаются повтор и последующие HIT."""
        # Given
        calls = 0
        clock = 0

        def upstream(request):
            nonlocal calls
            calls += 1
            offers = json.loads(request.content)["offer_id"]
            return Response(
                200,
                json={"items": [{"offer_id": key, "model_info": {"model_id": 1}} for key in offers[:calls]]},
            )

        http = AsyncClient(transport=MockTransport(upstream))
        self.addAsyncCleanup(http.aclose)
        reader = AsyncRelatedReader(AsyncHttp(http), reference_capacity())
        self.addAsyncCleanup(reader.close)
        reader._products.clock = lambda: clock
        credentials = OzonCredentials("client", "fixture")

        # When
        partial = await reader.load("trusthome", credentials, ("b", "a"))
        complete = await reader.load("trusthome", credentials, ("a", "b"))
        warm = await reader.load("trusthome", credentials, ("b", "a"))
        clock += reader._products.limits.ttl + 1
        expired = await reader.load("trusthome", credentials, ("b", "a"))
        self.assertIs(expired, complete)
        await wait_for_background_cache(reader._products)

        # Then
        self.assertEqual(len(partial.items), 1)
        self.assertEqual(len(complete.items), 2)
        self.assertIs(complete, warm)
        self.assertEqual(expired, complete)
        self.assertEqual(calls, 3)

    # Тест-кейс: общий лимит справочников и восстановление после ошибки Seller API.
    async def test_reference_capacity_and_failed_response(self):
        """Тест-кейс: заполненная очередь и ответ 403. Ожидается контролируемый отказ и повторная загрузка."""
        # Given
        entered = asyncio.Event()
        release = asyncio.Event()
        rejected = True

        async def upstream(request):
            offers = json.loads(request.content)["offer_id"]
            if offers == ["one"]:
                entered.set()
                await release.wait()
            if rejected:
                return Response(403, json={"message": "fixture"})
            return Response(200, json={"items": [{"offer_id": key} for key in offers]})

        http = AsyncClient(transport=MockTransport(upstream))
        self.addAsyncCleanup(http.aclose)
        capacity = BuildCapacity(1, 1, queue_seconds=0.1, build_seconds=5)
        categories = AsyncCategoryReader(AsyncHttp(http), capacity)
        related = AsyncRelatedReader(AsyncHttp(http), capacity)
        self.addAsyncCleanup(categories.close)
        self.addAsyncCleanup(related.close)
        credentials = OzonCredentials("client", "fixture")

        # When
        running = asyncio.create_task(related.load("trusthome", credentials, ("one",)))
        await entered.wait()
        queued = asyncio.create_task(related.load("trusthome", credentials, ("two",)))
        async with asyncio.timeout(1):
            while capacity.accepted < 2:
                await asyncio.sleep(0)
        with self.assertRaises(CacheBusy):
            await categories.product("tris", credentials, "three")
        with self.assertRaises(TimeoutError):
            await queued
        release.set()
        with self.assertRaises(OzonApiError):
            await running
        rejected = False
        result = await related.load("trusthome", credentials, ("one",))

        # Then
        self.assertEqual(result.items[0].offer_id, "one")
        self.assertEqual(capacity.peak, 1)
        self.assertEqual(capacity.accepted, 0)


async def edit(path, operation):
    database = AsyncDatabase(url="", path=Path(path))
    try:
        if operation == "cabinet":
            await OzonCabinetRepository(database).save(
                OzonCabinetSave(
                    store_slug="a",
                    change=OzonCabinetUpdate(revision=0, goals=OzonCabinetGoals(target_roi_percent=61)),
                    user_name="local",
                    saved_at=datetime.now(UTC),
                )
            )
        else:
            repo = OzonReportsRepository(database)
            saved = await repo.targets(("a",))
            current = saved.get(("a", "one"))
            await repo.save_target(
                OzonTargetSave(
                    store_slug="a",
                    change=OzonTargetChange(
                        article="one",
                        revision=current.revision if current else "",
                        target_roi_percent=42 if operation == "set" else None,
                    ),
                    user_id=1,
                    user_name="local",
                    saved_at=datetime.now(UTC),
                )
            )
    finally:
        await database.close()


class FullCacheTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.day = calculation_day()
        self.version = ListRevision((), None)

        async def revision():
            return self.version

        config = settings.model_copy(
            update={
                "ozon_json_gzip": True,
                "ozon_full_cache_enabled": True,
                "ozon_list_cache_enabled": True,
                "ozon_full_cache_seconds": 120,
                "ozon_detail_cache_seconds": 120,
                "ozon_dimensions_retry": 10,
                "ozon_list_cache_slots": 1,
                "json_gzip_min_bytes": 0,
            }
        )
        self.service = OzonListCache(config, revision, lambda: self.day)
        self.standard = OzonProductsCache(
            1800,
            asyncio.create_task,
            revision=self.service.revision,
            limits=replace(self.service.cache.limits, ttl=0),
            capacity=self.service.capacity,
            entry_limit=40 << 20,
        )
        self.addAsyncCleanup(self.service.close)
        self.addAsyncCleanup(self.standard.pending.close)
        self.addCleanup(self.standard.close)
        self.scope = ("a", "b")
        self.extra_costs = None
        self.roi = Decimal("36.75")

        async def report(resources, q, *, custom=False, list_only=False, today=None):
            rows = []
            for store in q.stores:
                if q.article not in ("", "one"):
                    continue
                row = product(store, partial=False)
                current = row.current_economics.model_copy(update={"day_profit": Decimal("-12.77")})
                ads = row.advertising.model_copy(update={"spend": 42.24})
                period = row.economics_7d.model_copy(update={"roi": float(self.roi), "margin": 18.5})
                rows.append(
                    row.model_copy(
                        update={
                            "current_economics": current,
                            "advertising": ads,
                            "economics_7d": period,
                            "new_product_costs": self.extra_costs,
                        }
                    )
                )
            return OzonProducts(
                products=tuple(rows),
                period_mode="custom" if custom else "preset",
                period_days=(q.period_to - q.period_from).days + 1,
                period_from=q.period_from,
                period_to=q.period_to,
                last_complete_day=self.day - timedelta(days=1),
            )

        self.report = report
        self.load = AsyncMock(side_effect=report)
        self.enterContext(patch("app.web.routers.ozon_economics.load_products", self.load))
        self.enterContext(patch("app.web.routers.ozon_economics.require_preview"))
        self.enterContext(
            patch("app.web.routers.ozon_economics.accessible_stores", side_effect=lambda *a: self.scope)
        )
        self.enterContext(patch("app.main.settings", config))
        user = SimpleNamespace(is_active=True, id=1, full_name="local")
        app = create_app(
            SimpleNamespace(
                identity=SimpleNamespace(
                    user_for_token=Mock(side_effect=lambda token: user if token.value == "local" else None)
                )
            )
        )
        app.state.async_resources = SimpleNamespace(
            ozon_products_cache=self.standard, ozon_list_cache=self.service
        )
        self.client = AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test", cookies={"paketa_session": "local"}
        )
        self.addAsyncCleanup(self.client.aclose)

    async def get(self, query="", *, encoding="gzip", page=False):
        return await self.client.get(
            (OZON_PAGE + "?data=1&" if page else OZON_API + "?") + query,
            headers={"Accept-Encoding": encoding},
        )

    # Тест-кейс: клиент identity получает длинное тело уже собранного отчёта.
    async def test_gzip_only_and_identity_share_one_financial_build(self):
        """Тест-кейс: прогретый gzip-only отчёт. Ожидается полное identity-тело без повторной сборки."""
        # Given
        self.service.identity_limit = 1

        # When
        compressed = await self.get("store=a", encoding="gzip")
        identity = await self.get("store=a", encoding="identity")

        # Then
        self.assertEqual((compressed.status_code, identity.status_code), (200, 200))
        self.assertEqual(compressed.headers["content-encoding"], "gzip")
        self.assertNotIn("content-encoding", identity.headers)
        self.assertEqual(int(identity.headers["content-length"]), len(identity.content))
        self.assertEqual(identity.content, compressed.content)
        self.assertLess(self.service.full_cache.stats.size, len(identity.content))
        self.load.assert_awaited_once()

    # Тест-кейс: медленный identity-клиент, переполнение и отмена.
    async def test_identity_stream_slot_survives_slow_send_and_releases_on_abort(self):
        """Тест-кейс: занята выдача identity. Ожидается 503 и восстановление после отмены."""
        # Given
        raw = b'["ozon"]' * 100_000
        encoded = JsonBytes(b"", gzip.compress(raw), len(raw))
        capacity = BuildCapacity(1, 0)
        scope = {"type": "http", "asgi": {"spec_version": "2.4"}}
        entered = asyncio.Event()
        prevent_completion = asyncio.Event()
        receive = AsyncMock()

        async def hold_chunk(message):
            if message["type"] == "http.response.body" and message["more_body"]:
                entered.set()
                await prevent_completion.wait()

        # When
        first = asyncio.create_task(IdentityResponse(encoded, capacity, {})(scope, receive, hold_chunk))
        await asyncio.wait_for(entered.wait(), 2)
        rejected = AsyncMock()
        await IdentityResponse(encoded, capacity, {})(scope, receive, rejected)
        first.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await first
        succeeded = AsyncMock()
        await IdentityResponse(encoded, capacity, {})(scope, receive, succeeded)

        # Then
        self.assertEqual(rejected.await_args_list[0].args[0]["status"], 503)
        self.assertEqual(succeeded.await_args_list[0].args[0]["status"], 200)
        chunks = [event.args[0]["body"] for event in succeeded.await_args_list[1:]]
        self.assertEqual(b"".join(chunks), raw)
        self.assertLess(max(map(len, chunks)), len(raw))
        self.assertEqual((capacity.active, capacity.accepted, capacity.peak), (0, 0, 1))

    # Тест-кейс: несжатый прямой отчёт формируется только после допуска представления.
    async def test_uncompressed_bypass_reserves_send_capacity_before_business_work(self):
        """Тест-кейс: все слоты выдачи заняты. Ожидается 503 до запуска расчёта."""
        # Given
        self.service.full_enabled = False
        self.service.identity_streams = BuildCapacity(1, 0)
        # When
        async with self.service.identity_streams.slot():
            rejected = await self.get("store=a", encoding="identity")
            self.load.assert_not_awaited()
        forbidden = await self.get("store=a", encoding="*;q=0")
        ok = await self.get("store=a", encoding="identity")
        # Then
        self.assertEqual((rejected.status_code, forbidden.status_code, ok.status_code), (503, 406, 200))
        self.load.assert_awaited_once()

    # Тест-кейс: кеш акций учитывает ключ credentials, неполные данные и вес записи.
    async def test_promotion_weight_and_partial_publication(self):
        """Тест-кейс: одна полная, одна частичная и одна oversized запись. Ожидается только полный HIT."""
        # Given
        cache = OzonPromotionsCache(BuildCapacity(1, 0))
        full = OzonPromotions(product_id=1, items=(), complete=True, checked_at=datetime.now(UTC))
        ordinary, partial, excessive = ("scope-a", "one"), ("scope-b", "one"), ("scope-a", "big")
        cache.loading.update({key: True for key in (ordinary, partial, excessive)})
        # When
        await cache.publish(ordinary, full)
        await cache.publish(partial, full.model_copy(update={"complete": False}))
        with patch("app.application.ozon_promotions.reference_weight", return_value=1 << 20):
            await cache.publish(excessive, full)
        # Then
        self.assertIs(cache.ready(ordinary), full)
        self.assertIsNone(cache.ready(partial))
        self.assertIsNone(cache.ready(excessive))
        self.assertGreater(cache.stats.size, 0)
        self.assertEqual(cache.stats.oversized, 1)
        cache.invalidate(ordinary)
        self.assertEqual(cache.stats.size, 0)

    # Тест-кейс: адресная карточка и очередь полных запросов при выключенном HTTP-кеше.
    async def test_uncached_admission_keeps_addressed_slot_available(self):
        """Тест-кейс: занята тяжёлая полоса. Ожидается ответ карточки и отказ тяжёлому запросу."""
        # Given
        self.service.full_enabled = False
        self.service.enabled = False
        self.service.capacity.queue_seconds = 0.02

        # When
        async with self.service.capacity.slot():
            card = await self.get("store=a&article=one")
            full = await self.get("store=a")
            listing = await self.client.get(OZON_API + "/products")
        recovered = await self.get("store=a")
        effects = self.load.side_effect
        self.load.side_effect = PoolTimeout()
        overloaded = await self.get()
        self.load.side_effect = effects
        standard = await self.get()

        # Then
        self.assertEqual(card.status_code, 200)
        self.assertEqual((full.status_code, listing.status_code), (503, 503))
        self.assertEqual((overloaded.status_code, overloaded.headers.get("retry-after")), (503, "1"))
        self.assertEqual((recovered.status_code, standard.status_code), (200, 200))
        self.assertEqual(self.service.addressed.peak, 1)
        self.assertEqual((self.service.capacity.accepted, self.service.addressed.accepted), (0, 0))

    # Тест-кейс: предел одной области и обслуживание другой области в общей очереди.
    async def test_scope_limit_preserves_fifo_for_other_stores(self):
        """Тест-кейс: много запросов первого магазина. Ожидается FIFO принятых задач и отказ избытку."""
        # Given
        capacity = BuildCapacity(1, 4, scope_limit=2, queue_seconds=2)
        order = []

        async def job(name, store):
            async with capacity.slot(scope=(store,)):
                order.append(name)

        # When
        async with capacity.slot(scope=("a",)):
            first = asyncio.create_task(job("first", "a"))
            async with asyncio.timeout(1):
                while capacity.accepted < 2:
                    await asyncio.sleep(0)
            with self.assertRaises(CacheBusy):
                await job("rejected", "a")
            second = asyncio.create_task(job("second", "b"))
            third = asyncio.create_task(job("third", "b"))
            async with asyncio.timeout(1):
                while capacity.accepted < 4:
                    await asyncio.sleep(0)
        await asyncio.gather(first, second, third)

        # Then
        self.assertEqual(order, ["first", "second", "third"])
        self.assertEqual((capacity.peak, capacity.accepted, capacity.rejected), (1, 0, 1))

    # Тест-кейс: пустая статусная пачка заказов меняет покрытие и поколение готовой карточки.
    async def test_order_status_invalidates_cached_report(self):
        """Тест-кейс: ошибка, откат и восстановление. Ожидается публикация актуального покрытия."""
        # Given
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "orders.db"
        url = getattr(self, "database_url", "")
        reader = AsyncDatabase(url=url, path=path)
        writer = AsyncDatabase(url=url, path=path)
        self.addAsyncCleanup(reader.close)
        self.addAsyncCleanup(writer.close)
        async with writer.transaction(write=True) as conn:
            await conn.run_sync(OrmBase.metadata.create_all)
        revisions = OzonListRevisionReader(reader, None)
        self.service._read = revisions
        options = "store=a&article=one"
        end = self.day - timedelta(days=1)
        batch = OrderSaveBatch(
            store_slug="a",
            lines=(),
            incremental=True,
            attempted_at=datetime.now(UTC),
            period=OrderPeriod(start=end, end=self.day),
        )
        issue = OrderSyncIssue(stage=OrderSyncStage.CREDENTIALS, error_type="test", message="fixture")
        failure = batch.model_copy(update={"errors": (issue,)})
        entered = asyncio.Event()
        resume = asyncio.Event()
        pause = False

        async def report(resources, query, **kwargs):
            nonlocal pause
            result = await self.report(resources, query, **kwargs)
            data = await AsyncTurnoverRepository(reader).load(query, today=self.day)
            p = result.products[0]
            coverage = period_turnover(
                data, p.store_slug, p.article, query.period_from, query.period_to
            ).coverage
            if pause:
                pause = False
                entered.set()
                await resume.wait()
            return result.model_copy(
                update={
                    "products": (
                        p.model_copy(
                            update={
                                "economics_7d": p.economics_7d.model_copy(
                                    update={"turnover_coverage": coverage}
                                )
                            }
                        ),
                    )
                }
            )

        def stale(response):
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()["product"]["economics_7d"]["turnover_coverage"]["stale"]

        self.load.side_effect = report
        orders = AsyncOrdersRepository(writer)
        await orders.save(batch)
        before = await revisions()
        # When
        self.assertFalse(stale(await self.get(options)))
        self.assertFalse(stale(await self.get(options)))
        self.assertEqual(self.load.await_count, 1)
        with patch(
            "app.infrastructure.async_orders_repository.advance_store_revision", side_effect=RuntimeError
        ):
            with self.assertRaises(RuntimeError):
                await orders.save(failure)
        self.assertEqual(before, await revisions())
        self.assertFalse(stale(await self.get(options)))

        await orders.save(failure)
        after = await revisions()
        self.assertNotEqual(before, after)
        self.assertFalse(stale(await self.get(options)))
        await wait_for_background_cache(self.service.detail_cache)
        self.assertTrue(stale(await self.get(options)))
        await orders.save(
            failure.model_copy(update={"attempted_at": batch.attempted_at + timedelta(seconds=1)})
        )
        self.assertEqual(after, await revisions())

        self.service.invalidate_store("a")
        pause = True
        pending = await self.get(options)
        try:
            await asyncio.wait_for(entered.wait(), 10)
            await orders.save(
                batch.model_copy(update={"attempted_at": batch.attempted_at + timedelta(seconds=2)})
            )
        finally:
            resume.set()
            await wait_for_background_cache(self.service.detail_cache)
        # Then
        self.assertNotEqual(after, await revisions())
        self.assertTrue(stale(pending))
        self.assertTrue(stale(await self.get(options)))
        await wait_for_background_cache(self.service.detail_cache)
        self.assertFalse(stale(await self.get(options)))
        self.assertEqual(self.load.await_count, 4)

    # Тест-кейс: все шесть форм отчёта, права и сохранность числового контракта.
    async def test_contract(self):
        """Тест-кейс: API и data=1. Ожидается идентичный JSON с ненулевой доходностью на HIT."""
        # Given
        dates = "date_from=2026-11-20&date_to=2026-11-26"
        cases = (
            "",
            dates,
            "store=a",
            "store=a&" + dates,
            "store=a&article=one",
            "article=one&store=a&" + dates,
        )
        for query in cases:
            # When
            cold = await self.get(query)
            with (
                patch("gzip.compress", side_effect=AssertionError),
                patch("pydantic.TypeAdapter.dump_json", side_effect=AssertionError),
            ):
                hit = await self.get("&".join(reversed(query.split("&"))), encoding="identity", page=True)
            # Then
            self.assertEqual((cold.status_code, hit.status_code), (200, 200))
            self.assertEqual(cold.content, hit.content)
            row = hit.json()["product"] if "article" in query else hit.json()["products"][0]
            self.assertEqual(float(row["economics_7d"]["roi"]), 36.75)
            self.assertEqual(row["economics_7d"]["margin"], 18.5)
            self.assertEqual(row["current_economics"]["day_profit"], "-12.77")
            self.assertEqual(float(row["advertising"]["spend"]), 42.24)
            self.assertEqual(hit.headers["cache-control"], "private, no-store")
            self.assertIn("Accept-Encoding", hit.headers["vary"])
            self.assertEqual(int(hit.headers["content-length"]), len(hit.content))
            self.assertLess(int(cold.headers["content-length"]), len(hit.content))
        self.assertEqual(self.load.await_count, 6)
        self.assertEqual((await self.get("store=b&article=one")).json()["product"]["store_slug"], "b")
        self.scope = ("b",)
        self.assertEqual((await self.get("store=a&article=one")).status_code, 403)
        self.assertEqual(len((await self.get()).json()["products"]), 1)
        self.assertEqual((await self.get("article=one")).status_code, 403)
        self.assertEqual((await self.get("period_days=0")).status_code, 422)
        self.assertEqual((await self.get("store=b", encoding="*;q=0")).status_code, 406)
        for _ in range(2):
            self.assertEqual((await self.get("store=b&article=missing")).status_code, 404)
        self.service.full_enabled = False
        prev = self.load.await_count
        for _ in range(2):
            await self.get("store=b&article=one")
        self.assertEqual(self.load.await_count - prev, 2)

    # Тест-кейс: изменение поколения и отключение клиента во время сборки карточки.
    async def test_card_wait_and_generation(self):
        """Тест-кейс: десять читателей. Ожидается одна новая сборка после смены версии."""
        # Given
        entered = asyncio.Event()
        resume = asyncio.Event()

        async def blocked(*args, **kwargs):
            result = await self.report(*args, **kwargs)
            if not entered.is_set():
                entered.set()
                await resume.wait()
            return result

        self.load.side_effect = blocked
        # When
        tasks = [asyncio.create_task(self.get("store=a&article=one")) for _ in range(10)]
        await asyncio.wait_for(entered.wait(), 3)
        tasks[0].cancel()
        self.version = ListRevision((), None, (("a", "new"),))
        self.roi = Decimal("54.25")
        resume.set()
        first, *rest = await asyncio.gather(*tasks, return_exceptions=True)
        # Then
        self.assertIsInstance(first, asyncio.CancelledError)
        for response in rest:
            self.assertEqual(float(response.json()["product"]["economics_7d"]["roi"]), 54.25)
        self.assertEqual(self.load.await_count, 2)
        self.day += timedelta(days=1)
        await self.get("store=a&article=one")
        self.assertEqual(self.load.await_count, 3)

    # Тест-кейс: повтор получения габаритов после короткого TTL.
    async def test_dimensions_retry(self):
        """Тест-кейс: временная ошибка габаритов. Ожидается сохранение null и повтор через десять секунд."""
        # Given
        self.extra_costs = OzonNewProductCosts(
            logistics=OzonNewLogisticsSource(
                locality=OzonFboLocality(period=LogisticsPeriod.for_day(self.day))
            )
        )
        lookup = AsyncMock(
            side_effect=[
                ValueError(),
                (LogisticsDimensions(offer_id="one", depth=100, width=100, height=100, dimension_unit="mm"),),
            ]
        )
        now = 0
        self.service.detail_cache.clock = lambda: now
        with patch(
            "app.web.routers.ozon_economics.ozon_logistics_client",
            return_value=SimpleNamespace(dimensions=lookup),
        ):
            # When
            first = await self.get("store=a&article=one")
            now = 9
            repeat = await self.get("store=a&article=one")
            now = 10
            still_ready = await self.get("store=a&article=one")
            self.assertEqual(still_ready.content, first.content)
            await wait_for_background_cache(self.service.detail_cache)
            recovered = await self.get("store=a&article=one")
            now = 21
            warm = await self.get("store=a&article=one")
        # Then
        self.assertEqual(first.content, repeat.content)
        self.assertIsNone(first.json()["product"]["new_product_costs"]["logistics"]["volume_l"])
        self.assertEqual(
            Decimal(recovered.json()["product"]["new_product_costs"]["logistics"]["volume_l"]), 1
        )
        self.assertEqual(recovered.content, warm.content)
        self.assertEqual(lookup.await_count, 2)

    # Тест-кейс: изменение кабинета и сброс целей в другом процессе.
    async def test_committed_store_versions(self):
        """Тест-кейс: транзакционные версии. Ожидается обновление затронутых выборок и откат при конфликте."""
        # Given
        with tempfile.TemporaryDirectory() as tmp:
            db = AsyncDatabase(url="", path=Path(tmp) / "test.db")
            try:
                tables = (
                    STATES,
                    table_for(OzonEconomicsRevisionRecord),
                    table_for(InboundSupplySnapshotRecord),
                    table_for(OzonCabinetRecord),
                    table_for(UnitEconomics1CProductSettingRecord),
                )
                async with db.engine.begin() as conn:
                    for table in tables:
                        await conn.run_sync(table.create)
                read = OzonListRevisionReader(db, None)
                self.service._read = read

                async def business(*args, **kwargs):
                    goals = await OzonReportsRepository(db).targets(("a",))
                    row = goals.get(("a", "one"))
                    cabinet = (await OzonCabinetRepository(db).settings(("a",)))[0]
                    self.roi = Decimal(
                        str((row and row.target_roi_percent) or cabinet.values.goals.target_roi_percent)
                    )
                    return await self.report(*args, **kwargs)

                self.load.side_effect = business
                paths = ("store=b", "store=a&article=one", "period_days=14", "")
                for q in paths:
                    await self.get(q)
                other_version = (await self.get(paths[0])).headers["x-ozon-report-version"]
                # When
                for operation, expected in (("cabinet", 61), ("set", 42), ("reset", 61)):
                    count = self.load.await_count
                    await asyncio.to_thread(
                        subprocess.run,
                        [sys.executable, "-m", "tests.web.test_ozon_full_cache", str(db.path), operation],
                        check=True,
                    )
                    await self.service._refresh_reports()
                    self.assertEqual(
                        (await self.get(paths[0])).headers["x-ozon-report-version"], other_version
                    )
                    for q in paths[1:]:
                        res = await self.get(q)
                        if "article" in q:
                            await wait_for_background_cache(self.service.detail_cache)
                            res = await self.get(q)
                        item = res.json()["product"] if "article" in q else res.json()["products"][0]
                        self.assertEqual(float(item["economics_7d"]["roi"]), expected)
                    self.assertEqual(self.load.await_count, count + 3)
                # Then
                rev = await read()
                bad = OzonTargetSave(
                    store_slug="a",
                    change=OzonTargetChange(article="one", revision="obsolete", target_roi_percent=20),
                    user_id=1,
                    user_name="local",
                    saved_at=datetime.now(UTC),
                )
                with self.assertRaises(OzonTargetConflict):
                    await OzonReportsRepository(db).save_target(bad)
                saved = (await OzonReportsRepository(db).targets(("a",)))[("a", "one")]
                changed = bad.model_copy(
                    update={"change": bad.change.model_copy(update={"revision": saved.revision})}
                )
                with (
                    patch(
                        "app.infrastructure.ozon_reports_repository.advance_store_revision",
                        side_effect=RuntimeError,
                    ),
                    self.assertRaises(RuntimeError),
                ):
                    await OzonReportsRepository(db).save_target(changed)
                self.assertEqual((await OzonReportsRepository(db).targets(("a",)))[("a", "one")], saved)
                self.assertEqual(await read(), rev)
            finally:
                await db.close()

    # Тест-кейс: общий слот при фоновом обновлении, HIT карточки и аналогичный MISS.
    async def test_background_refresh_and_lightweight(self):
        """Тест-кейс: legacy refresh и холодный список. Ожидается один активный loader и немедленный HIT."""
        # Given
        await self.get("store=a&article=one")
        self.service.capacity.limit = 3
        q = OzonReportRequest().query(self.scope)
        entered, release = asyncio.Event(), asyncio.Event()

        async def background(query):
            entered.set()
            await release.wait()
            return await self.report(None, query)

        # When
        refresh = asyncio.create_task(self.standard.refresh(q, background))
        await asyncio.wait_for(entered.wait(), 2)
        light = asyncio.create_task(self.client.get(OZON_API + "/products?store=a"))
        full = asyncio.create_task(self.get("store=b"))
        try:
            async with asyncio.timeout(2):
                while self.service.capacity.accepted < 3:
                    await asyncio.sleep(0)
            cached = await self.get("store=a&article=one")
            self.assertEqual(self.load.await_count, 1)
        finally:
            release.set()
        await refresh
        # Then
        self.assertEqual([res.status_code for res in await asyncio.gather(light, full)], [200, 200])
        self.assertEqual(cached.status_code, 200)
        self.assertEqual(self.service.capacity.peak, 1)
        self.assertEqual((self.service.full_cache.entries, self.service.detail_cache.entries), (1, 1))

    # Тест-кейс: синхронный участок вернул результат уже за пределами дедлайна.
    async def test_late_value_is_not_published(self):
        """Тест-кейс: CPU завершил работу после дедлайна. Ожидается пропуск публикации."""
        # Given
        gate = BuildCapacity(1, 0, build_seconds=0)
        cache = LoadingCache(
            CacheLimits(slots=1, queue=0, waiters=1, ttl=20, entries=1, bytes=20, entry_bytes=20),
            len,
            capacity=gate,
        )
        self.addAsyncCleanup(cache.close)
        # When
        with self.assertRaises(TimeoutError):
            await cache.get_or_load("late", frozenset(), AsyncMock(return_value=b"value"))
        # Then
        self.assertIsNone(cache.get("late"))
        self.assertEqual(gate.build_timeouts, 1)

    # Тест-кейс: таймаут очереди и отказ перегруженной очереди.
    async def test_queue_timeout(self):
        """Тест-кейс: свободного слота нет. Ожидается таймаут очереди без запуска второго loader."""
        # Given
        gate = BuildCapacity(1, 1, queue_seconds=0.02, build_seconds=2)
        # When
        async with gate.slot():
            with self.assertRaises(TimeoutError):
                async with gate.slot():
                    self.fail("unexpected slot")
        # Then
        self.assertEqual((gate.queue_timeouts, gate.build_timeouts, gate.active, gate.accepted), (1, 0, 0, 0))

    # Тест-кейс: занятый слот, отмена потока компрессии и предел очереди у разных кешей.
    async def test_shared_capacity_timeout(self):
        """Тест-кейс: сборка превысила лимит в потоке. Ожидается удержание слота до выхода потока."""
        # Given
        gate = BuildCapacity(1, 1, build_seconds=0.1, queue_seconds=2)
        limits = CacheLimits(slots=1, waiters=12, queue=4, ttl=120, entries=5, bytes=100, entry_bytes=100)
        one = LoadingCache(limits, len, capacity=gate)
        two = LoadingCache(limits, len, capacity=gate)
        self.addAsyncCleanup(one.close)
        self.addAsyncCleanup(two.close)
        await two.get_or_load("hot", frozenset(), AsyncMock(return_value=b"ready"))
        worker = threading.Event()
        release = threading.Event()
        second = asyncio.Event()

        def blocking():
            worker.set()
            release.wait(3)
            return b"old"

        async def slow():
            return await joined_thread(blocking)

        async def fast():
            second.set()
            return b"other"

        # When
        first = asyncio.create_task(one.get_or_load("long", frozenset(), slow))
        try:
            self.assertTrue(await asyncio.to_thread(worker.wait, 2))
            queued = asyncio.create_task(two.get_or_load("later", frozenset(), fast))
            while gate.accepted != 2:
                await asyncio.sleep(0)
            with self.assertRaises(CacheBusy):
                await two.get_or_load("excess", frozenset(), fast)
            self.assertEqual((await two.get_or_load("hot", frozenset(), fast)).value, b"ready")
            await asyncio.sleep(0.15)
            self.assertFalse(second.is_set())
        finally:
            release.set()
        # Then
        with self.assertRaises(TimeoutError):
            await first
        self.assertEqual((await queued).value, b"other")
        self.assertIsNone(one.get("long"))
        self.assertEqual((gate.peak, gate.accepted, gate.build_timeouts, gate.rejected), (1, 0, 1, 1))


class WarehouseCacheTests(unittest.IsolatedAsyncioTestCase):
    database_url = ""

    async def asyncSetUp(self):
        self.now = datetime.now(UTC)
        self.day = calculation_day()
        self.stores = ("trusthome", "tris")
        self.elapsed = 0.0
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "warehouse.db"
        self.db = AsyncDatabase(url=self.database_url, path=self.path)
        self.addAsyncCleanup(self.db.close)
        async with self.db.transaction(write=True) as conn:
            await conn.run_sync(OrmBase.metadata.create_all)
        await seed(self.db, self.day, self.now)
        config = settings.model_copy(
            update={
                "ozon_warehouse_cache_enabled": True,
                "ozon_warehouse_cache_seconds": 60,
                "ozon_warehouse_cache_entries": 2,
                "ozon_json_gzip": True,
                "json_gzip_min_bytes": 100000,
            }
        )
        self.cache = OzonWarehouseCache(config, self.db, lambda: self.day)
        self.cache.cache.clock = lambda: self.elapsed
        list_cache = OzonListCache(config, OzonListRevisionReader(self.db, None), lambda: self.day)
        self.heavy = list_cache.capacity
        self.addAsyncCleanup(list_cache.close)
        self.repo = OzonWarehouseRepository(self.db)
        self.addAsyncCleanup(self.cache.close)
        self.enterContext(patch("app.main.settings", config))
        self.enterContext(patch("app.web.routers.ozon_economics.require_preview"))
        self.enterContext(
            patch("app.web.routers.ozon_economics.accessible_stores", side_effect=lambda *a: self.stores)
        )
        user = SimpleNamespace(is_active=True, id=1, full_name="fixture")
        app = create_app(
            SimpleNamespace(
                identity=SimpleNamespace(user_for_token=lambda t: user if t.value == "local" else None)
            )
        )
        app.state.async_resources = SimpleNamespace(
            database=self.db,
            ozon_warehouse_cache=self.cache,
            ozon_list_cache=list_cache,
            ozon_warehouses=self.repo,
            orders=AsyncOrdersRepository(self.db),
        )
        self.client = AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
            cookies={"paketa_session": "local"},
        )
        self.addAsyncCleanup(self.client.aclose)

    async def get(self, store="trusthome", article="one", accept="identity", **headers):
        return await self.client.get(
            OZON_API + "/warehouses",
            params={"store": store, "article": article},
            headers={"Accept-Encoding": accept, "Accept": "application/json", **headers},
        )

    async def fill_warehouses(self):
        scope = {"store_slug": "trusthome", "marketplace": "OZON", "article": "one"}
        stamp = self.now.isoformat()
        catalog = table_for(StockItemRecord)
        order = table_for(SalesOrderLineRecord)
        supply = dict(
            key="supply",
            supply_id="supply",
            status="IN_TRANSIT",
            status_label="В пути",
            stage="transit",
            items=[{"article": "one", "quantity": 3}],
        )
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                catalog.update().where(catalog.c.store_slug == "trusthome").values(mp_updated_at=stamp)
            )
            await conn.execute(
                table_for(SyncHealthRecord).insert(),
                [
                    dict(store_slug="trusthome", marketplace="OZON", scope=key, ok=1, checked_at=stamp)
                    for key in ("stocks", "catalog")
                ],
            )
            await conn.execute(
                table_for(MarketplaceStockRecord).insert(),
                [
                    dict(scope, scheme=scheme, quantity=qty)
                    for scheme, qty in (("fbo", 10), ("fbs", 6), ("rfbs", 2))
                ],
            )
            await conn.execute(
                table_for(MarketplaceWarehouseStockRecord).insert(),
                [
                    dict(scope, scheme=scheme, warehouse=name, quantity=qty, updated_at=stamp)
                    for scheme, name, qty in (
                        ("fbo", "Alpha", 7),
                        ("fbo", "alpha", 5),
                        ("fbs", "Shop", 4),
                        ("rfbs", "shop", 2),
                    )
                ],
            )
            await conn.execute(table_for(FulfillmentRecord).insert().values(name="Shop"))
            await conn.execute(
                table_for(FulfillmentStockRecord).insert(),
                [
                    dict(scope, fulfillment=name, quantity=qty)
                    for name, qty in (("Pos", 8), ("Neg", -5), ("Zero", 0))
                ]
                + [dict(scope, marketplace="WB", fulfillment="Other marketplace", quantity=999)],
            )
            await conn.execute(
                order.update()
                .where(order.c.store_slug == "trusthome", order.c.order_key == "order")
                .values(dispatch_warehouse="ALPHA", cancelled_quantity=10),
            )
            await conn.execute(
                order.insert(),
                [
                    dict(
                        scope,
                        order_key=str(offset),
                        line_key="line",
                        scheme="fbo",
                        quantity=qty,
                        ordered_at=(self.day - timedelta(days=offset)).isoformat() + "T00:00:00+03:00",
                        dispatch_warehouse="alpha",
                        synced_at=stamp,
                    )
                    for offset, qty in ((0, 100), (7, 2), (14, 3), (30, 5), (31, 99))
                ],
            )
            for offset in range(8, 31):
                day = self.day - timedelta(days=offset)
                state = OzonOrderDayState(
                    store_slug="trusthome",
                    scheme="fbo",
                    day=day,
                    ok=True,
                    listed=True,
                    finalized=True,
                    attempted_at=self.now,
                )
                await conn.execute(
                    ozon_order_days.insert().values(
                        store_slug="trusthome",
                        day=day.isoformat(),
                        scheme="fbo",
                        payload=state.model_dump_json(),
                    )
                )
            await conn.execute(
                table_for(InboundSupplySnapshotRecord)
                .insert()
                .values(
                    store_slug="trusthome",
                    marketplace="OZON",
                    status="ok",
                    last_success=stamp,
                    payload_json=json.dumps(
                        [
                            dict(supply, warehouse="alpha"),
                            dict(supply, key="cluster", supply_id="cluster", destination_cluster="Cluster"),
                        ]
                    ),
                )
            )

    # Тест-кейс: складская детализация, отмены, границы окон и остатки в отчёте при разных данных.
    async def test_stock_semantics(self):
        """Тест-кейс: детализация, заказы и остатки. Ожидается исходная семантика каждой ручки."""
        # Given
        await self.fill_warehouses()
        end = self.day - timedelta(days=1)
        query = OzonProductsQuery(stores=("trusthome",), article="one", period_from=end, period_to=end)
        economics = OzonEconomicsRepository(self.db)
        # When
        response = await self.get()
        other = await self.get(store="tris")
        report = await economics.products(query, end, True, today=self.day)
        simple = await economics.products(query, end, True, today=self.day, list_only=True)
        compact = await economics.product_list(query, end, True, self.day)
        next_query = query.model_copy(update={"period_from": end - timedelta(days=1)})
        longer, repeated = await asyncio.gather(
            economics.product_list(next_query, end, True, self.day),
            economics.product_list(query, end, True, self.day),
        )
        # Then
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(other.status_code, 200, other.text)
        self.assertEqual(compact.model_dump_json(), OzonProductList.model_validate(simple).model_dump_json())
        full_item = OzonProductList.model_validate(report).products[0]
        compact_item = compact.products[0]
        self.assertEqual(compact_item.current_economics, full_item.current_economics)
        self.assertEqual(compact_item.economics_7d, full_item.economics_7d)
        self.assertEqual(compact_item.advertising, full_item.advertising)
        self.assertEqual(compact, repeated)
        self.assertEqual(longer.period_days, 2)
        self.assertEqual(compact.products[0].current_economics, longer.products[0].current_economics)
        data = response.json()
        self.assertTrue(data["inbound_complete"])
        fbo, fbs, ff = data["groups"]
        self.assertEqual([g["group"] for g in (fbo, fbs, ff)], ["fbo", "fbs", "ff"])
        self.assertEqual(
            fbo["total"],
            dict(
                available=12,
                orders={"7": 12, "14": 15, "30": 20},
                inbound=6,
                coverage_days=18,
                coverage_days_by_period={"7": 7, "14": 11.2, "30": 18},
            ),
        )
        self.assertEqual(
            [(r["warehouse"].casefold(), r["cluster"], r["inbound"]) for r in fbo["rows"]],
            [("alpha", False, 3), ("cluster", True, 3)],
        )
        self.assertEqual([(r["warehouse"], r["available"]) for r in fbs["rows"]], [("Shop", 6), (None, 2)])
        self.assertIsNone(fbs["total"]["orders"]["30"])
        self.assertEqual([(r["warehouse"], r["available"]) for r in ff["rows"]], [("Pos", 8), ("Neg", -5)])
        self.assertEqual(ff["total"]["available"], 3)
        self.assertIsNone(other.json()["groups"][0]["total"]["available"])
        for item in (report.products[0], simple.products[0]):
            stock = item.stock
            self.assertEqual((stock.total, stock.fbo, stock.fbs, stock.fulfillment), (21, 10, 8, 3))
            self.assertEqual([(r.name, r.quantity) for r in stock.fulfillment_locations], [("Pos", 8)])

    # Тест-кейс: HIT, HTTP-сжатие, область доступа, TTL, дата, лимит LRU и отключение.
    async def test_representations_and_limits(self):
        """Тест-кейс: проверка готового ответа. Ожидаются быстрые попадания и ограниченное хранение."""
        # Given
        with patch.object(self.repo, "load", wraps=self.repo.load) as load:
            # When
            cold = await self.get(accept="gzip")
            with patch("pydantic.TypeAdapter.dump_json", side_effect=AssertionError):
                hit = await self.get(accept="gzip, identity;q=0")
                identity = await self.get()
            # Then
            self.assertEqual((cold.status_code, hit.status_code, identity.status_code), (200, 200, 200))
            self.assertNotIn("Content-Encoding", cold.headers)
            self.assertEqual(hit.headers["Content-Encoding"], "gzip")
            self.assertEqual(hit.content, identity.content)
            self.assertEqual(identity.headers["Cache-Control"], "private, no-store")
            self.assertIn("Accept-Encoding", identity.headers["Vary"])
            self.assertEqual(load.await_count, 1)
            self.assertEqual((await self.get(accept="*;q=0")).status_code, 406)
            self.assertEqual((await self.get(Range="bytes=0-8", accept="gzip")).content, cold.content)
            self.assertEqual((await self.get(article="missing")).status_code, 404)
            self.stores = ("tris",)
            self.assertEqual((await self.get()).status_code, 403)
            self.stores = ("trusthome",)
            self.assertEqual((await self.get()).status_code, 200)
            self.assertEqual(load.await_count, 3)
            self.elapsed = 61
            self.assertEqual((await self.get()).status_code, 200)
            self.assertEqual(load.await_count, 3)
            self.day += timedelta(days=1)
            self.assertNotEqual(cold.json()["period_to"], (await self.get()).json()["period_to"])
            self.stores = ("trusthome", "tris")
            self.assertEqual((await self.get()).status_code, 200)
            self.assertEqual((await self.get(store="tris")).status_code, 200)
            self.assertEqual(self.cache.cache.entries, 2)
            self.assertGreater(self.cache.cache.stats.evicted, 0)
            self.assertLessEqual(self.cache.cache.stats.size, self.cache.cache.limits.bytes)
            self.cache.enabled = False
            before = load.await_count
            self.assertEqual((await self.get()).status_code, 200)
            self.assertEqual((await self.get()).status_code, 200)
            self.assertEqual(load.await_count - before, 2)
            self.client.cookies.clear()
            self.assertEqual((await self.get()).status_code, 401)

    # Тест-кейс: ручная запись ФФ в другой сессии, откат, статус и возраст поставок.
    async def test_writers_and_source_metadata(self):
        """Тест-кейс: межпроцессные зависимости. Ожидается пересборка только при наблюдаемом изменении."""
        # Given
        await self.fill_warehouses()
        original = await self.get()
        writer = (
            Database(url=self.database_url.replace("postgresql://", "postgresql+psycopg://"))
            if self.database_url
            else Database(self.path)
        )
        self.addCleanup(writer.dispose)
        command = StockIncrement(
            store_slug="trusthome",
            article="one",
            fulfillment="Pos",
            marketplace=Marketplace.OZON,
            quantity=4,
            updated_at=self.now,
        )
        # When
        with SqlAlchemyStockUnitOfWork(writer.session_factory) as uow:
            uow.repository.increment(command)
            uow.rollback()
        self.assertEqual((await self.get()).content, original.content)
        with SqlAlchemyStockUnitOfWork(writer.session_factory) as uow:
            uow.repository.increment(command)
            uow.commit()
        self.assertEqual((await self.get()).content, original.content)
        await wait_for_background_cache(self.cache.cache)
        changed = await self.get()
        inbound = table_for(InboundSupplySnapshotRecord)
        health = table_for(SyncHealthRecord)
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                inbound.update().where(inbound.c.store_slug == "trusthome").values(error="failure")
            )
            await conn.execute(health.update().where(health.c.scope == "stocks").values(ok=0))
        self.assertTrue((await self.get()).json()["inbound_complete"])
        await wait_for_background_cache(self.cache.cache)
        failed = (await self.get()).json()
        async with self.db.transaction(write=True) as conn:
            await conn.execute(inbound.update().where(inbound.c.store_slug == "trusthome").values(error=""))
        expired = self.now + timedelta(seconds=INBOUND_SCHEDULE.stale_after_seconds + 1)
        self.assertFalse((await self.get()).json()["inbound_complete"])
        await wait_for_background_cache(self.cache.cache)
        self.assertTrue((await self.get()).json()["inbound_complete"])
        with patch("app.infrastructure.ozon_warehouse_repository.datetime") as clock:
            clock.now.return_value = expired
            clock.fromisoformat.side_effect = datetime.fromisoformat
            self.assertTrue((await self.get()).json()["inbound_complete"])
            await wait_for_background_cache(self.cache.cache)
            stale = (await self.get()).json()
        # Then
        self.assertEqual(changed.json()["groups"][2]["total"]["available"], 7)
        self.assertFalse(failed["inbound_complete"])
        self.assertFalse(stale["inbound_complete"])
        self.assertEqual(stale["groups"][0]["total"]["inbound"], 6)

    # Тест-кейс: одновременные запросы, отмена клиента и изменение ревизии в полёте.
    async def test_parallel_rebuild(self):
        """Тест-кейс: десять независимых клиентов. Ожидается одна актуальная публикация."""
        # Given
        entered = asyncio.Event()
        release = asyncio.Event()
        original = self.repo.load
        count = 0

        async def hold(query, today):
            nonlocal count
            count += 1
            evidence = await original(query, today)
            if count == 1:
                entered.set()
                await release.wait()
            return evidence

        # When
        async with self.heavy.slot():
            with patch.object(self.repo, "load", side_effect=hold):
                tasks = [asyncio.create_task(self.get()) for _ in range(10)]
                try:
                    await asyncio.wait_for(entered.wait(), 3)
                    async with asyncio.timeout(3):
                        while self.cache.cache.stats.waiting < 10:
                            await asyncio.sleep(0.005)
                    tasks[0].cancel()
                    async with self.db.transaction(write=True) as conn:
                        await advance_store_revision(conn, "trusthome")
                finally:
                    release.set()
                    responses = await asyncio.gather(*tasks, return_exceptions=True)
                cached = await self.get()
        # Then
        self.assertIsInstance(responses[0], asyncio.CancelledError)
        self.assertEqual(count, 2)
        self.assertEqual([r.status_code for r in responses[1:]], [200] * 9)
        self.assertEqual({r.content for r in responses[1:]}, {cached.content})
        self.assertEqual(self.cache.cache.flights, 0)

    # Тест-кейс: таймаут, ошибка источника и завершение незаконченной сборки.
    async def test_failed_builds(self):
        """Тест-кейс: сбой чтения. Ожидается возможность повторить запрос без устаревшей публикации."""
        # Given
        release = asyncio.Event()

        async def slow(*args):
            await release.wait()

        # When
        with patch.object(self.repo, "load", side_effect=TimeoutError):
            timeout = await self.get()
        with patch.object(self.repo, "load", side_effect=RuntimeError):
            failed = await self.get()
        self.cache.timeout = 0.1
        with patch.object(self.repo, "load", side_effect=slow):
            waiting = await self.get()
            await self.cache.close()
        # Then
        self.assertEqual((timeout.status_code, failed.status_code, waiting.status_code), (503, 500, 503))
        self.assertEqual(self.cache.cache.entries, 0)
        self.assertEqual(self.cache.cache.flights, 0)


class InboundReuseTests(unittest.IsolatedAsyncioTestCase):
    database_url = ""

    async def asyncSetUp(self):
        self.now = datetime.now(UTC)
        self.day = calculation_day()
        self.target = StockTarget(store_slug="trusthome", marketplace="OZON")
        self.other = StockTarget(store_slug="tris", marketplace="OZON")
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "inbound.db"
        self.db = AsyncDatabase(url=self.database_url, path=self.path)
        self.addAsyncCleanup(self.db.close)
        writer = (
            Database(url=self.database_url.replace("postgresql://", "postgresql+psycopg://"))
            if self.database_url
            else Database(self.path)
        )
        self.addCleanup(writer.dispose)
        async with self.db.transaction(write=True) as conn:
            await conn.run_sync(OrmBase.metadata.create_all)
            await conn.exec_driver_sql("ALTER TABLE inbound_supply_snapshots DROP COLUMN payload_version")
        _migrate_inbound_version(writer)
        _migrate_inbound_version(writer)
        self.writer = writer
        self.config = settings.model_copy(
            update={
                "ozon_inbound_cache_enabled": True,
                "ozon_inbound_cache_seconds": 60,
            }
        )
        self.reader = InboundReadRepository(self.db, self.config)
        self.addAsyncCleanup(self.reader.close)
        self.repository = OzonWarehouseRepository(self.db, self.reader, self.config)
        self.addAsyncCleanup(self.repository.close)

    def supply(self, key, *, stage="transit", status="IN_TRANSIT", warehouse="", cluster="", **values):
        return dict(
            key=key,
            supply_id=key,
            status=status,
            status_label=status,
            stage=stage,
            warehouse=warehouse,
            destination_cluster=cluster,
            items=[{"article": "one", "quantity": 3}],
            **values,
        )

    async def publish(self, target, supplies, *, status="ok"):
        table = table_for(InboundSupplySnapshotRecord)
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                table.insert().values(
                    store_slug=target.store_slug,
                    marketplace=target.marketplace,
                    payload_json=json.dumps(supplies),
                    last_success=self.now.isoformat(),
                    status=status,
                )
            )

    async def overwrite(self, target, payload, *, rollback=False):
        with self.writer.connect() as conn:
            conn.execute(
                "UPDATE inbound_supply_snapshots SET payload_json=? WHERE store_slug=? AND marketplace=?",
                (json.dumps(payload), target.store_slug, target.marketplace),
            )
            if rollback:
                conn.rollback()
            else:
                conn.commit()

    async def add_catalog(self):
        catalog = table_for(StockItemRecord)
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                catalog.insert(),
                [
                    dict(
                        store_slug="trusthome",
                        marketplace="OZON",
                        article="one",
                        name="One",
                        barcode="123",
                        mp_sku="sku",
                    ),
                    dict(
                        store_slug="trusthome",
                        marketplace="OZON",
                        article="two / variant",
                        name="Two",
                        barcode="234",
                        mp_sku="dupe",
                    ),
                    dict(
                        store_slug="trusthome",
                        marketplace="OZON",
                        article="three",
                        name="Three",
                        barcode="345",
                        mp_sku="dupe",
                    ),
                ],
            )

    # Тест-кейс: общий снимок сохраняет правила экономики и складов, включая частичную приёмку.
    async def test_consumer_rules(self):
        """Тест-кейс: план, кластер и неизвестные позиции. Ожидается прежний расчёт каждого представления."""
        # Given
        await self.add_catalog()
        partial = self.supply("partial", stage="acceptance", warehouse="A")
        partial["items"] = [
            {"article": "one", "quantity": 8, "accepted_quantity": 3},
            {"article": "one", "quantity": 2, "accepted_quantity": 2},
        ]
        aliased = self.supply("alias", cluster="Cluster")
        aliased["items"] = [{"barcode": "123", "quantity": 2}]
        ambiguous = self.supply("ambiguous", warehouse="A")
        ambiguous["items"] = [{"sku": "dupe", "quantity": 7}]
        unknown = self.supply("unknown", warehouse="A", unavailable=True)
        await self.publish(
            self.target,
            [
                self.supply("plan", stage="planned", status="READY_TO_SUPPLY", warehouse="A"),
                self.supply("closed", stage="completed", warehouse="A"),
                self.supply("cancelled", stage="cancelled", warehouse="A"),
                partial,
                aliased,
            ],
        )
        catalog = (
            {"article": "one", "barcode": "123", "mp_sku": "sku"},
            {"article": "two / variant", "barcode": "234", "mp_sku": "dupe"},
            {"article": "three", "barcode": "345", "mp_sku": "dupe"},
        )
        # When
        (snapshot,) = await self.reader.snapshots((self.target,))
        summary = summarize(snapshot, catalog, self.now)
        query = OzonWarehouseQuery(store=self.target.store_slug, article="one")
        warehouse = await self.repository.load(query, self.day)
        await self.overwrite(self.target, [partial, ambiguous])
        (partial_snapshot,) = await self.reader.snapshots((self.target,))
        partial_summary = summarize(partial_snapshot, catalog, self.now)
        partial_warehouse = await self.repository.load(query, self.day)
        await self.overwrite(self.target, [unknown])
        (unknown_snapshot,) = await self.reader.snapshots((self.target,))
        # Then
        self.assertEqual(summary.quantities["one"], 10)
        self.assertEqual(summary.quantities["three"], 0)
        self.assertEqual(
            [(r.warehouse, r.cluster, r.quantity) for r in warehouse.incoming],
            [
                ("A", False, 5),
                ("Cluster", True, 2),
            ],
        )
        self.assertTrue(warehouse.inbound_complete)
        self.assertIsNone(partial_summary.quantities["three"])
        self.assertEqual(partial_summary.quantities["one"], 5)
        self.assertFalse(partial_warehouse.inbound_complete)
        self.assertIsNone(unknown_snapshot.supplies[0].remaining_for(unknown_snapshot.supplies[0].items[0]))
        self.assertIsNone(summarize(unknown_snapshot, catalog, self.now).quantities["one"])

    # Тест-кейс: кеш содержимого, метаданные ошибки, раздельные магазины и старый SQL-писатель.
    async def test_metadata_and_versions(self):
        """Тест-кейс: одинаковые даты публикации. Ожидается разное содержимое и свежие метаданные."""
        # Given
        (missing,) = await self.reader.snapshots((self.target,))
        self.assertEqual((missing.status, missing.supplies), ("never", ()))
        await self.publish(self.target, [self.supply("first")])
        await self.publish(self.other, [])
        sync = AsyncSqlAlchemyInboundRepository(self.db)
        # When
        with patch.object(
            inbound_read_repository,
            "decode_inbound_supplies",
            wraps=inbound_read_repository.decode_inbound_supplies,
        ) as decode:
            first, empty = await self.reader.observations((self.target, self.other))
            self.assertTrue(await sync.claim(("trusthome", "OZON"), "failed", self.now, recover=False))
            (running,) = await self.reader.observations((self.target,))
            self.assertTrue(
                await sync.finish(("trusthome", "OZON"), "failed", self.now, status="error", error="failed")
            )
            (failed,) = await self.reader.observations((self.target,))
            await self.overwrite(self.target, [self.supply("rolled-back")], rollback=True)
            (rolled_back,) = await self.reader.observations((self.target,))
            agent = await AgentOzonRepository(self.db, self.reader).inbound(
                ReportQuery(store="trusthome", marketplace="OZON", supply_id="first")
            )
            self.assertEqual(decode.call_count, 2)
            await self.overwrite(self.target, [self.supply("legacy")])
            (legacy,) = await self.reader.observations((self.target,))
            self.assertEqual(decode.call_count, 3)
        # Then
        self.assertEqual((empty.snapshot.status, empty.snapshot.supplies), ("ok", ()))
        self.assertEqual((running.snapshot.status, failed.snapshot.error), ("running", "failed"))
        self.assertEqual(agent.rows[0]["supply_id"], "first")
        self.assertTrue(agent.sources[0]["has_error"])
        self.assertEqual(first.key, rolled_back.key)
        self.assertIs(first.snapshot.supplies[0], failed.snapshot.supplies[0])
        self.assertEqual(legacy.snapshot.last_success, first.snapshot.last_success)
        self.assertNotEqual(legacy.key, first.key)
        self.assertEqual(legacy.snapshot.supplies[0].key, "legacy")
        next_attempt = self.now + timedelta(seconds=INBOUND_SCHEDULE.claim_cooldown_seconds + 1)
        self.assertTrue(await sync.claim(("trusthome", "OZON"), "success", next_attempt, recover=False))
        self.assertTrue(
            await sync.finish(
                ("trusthome", "OZON"),
                "success",
                self.now,
                supplies=(InboundSupply.model_validate(self.supply("async")),),
            )
        )
        (publication,) = await self.reader.observations((self.target,))
        self.assertEqual(publication.snapshot.last_success, legacy.snapshot.last_success)
        self.assertNotEqual(publication.key, legacy.key)
        self.assertEqual((publication.snapshot.status, publication.snapshot.supplies[0].key), ("ok", "async"))

    # Тест-кейс: табло поставок получает готовый снимок во время обработки новой публикации.
    async def test_published_inbound_survives_refresh(self):
        """Тест-кейс: новый снимок ещё разбирается. Ожидаются старая поставка и атомарная замена."""
        # Given
        await self.publish(self.target, [self.supply("old")])
        targets = (self.target,)
        (old,) = await self.reader.snapshots(targets, wait_for_fresh=False)
        load = self.reader._load
        started = asyncio.Event()
        release = asyncio.Event()

        async def hold(key):
            started.set()
            await release.wait()
            return await load(key)

        # When
        await self.overwrite(self.target, [self.supply("new")])
        with patch.object(self.reader, "_load", side_effect=hold):
            (stale,) = await self.reader.snapshots(targets, wait_for_fresh=False)
            await asyncio.wait_for(started.wait(), 2)
            release.set()
            await wait_for_background_cache(self.reader.cache)
        (ready,) = await self.reader.snapshots(targets, wait_for_fresh=False)
        # Then
        self.assertEqual(stale.supplies, old.supplies)
        self.assertEqual(stale.last_success, old.last_success)
        self.assertEqual(ready.supplies[0].key, "new")
        self.assertEqual(self.reader.cache.stats.builds, 2)

    # Тест-кейс: замена снимка во время декодирования и отмена одного из десяти читателей.
    async def test_inflight_publication(self):
        """Тест-кейс: Single Flight и новая версия. Ожидается актуальный ответ остальных читателей."""
        # Given
        await self.publish(self.target, [self.supply("old")])
        entered = asyncio.Event()
        release = asyncio.Event()
        checks = 0
        check = self.reader.is_current

        async def hold(key):
            nonlocal checks
            checks += 1
            if checks == 1:
                entered.set()
                await release.wait()
            return await check(key)

        cache = self.reader.cache
        assert cache is not None
        # When
        with patch.object(self.reader, "is_current", side_effect=hold):
            tasks = [asyncio.create_task(self.reader.snapshots((self.target,))) for _ in range(10)]
            try:
                await asyncio.wait_for(entered.wait(), 5)
                async with asyncio.timeout(5):
                    while cache.stats.waiting < 10:
                        await asyncio.sleep(0.005)
                tasks[0].cancel()
                await self.overwrite(self.target, [self.supply("new")])
            finally:
                release.set()
                values = await asyncio.gather(*tasks, return_exceptions=True)
        # Then
        self.assertIsInstance(values[0], asyncio.CancelledError)
        self.assertEqual([x[0].supplies[0].key for x in values[1:]], ["new"] * 9)
        self.assertEqual(cache.stats.builds, 2)
        self.assertEqual(cache.entries, 1)

    # Тест-кейс: изменение артикула каталога во время построения индекса без замены снимка.
    async def test_catalog_revision(self):
        """Тест-кейс: миграция алиаса. Ожидается пересборка склада без повторного декодирования."""
        # Given
        await self.add_catalog()
        sku = self.supply("sku-based", warehouse="A")
        sku["items"] = [{"sku": "sku", "quantity": 4}]
        await self.publish(self.target, [sku])
        query = OzonWarehouseQuery(store="trusthome", article="one")
        catalog = table_for(StockItemRecord)
        original = self.repository._build_inbound_index
        first = True

        async def switch(store, supplies):
            nonlocal first
            result = await original(store, supplies)
            if first:
                first = False
                async with self.db.transaction(write=True) as conn:
                    await conn.execute(
                        catalog.update()
                        .where(catalog.c.store_slug == store, catalog.c.article == "one")
                        .values(mp_sku="other")
                    )
                    await advance_store_revision(conn, store)
            return result

        # When
        with patch.object(self.repository, "_build_inbound_index", side_effect=switch):
            with self.assertRaises(CacheInvalidated):
                await self.repository.load(query, self.day)
        result = await self.repository.load(query, self.day)
        # Then
        self.assertEqual(result.incoming, ())
        self.assertFalse(result.inbound_complete)
        self.assertEqual(self.repository.index_cache.entries, 1)
        self.assertEqual(self.reader.cache.stats.builds, 1)

    # Тест-кейс: истечение свежести готового ответа без записи, TTL, лимит и ошибочный payload.
    async def test_expiry_and_limits(self):
        """Тест-кейс: срок исходного и готового кешей. Ожидаются повторное чтение и видимая ошибка."""
        # Given
        await self.publish(self.target, [self.supply("first")])
        reader = OzonListRevisionReader(self.db, None)
        cache = self.reader.cache
        clock = 0
        cache.clock = lambda: clock
        # When
        with patch("app.infrastructure.ozon_list_revision.datetime") as wall:
            wall.now.return_value = self.now
            wall.fromisoformat.side_effect = datetime.fromisoformat
            before = await reader()
            wall.now.return_value = self.now + timedelta(seconds=INBOUND_SCHEDULE.stale_after_seconds + 1)
            expired = await reader()
        await self.reader.snapshots((self.target,))
        clock = 61
        await self.reader.snapshots((self.target,))
        tiny = InboundReadRepository(
            self.db, self.config.model_copy(update={"ozon_inbound_cache_entry_bytes": 1})
        )
        self.addAsyncCleanup(tiny.close)
        await tiny.snapshots((self.target,))
        await self.overwrite(self.target, {"wrong": "format"})
        with self.assertRaises(ValueError):
            await tiny.snapshots((self.target,))
        await self.overwrite(self.target, [])
        (recovered,) = await tiny.snapshots((self.target,))
        # Then
        self.assertNotEqual(before.stores, expired.stores)
        self.assertEqual(cache.stats.builds, 1)
        self.assertEqual(tiny.cache.entries, 0)
        self.assertEqual(recovered.supplies, ())

    # Тест-кейс: таймаут отдельного читателя и завершение незаконченной загрузки.
    async def test_timeout_and_shutdown(self):
        """Тест-кейс: истечение времени ожидания. Ожидается освобождение слота при остановке."""
        # Given
        await self.publish(self.target, [self.supply("one")])
        release = asyncio.Event()
        self.reader.timeout = 0.1

        async def delayed(key):
            await release.wait()

        # When
        with patch.object(self.reader, "_load", side_effect=delayed):
            with self.assertRaises(TimeoutError):
                await self.reader.snapshots((self.target,))
            await self.reader.close()
        # Then
        self.assertEqual(self.reader.cache.entries, 0)
        self.assertEqual(self.reader.cache.flights, 0)


if __name__ == "__main__":
    asyncio.run(edit(*sys.argv[1:]))


class ScopedReportCacheTests(unittest.IsolatedAsyncioTestCase):
    database_url = ""

    async def asyncSetUp(self):
        self.day = calculation_day()
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "scoped-reports.sqlite"
        self.reader = AsyncDatabase(url=self.database_url, path=path)
        self.writer = AsyncDatabase(url=self.database_url, path=path)
        self.addAsyncCleanup(self.reader.close)
        self.addAsyncCleanup(self.writer.close)
        async with self.writer.transaction(write=True) as conn:
            await conn.run_sync(OrmBase.metadata.create_all)
        self.assertFalse(await source_revisions_ready(self.reader))
        database = (
            Database(url=self.database_url.replace("postgresql://", "postgresql+psycopg://"))
            if self.database_url
            else Database(path)
        )
        self.addCleanup(database.dispose)
        self.engine = database.engine
        await asyncio.to_thread(migrate_source_revisions, self.engine)
        self.assertTrue(await source_revisions_ready(self.reader))
        sources = OzonListRevisionReader(self.reader, None)
        self.cache = OzonListCache(settings, sources, lambda: self.day)
        self.cache.source_revisions = True
        self.addAsyncCleanup(self.cache.close)

    # Тест-кейс: старый писатель без вызова приложения изменяет данные воронки.
    async def test_history_cross_connection_versions_ignore_unrelated_changes(self):
        """Тест-кейс: воронка, кабинет, откат. Ожидается промах только после значимого коммита."""
        # Given
        access = ("trusthome",)
        query = OzonHistoryQuery(store="trusthome", article="one")
        data = OzonHistory(today=self.day, period_from=self.day, period_to=self.day, days=())
        load = AsyncMock(return_value=data)

        async def get():
            return await self.cache.lookup_history(access, query, self.day, None, load)

        async def funnel(conn):
            return await conn.exec_driver_sql(
                "INSERT INTO ozon_analytics_funnel_daily (store_slug,source_day,payload)"
                " VALUES ('trusthome','2026-11-25','{}')"
            )

        # When
        cold = await get()
        async with self.writer.transaction(write=True) as conn:
            await advance_store_revision(conn, "trusthome")
        unrelated = await get()
        with self.assertRaisesRegex(RuntimeError, "rollback"):
            async with self.writer.transaction(write=True) as conn:
                await funnel(conn)
                raise RuntimeError("rollback")
        unchanged = await get()
        async with self.writer.transaction(write=True) as conn:
            await funnel(conn)
        changed = await get()
        await wait_for_background_cache(self.cache.history_cache)
        updated = await get()

        # Then
        self.assertEqual(
            [x.state for x in (cold, unrelated, unchanged, changed, updated)],
            [CacheState.MISS, CacheState.HIT, CacheState.HIT, CacheState.STALE, CacheState.HIT],
        )
        self.assertEqual(load.await_count, 2)

    # Тест-кейс: фильтры, повторные клиенты и ошибка получения категории.
    async def test_unit_profit_single_flight_and_partial_result(self):
        """Тест-кейс: десять совпадающих GET. Ожидается одна сборка, другой фильтр и незакешированный сбой."""
        # Given
        access = ("trusthome", "tris")
        stores = ("trusthome",)
        query = OzonProfitQuery(date_from=self.day, date_to=self.day, store=stores)
        result = OzonProfitReport(
            period_from=self.day,
            period_to=self.day,
            rows=(),
            totals=OzonProfitMetrics(),
            filters=OzonReportFilters(),
        )
        load = AsyncMock(return_value=result)

        async def get(selection):
            return await self.cache.lookup_profit(access, stores, selection, self.day, None, load)

        # When
        first = await asyncio.gather(*(get(query) for _ in range(10)))
        denied_subject = query.model_copy(update={"subject": ("different",)})
        independent = await get(denied_subject)
        self.cache.invalidate_store("trusthome")
        load.return_value = result.model_copy(update={"category_unavailable_stores": stores})
        partial = await get(query)
        await wait_for_background_cache(self.cache.profit_cache)
        retry = await get(query)

        # Then
        self.assertEqual(len({entry.value.body for entry in first}), 1)
        self.assertEqual(sum(entry.state == CacheState.MISS for entry in first), 1)
        self.assertEqual(
            [x.state for x in (independent, partial, retry)],
            [CacheState.MISS, CacheState.STALE, CacheState.STALE],
        )
        self.assertEqual(first[0].value.body, retry.value.body)
        self.assertEqual(load.await_count, 3)

    # Тест-кейс: при запуске найдена новая таблица, но пропущен триггер старого писателя.
    async def test_incomplete_trigger_schema_is_detected_and_repaired(self):
        """Тест-кейс: пропущен INSERT воронки. Ожидается обнаружение и новая общая версия после ремонта."""
        # Given
        access = ("trusthome",)
        reader = OzonListRevisionReader(self.reader, None)
        initial = await reader.report_revision(RevisionReport.HISTORY, access)
        # When
        async with self.writer.transaction(write=True) as conn:
            suffix = " ON ozon_analytics_funnel_daily" if self.database_url else ""
            await conn.exec_driver_sql("DROP TRIGGER ozrev_ozon_analytics_funnel_daily_insert" + suffix)
            await conn.exec_driver_sql(
                "INSERT INTO ozon_analytics_funnel_daily (store_slug,source_day,payload)"
                " VALUES ('trusthome','2026-11-25','{}')"
            )
        incomplete = await source_revisions_ready(self.reader)
        await asyncio.to_thread(migrate_source_revisions, self.engine)
        repaired = await source_revisions_ready(self.reader)
        loaded = await reader.report_revision(RevisionReport.HISTORY, access)
        # Then
        self.assertFalse(incomplete)
        self.assertTrue(repaired)
        self.assertNotEqual(initial, loaded)
