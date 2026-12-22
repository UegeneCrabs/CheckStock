import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import httpx
from fastapi import FastAPI
from sqlalchemy import insert, select, update

from app.config import settings
from app.container import ozon_price_change_service
from app.core.constants import OZON_API, OZON_PRICE_CHANGES
from app.core.constants import OzonPriceChangeState as State
from app.dto.identity import User
from app.dto.orders import OzonCredentials
from app.dto.ozon_price_changes import OzonPriceChangeRequest
from app.dto.ozon_promotions import OzonPromotions
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_http import AsyncHttp
from app.infrastructure.ozon_limits_repository import CONTROL
from app.infrastructure.ozon_price_changes_orm import OzonPriceChangeRecord, OzonPriceChangeReservation
from app.infrastructure.ozon_price_changes_repository import OzonPriceChangeRepository
from app.infrastructure.ozon_promotion_entry_orm import (
    OzonPromotionEntryRecord,
    OzonPromotionEntryReservation,
)
from app.ozon.tokens import OzonCredentialsNotFoundError
from app.web.json_gzip import JsonGzipMiddleware
from app.web.middleware import AuthenticationMiddleware
from app.web.routers.ozon_prices import router

T = datetime(2026, 12, 1, tzinfo=UTC)
STORE = "TRIS"
ARTICLE = "A-17"
API = OZON_PRICE_CHANGES.api
JOURNAL = table_for(OzonPriceChangeRecord)
RESERVES = table_for(OzonPriceChangeReservation)


class PriceScenario(IsolatedAsyncioTestCase):
    async def database(self):
        directory = self.enterContext(TemporaryDirectory())
        return AsyncDatabase(url="", path=Path(directory) / "price.db")

    def configure_promotions(self):
        promos = Mock(for_product=AsyncMock(side_effect=self.promotions))
        self.enterContext(patch("app.container.ozon_promotions_service", return_value=promos))

    async def asyncSetUp(self):
        self.db = await self.database()
        self.addAsyncCleanup(self.db.close)
        async with self.db.transaction(write=True) as conn:
            for table in (
                JOURNAL,
                RESERVES,
                table_for(OzonPromotionEntryReservation),
                table_for(OzonPromotionEntryRecord),
                CONTROL,
            ):
                await conn.run_sync(table.create)
        self.now = T
        self.repo = OzonPriceChangeRepository(self.db)
        self.calls = []
        self.imports = []
        self.replies = []
        self.archived = self.frozen = self.quarantine = self.incomplete = self.empty = False
        self.apply = True
        self.action_id = 1
        self.product = 77
        self.article = ARTICLE
        self.amounts = {
            "price": "1000",
            "currency_code": "RUB",
            "marketing_seller_price": "900",
            "old_price": "1500",
            "min_price": "500",
        }
        self.on_read = self.on_write = None
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.MockTransport(self.seller))
        )
        self.http = AsyncHttp(self.client)
        self.spawned = []
        self.resources = SimpleNamespace(
            database=self.db, http=self.http, spawn=self.spawn, prices=AsyncMock(), commissions=AsyncMock()
        )
        self.credentials = self.enterContext(
            patch(
                "app.container.get_order_credentials",
                side_effect=lambda store: OzonCredentials(client_id=store, api_key="synthetic"),
            )
        )
        self.enterContext(patch("app.container.datetime")).now.side_effect = lambda tz: self.now
        self.configure_promotions()
        self.enterContext(
            patch(
                "app.application.ozon_price_changes.settings",
                settings.model_copy(
                    update={"ozon_price_change_verify_interval_seconds": 0, "ozon_minimum_verify_attempts": 2}
                ),
            )
        )
        self.service = self.new_service()
        self.body = dict(store=STORE, article=ARTICLE, target_field="base_price", target_price="1100")
        self.user = User(id=1, full_name="Test", login="test", created_at=T)
        self.access = self.enterContext(
            patch("app.web.routers.ozon_prices.accessible_stores", return_value=[STORE])
        )
        self.stock = self.enterContext(
            patch("app.web.ozon_product_access.OzonStockRepository.work_state", return_value="active")
        )
        self.preview_settings = self.enterContext(
            patch("app.access.economics_preview.settings", Mock(economics_preview_enabled=True))
        )
        app = FastAPI()
        app.state.async_resources = self.resources
        app.include_router(router)
        app.add_middleware(JsonGzipMiddleware, matches=lambda scope: True, minimum_size=1000000, level=1)

        @app.middleware("http")
        async def authenticate(request, call_next):
            user_id = int(request.headers.get("X-Test-User", self.user.id))
            request.state.user = self.user.model_copy(update={"id": user_id})
            return await call_next(request)

        self.web = await self.enterAsyncContext(
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
                headers={"Accept": "application/json"},
            )
        )
        self.anonymous = await self.enterAsyncContext(
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=AuthenticationMiddleware(app)),
                base_url="http://test",
                headers={"Accept": "application/json"},
            )
        )

    def spawn(self, coroutine, *, name):
        task = asyncio.create_task(coroutine, name=name)
        self.spawned.append(task)
        return task

    def new_service(self, store=STORE):
        return ozon_price_change_service(self.resources, store)

    def offline(self):
        self.credentials.side_effect = OzonCredentialsNotFoundError
        self.calls.clear()

    def at(self, seconds):
        self.now = T + timedelta(seconds=seconds)

    async def promotions(self, article, product):
        return OzonPromotions.model_validate(
            dict(
                product_id=product,
                complete=not self.incomplete,
                checked_at=self.now,
                items=[
                    dict(
                        status="participating",
                        action=dict(id=self.action_id, title="Test", freeze_date=T if self.frozen else None),
                        product=dict(
                            id=product,
                            is_quarantined=self.quarantine,
                            website_prices={
                                "prices_by_schema": {
                                    "FBO": {
                                        "black_price": {"amount": 810, "currency": "RUB"},
                                        "green_price": {"amount": 729, "currency": "RUB"},
                                    }
                                }
                            },
                        ),
                    )
                ],
            )
        )

    async def seller(self, request):
        path = request.url.path
        store = request.headers["Client-Id"]
        self.calls.append((store, path))
        if path == OZON_API.product_info_path:
            return httpx.Response(
                200,
                json={
                    "items": [dict(id=77, offer_id=ARTICLE, is_archived=self.archived, is_autoarchived=False)]
                },
            )
        if path != OZON_PRICE_CHANGES.update_path:
            if self.on_read:
                await self.on_read(store)
            return httpx.Response(
                200,
                json={
                    "items": []
                    if self.empty
                    else [dict(product_id=self.product, offer_id=self.article, price=self.amounts)]
                },
            )
        item = json.loads(request.content)["prices"][0]
        self.imports.append((store, item))
        if self.on_write:
            await self.on_write()
        reply = self.replies.pop(0) if self.replies else "ok"
        if reply == "timeout":
            raise httpx.ReadTimeout("lost")
        if isinstance(reply, int):
            return httpx.Response(reply, headers={"Retry-After": "120"})
        rejected = reply == "reject"
        if self.apply and not rejected:
            self.amounts.update(item)
        row = dict(
            product_id=77,
            offer_id=ARTICLE,
            updated=not rejected,
            errors=[dict(code="denied")] if rejected else [],
        )
        return httpx.Response(200, json={"result": [row, row] if reply == "double" else [row]})

    async def preview(self, user=1, service=None, **changes):
        request = OzonPriceChangeRequest.model_validate(self.body | changes)
        view = await (service or self.service).preview(request, user, f"Author {user}")
        return await self.repo.get(view.id)

    async def claimed(self, **changes):
        op = await self.preview(**changes)
        self.assertTrue((await self.service.begin(op)).start)
        return await self.repo.get(op.id)

    async def run_plan(self, **changes):
        op = await self.claimed(**changes)
        await self.service.execute(op.id)
        return await self.repo.get(op.id)

    async def replace(self, op, **changes):
        revised = op.model_copy(update=changes)
        sent = revised.price_sent_at or revised.sent_at
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                update(JOURNAL)
                .where(JOURNAL.c.id == str(op.id))
                .values(
                    user_id=revised.user_id,
                    payload=revised.model_dump_json(),
                    state=revised.state.value,
                    sent_at=sent.isoformat() if sent else None,
                )
            )
        return revised

    async def sent(self, *, minimum=False, both=False, **changes):
        op = await self.claimed(new_min_price=550 if minimum or both else None, minimum_only=minimum)
        return await self.replace(
            op,
            **(
                dict(state=State.UNCERTAIN, sent_at=T, price_sent_at=None if minimum or both else T) | changes
            ),
        )

    async def seed_attempts(self, count):
        op = await self.preview()
        async with self.db.transaction(write=True) as conn:
            for i in range(count + 1):
                sent = T - timedelta(seconds=3601 if not i else 60 * i)
                past = op.model_copy(
                    update=dict(
                        id=uuid4(),
                        user_id=i + 1,
                        state=State.SUCCEEDED if i != 1 else State("closed_unconfirmed"),
                        sent_at=sent,
                        price_sent_at=sent,
                        created_at=sent,
                        updated_at=sent,
                    )
                )
                await conn.execute(
                    insert(JOURNAL).values(
                        id=str(past.id),
                        store_slug=STORE,
                        article=ARTICLE,
                        user_id=past.user_id,
                        state=past.state.value,
                        sent_at=sent.isoformat(),
                        created_at=sent.isoformat(),
                        payload=past.model_dump_json(),
                    )
                )

    async def owners(self):
        async with self.db.transaction() as conn:
            return set(await conn.scalars(select(RESERVES.c.operation_id)))

    async def check_closed(self, op, n=0):
        self.at(900)
        self.offline()
        view = await self.new_service().check(op)
        self.assertEqual(view.state, "closed_unconfirmed")
        self.assertEqual(view.issue, "verification_timeout")
        self.assertEqual((await self.repo.get(op.id)).state, view.state)
        self.assertFalse(await self.owners())
        self.assertFalse((await self.new_service().begin(op)).start)
        self.assertFalse(self.calls)
        self.assertEqual(len(self.imports), n)
        return view

    async def history(self):
        return await self.web.get(API, params={"store": STORE, "article": ARTICLE})

    async def post(self, op, action="confirm", **kwargs):
        return await self.web.post(
            f"{API}/{op.id}/{action}",
            params={"store": STORE},
            json=kwargs.pop("json", {"confirmed": True}),
            **kwargs,
        )

    async def plan_post(self, **changes):
        return await self.web.post(API + "/preview", json=self.body | changes)
