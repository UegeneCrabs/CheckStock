import asyncio
import gzip
import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from sqlalchemy import select

from app.infrastructure.async_database import table_for
from app.infrastructure.orm import InboundSupplySnapshotRecord, StockItemRecord
from app.web.json_gzip import OZON_API
from tests.web.ozon_stock_fixture import StockTableCase, serve
from tests.web.ozon_stock_sources import save_today, seed


class BrowserServer(StockTableCase):
    async def prime_detail(self):
        self.enterContext(
            patch(
                "app.web.routers.ozon_economics.ozon_logistics_client",
                return_value=SimpleNamespace(dimensions=AsyncMock(return_value=())),
            )
        )
        await save_today(self.db, self.day, self.now)
        for encoding in ("gzip", "identity"):
            response = await self.client.get(
                OZON_API,
                params={"store": "trusthome", "article": "X", "period_days": 7, "stock": "all"},
                headers={"Accept-Encoding": encoding},
            )
            self.assertEqual(response.status_code, 200)
            product = response.json()["product"]
            self.assertEqual(product["name"], "Товар X")
            self.assertEqual(product["current_economics"]["net_orders_count"], 8)
        async with self.db.transaction(write=True) as conn:
            stocks = table_for(StockItemRecord)
            await conn.execute(stocks.update().where(stocks.c.article == "X").values(name="Новый X"))
        await save_today(self.db, self.day, self.now, cancelled=3)

    async def snapshot(self):
        (row,) = await self.publications()
        async with self.db.transaction() as conn:
            inbound = await conn.scalar(select(table_for(InboundSupplySnapshotRecord).c.payload_version))
        return json.dumps(
            {
                "version": row.version,
                "published_at": row.published_at,
                "scope": row.scope,
                "source": row.source,
                "inboundVersion": inbound,
                "report": json.loads(gzip.decompress(row.payload)),
            }
        )

    async def runTest(self):
        await seed(self.db, self.day, self.now)
        if os.environ.get("CHECKSTOCK_TEST_PRIME_OZON_DETAIL") == "1":
            await self.prime_detail()
        async with serve(self.app) as url:
            print(json.dumps({"url": url}), flush=True)
            while command := await asyncio.to_thread(sys.stdin.readline):
                command = command.strip()
                if command == "inbound":
                    await self.reader.set_inbound(self.now, 11)
                    print("true", flush=True)
                elif command in ("order", "cancel"):
                    await save_today(self.db, self.day, self.now, cancelled=3 if command == "cancel" else 0)
                    print("true", flush=True)
                elif command == "snapshot":
                    print(await self.snapshot(), flush=True)
                else:
                    raise ValueError(command)


if __name__ == "__main__":
    unittest.main()
