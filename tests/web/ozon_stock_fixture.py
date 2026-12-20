import asyncio
import logging
import os
import socket
import tempfile
import unittest
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import psycopg
import uvicorn
from httpx import ASGITransport, AsyncClient
from psycopg import sql
from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.config import settings
from app.core import logging_config
from app.dto.identity import User
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.database import Database
from app.infrastructure.inbound_read_repository import InboundReadRepository
from app.infrastructure.orm import OrmBase
from app.infrastructure.ozon_cabinet_orm import OzonReportSnapshotRecord
from app.infrastructure.ozon_list_cache import OzonListCache, calculation_day
from app.infrastructure.ozon_source_revisions import migrate_source_revisions, source_revisions_ready
from app.infrastructure.ozon_table_publications import OzonTablePublications
from app.web.json_gzip import OZON_API
from app.web.routers import ozon_economics
from tests.web.ozon_stock_sources import StockRevisionReader

FIELDS = ("total", "fbs", "fbo", "fulfillment", "days", "inbound")
BASE = (21, 8, 10, 3, 10.5, 7)


@contextmanager
def temporary_postgres():
    admin = os.environ.get("CHECKSTOCK_TEST_OZON_STOCK_POSTGRES_URL")
    if not admin:
        yield ""
        return
    target = make_url(admin)
    if (
        target.drivername not in ("postgresql", "postgresql+psycopg")
        or target.host not in ("127.0.0.1", "localhost", "::1")
        or "test" not in (target.database or "")
        or target.query
        or os.environ.get("PGHOSTADDR")
        or os.environ.get("PGSERVICE")
    ):
        raise ValueError("Для тестов остатков нужна локальная тестовая БД PostgreSQL без параметров")
    dsn = target.set(drivername="postgresql").render_as_string(hide_password=False)
    name = "test_ozon_stock_" + uuid4().hex
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            temporary = target.set(drivername="postgresql+psycopg", database=name)
            yield temporary.render_as_string(hide_password=False)
        finally:
            conn.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


def stock_app(config, identity):
    # При первом импорте app.main также создаёт глобальное приложение.
    with patch.object(logging_config, "configure_logging") as quiet:
        from app import main
    if main.configure_logging is quiet:
        main.configure_logging = logging_config.configure_logging
    with patch.object(main, "configure_logging"), patch.object(main, "settings", config):
        return main.create_app(SimpleNamespace(identity=identity))


@asynccontextmanager
async def serve(app):
    server = uvicorn.Server(
        uvicorn.Config(
            app, lifespan="off", log_config=None, access_log=False, timeout_graceful_shutdown=2, ws="none"
        )
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(10):
                while not server.started:
                    if task.done():
                        await task
                        raise RuntimeError("Server stopped before startup")
                    await asyncio.sleep(0.01)
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            await task


class StockTableCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        asyncio.get_running_loop().set_debug(False)
        self.day = calculation_day()
        self.now = datetime.now(UTC)
        self.stores = ("trusthome",)
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "stocks.sqlite"
        self.url = self.enterContext(temporary_postgres())
        self.writer = Database(url=self.url) if self.url else Database(self.path)
        self.addCleanup(self.writer.dispose)
        self.db = AsyncDatabase(url=self.url, path=self.path)
        self.addAsyncCleanup(self.db.close)
        await asyncio.to_thread(OrmBase.metadata.create_all, self.writer.engine)
        await asyncio.to_thread(migrate_source_revisions, self.writer.engine)
        self.assertTrue(await source_revisions_ready(self.db))
        await self.configure()

    async def configure(self, **overrides):
        if hasattr(self, "resources"):
            await self.resources.aclose()
        self.resources = AsyncExitStack()
        self.addAsyncCleanup(self.resources.aclose)
        self.resources.enter_context(patch.object(logging.getLogger(), "handlers", [logging.NullHandler()]))
        self.config = settings.model_copy(
            update={
                "economics_preview_enabled": True,
                "ozon_json_gzip": True,
                "ozon_full_cache_enabled": True,
                "ozon_list_cache_enabled": True,
                "ozon_report_refresh_seconds": 300,
                "ozon_full_cache_seconds": 300,
                "ozon_list_cache_seconds": 300,
                "ozon_full_cache_entries": 8,
                "ozon_full_cache_bytes": 88 << 20,
                "ozon_full_entry_bytes": 40 << 20,
                "ozon_list_cache_entries": 128,
                "ozon_list_cache_bytes": 64 << 20,
                "ozon_list_cache_entry_bytes": 16 << 20,
                "ozon_inbound_cache_enabled": True,
                "ozon_inbound_cache_seconds": 300,
                "ozon_inbound_cache_bytes": 56 << 20,
                "ozon_inbound_cache_entry_bytes": 16 << 20,
                "ozon_inbound_cache_entries": 16,
                "profile_http": False,
                "ozon_large_identity_limit": 1,
                "json_gzip_min_bytes": 0,
                "json_gzip_level": 5,
                "ozon_advertising_daily_path": None,
                **overrides,
            }
        )
        self.resources.enter_context(patch("app.infrastructure.ozon_products_report.diagnostic"))
        self.reader = StockRevisionReader(self.db, None)
        self.cache = OzonListCache(
            self.config, self.reader, lambda: self.day, publications=OzonTablePublications(self.db)
        )
        self.cache.enable_source_revisions()
        inbound = InboundReadRepository(self.db, self.config)
        self.resources.push_async_callback(inbound.close)
        self.resources.push_async_callback(self.cache.close)
        user = User(id=1, full_name="Fixture", login="fixture", created_at=self.now)
        identity = SimpleNamespace(user_for_token=lambda token: user if token.value == "fixture" else None)
        for module in (
            "app.access.economics_preview",
            "app.infrastructure.ozon_products_report",
            "app.web.routers.ozon_economics",
        ):
            self.resources.enter_context(patch(f"{module}.settings", self.config))
        self.resources.enter_context(
            patch.object(ozon_economics, "accessible_stores", side_effect=lambda *_: self.stores)
        )
        self.app = stock_app(self.config, identity)
        self.app.state.async_resources = SimpleNamespace(
            database=self.db, ozon_list_cache=self.cache, inbound=inbound
        )
        self.client = AsyncClient(
            transport=ASGITransport(app=self.app),
            base_url="http://test",
            cookies={"paketa_session": "fixture"},
            headers={"Accept-Encoding": "identity"},
        )
        self.resources.push_async_callback(self.client.aclose)

    async def get(self, path="", *, period_days=7, stock="in_stock", store=None, headers=None, view=None):
        params = {"period_days": period_days, "stock": stock}
        if store is not None:
            params["store"] = store
        if view is not None:
            params["view"] = view
        return await self.client.get(OZON_API + path, params=params, headers=headers)

    async def publications(self):
        async with self.db.transaction() as conn:
            return (await conn.execute(select(table_for(OzonReportSnapshotRecord)))).all()

    def assert_stock(self, response, expected=BASE):
        self.assertEqual(response.status_code, 200, response.text[:300])
        products = response.json()["products"]
        self.assertEqual(len(products), 1)
        stock = products[0]["stock"]
        self.assertEqual(tuple(stock[key] for key in FIELDS), expected)
        return stock
