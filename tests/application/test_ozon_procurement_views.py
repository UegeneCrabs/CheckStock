from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import FastAPI
from sqlalchemy import select

from app.access import economics_preview
from app.core.constants import JOBS
from app.dto.identity import User
from app.dto.ozon_procurement import ProcurementItem
from app.infrastructure.async_job_repository import RUNS, SCHEDULES, STATES
from app.web.routers import integrations
from tests.application.test_ozon_procurement import economics, product
from tests.integrations.test_ozon_procurement_sheet import ScheduledSheetCase

NAME = JOBS.ozon_procurement.name
URL = "/api/admin/integrations/sync-jobs"
HISTORY = f"{URL}/{NAME}/history"


class ProcurementApiCase(ScheduledSheetCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        app = FastAPI()
        app.include_router(integrations.router)
        app.state.async_resources = self.flow.resources
        user = User(id=2, full_name="Test", login="test", created_at=self.flow.now)

        @app.middleware("http")
        async def authenticate(request, call_next):
            request.state.user = user
            return await call_next(request)

        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        )
        jobs = tuple(
            job for job in integrations.job_definitions() if job.name in (NAME, "wb_advertising_sync")
        )
        self.enterContext(patch.object(integrations, "job_definitions", return_value=jobs))
        self.enterContext(
            patch.object(
                integrations, "_sync_states", side_effect=lambda user: [{"name": "wb_advertising_sync"}]
            )
        )
        self.preview(True)
        self.item = ProcurementItem(
            product=product(store="tris", article="SECRET-123"),
            seller=Decimal(60),
            storefront=Decimal(40),
            has_margin_snapshot=True,
            economics=economics(purchase=400, expenses=20, orders=5, buyout=80),
        )
        self.load = AsyncMock(return_value=(self.item,))
        self.flow.service.source.load = self.load

    def preview(self, enabled):
        self.enterContext(
            patch.object(
                economics_preview,
                "settings",
                economics_preview.settings.model_copy(update={"economics_preview_enabled": enabled}),
            )
        )

    async def get(self, url):
        response = await self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return response.json()

    async def check_api(self, status):
        state = next(s for s in (await self.get(URL))["states"] if s["name"] == NAME)
        runs = (await self.get(HISTORY))["runs"]
        self.assertEqual(state["status"], status)
        self.assertEqual(runs[0]["status"], status)
        self.assertEqual(state["error"], runs[0]["error"])
        async with self.db.transaction() as conn:
            schedule = (await conn.execute(select(SCHEDULES).where(SCHEDULES.c.name == NAME))).one()
        self.assertIsNone(schedule.active_run_id)
        self.assertEqual(state["next_run_at"], schedule.next_run_at)
        if status != "success":
            self.assertEqual(state["last_success_at"], self.flow.previous_success)
        return state, runs


class ProcurementApiTests(ProcurementApiCase):
    # Тест-кейс: Частичная попытка и безопасная сводка
    # allureid: 1bd4beab-d614-491f-a966-1abe0ae6ffe3
    async def test_safe_summary(self):
        """Тест-кейс: Частичная попытка и безопасная сводка.
        Ожидается все причины без повторного подсчёта товара и раскрытия значений.
        """
        # Given
        from app.core.constants import ProcurementAdReason
        from app.dto.ozon_procurement import ProcurementAd

        first = replace(self.item, storefront=None, card=Decimal(36))
        second = replace(
            first, product=product("tris", "SECRET-456"), has_margin_snapshot=False, economics=None
        )
        third = replace(
            self.item,
            product=product("toyka"),
            card=Decimal(36),
            advertising=(ProcurementAd(store="toyka", source="CPC", reason=ProcurementAdReason.MISSING),),
        )
        fourth = replace(
            self.item,
            product=product("gogol"),
            card=Decimal(36),
            economics=economics(purchase=400, expenses=20, orders=None, buyout=80, advertising=150),
        )

        async def load(stores, day):
            state = next(s for s in (await self.get(URL))["states"] if s["name"] == NAME)
            self.assertEqual(state["status"], "running")
            return first, second, third, fourth

        self.load.side_effect = load
        async with self.db.transaction(write=True) as conn:
            self.flow.previous_success = "2026-12-15T02:06:00+00:00"
            await conn.execute(
                STATES.update()
                .where(STATES.c.name == NAME)
                .values(last_success_at=self.flow.previous_success)
            )
        # When
        with patch("app.infrastructure.async_job_repository.diagnostic") as logs:
            await self.flow.step()
        # Then
        state, runs = await self.check_api("partial")
        self.assertEqual(datetime.fromisoformat(state["next_run_at"]), self.flow.now + timedelta(seconds=60))
        for reason in (
            "products=4",
            "missing_prices 2026-12-15 tris F,L count=2",
            "missing_economics 2026-12-15 tris H,I,J,K",
            "advertising_pending 2026-12-15 toyka I,J,K",
            "CPC",
            "orders_incomplete 2026-12-15 gogol I,J,K",
        ):
            self.assertIn(reason, state["error"])
        for secret in ("SECRET", "4000123456", "2000123456", "001-07", "150.0"):
            self.assertNotIn(secret, str((state, runs, self.flow.google.markers, logs.call_args_list)))

    # Тест-кейс: Смена статуса в API
    # allureid: fc62c6ef-503b-4245-bcf6-28011c014ae5
    async def test_changing_status(self):
        """Тест-кейс: Смена статуса в API.
        Ожидается сохранение трёх отдельных попыток с обновлением времени только при успехе.
        """
        # Given
        await self.flow.step()
        await self.check_api("partial")
        self.flow.now += timedelta(seconds=60)
        self.load.return_value = (replace(self.item, card=Decimal(36)),)
        self.flow.google.fault = "reject"
        # When
        await self.flow.step()
        failed, _ = await self.check_api("error")
        self.assertEqual(failed["error"], "publication_failed 2026-12-15")
        self.flow.google.fault = ""
        self.flow.now += timedelta(seconds=300)
        await self.flow.step()
        # Then
        state, runs = await self.check_api("success")
        self.assertEqual([x["status"] for x in runs[:3]], ["success", "error", "partial"])
        self.assertTrue(all(x["error"] for x in runs[1:3]))
        self.assertEqual(runs[1]["error"], failed["error"])
        self.assertEqual(datetime.fromisoformat(state["last_success_at"]), self.flow.now)
        self.assertEqual(
            datetime.fromisoformat(state["next_run_at"]),
            self.flow.now.replace(hour=5, minute=0) + timedelta(days=1),
        )

    # Тест-кейс: Прежние записи
    # allureid: ba1e8cb3-862e-4474-832c-ae8f383bdab5
    async def test_legacy_runs(self):
        """Тест-кейс: Прежние записи.
        Ожидается сохранение старой истории и нового итога.
        """
        # Given
        stamp = (self.flow.now - timedelta(hours=1)).astimezone(UTC).isoformat()
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                RUNS.insert().values(
                    id="old",
                    name=NAME,
                    status="error",
                    trigger="scheduled",
                    started_at=stamp,
                    finished_at=stamp,
                    error="legacy",
                )
            )
        # When
        await self.flow.step()
        # Then
        state, runs = await self.check_api("partial")
        self.assertEqual(
            [(x["status"], x["error"]) for x in runs[1:]], [("error", "legacy"), ("success", None)]
        )
        self.assertIn("missing_prices", state["error"])

    # Тест-кейс: Нет доступа к снабжению
    # allureid: 873adc21-70fd-4278-a0c4-b3f527b4152f
    async def test_hidden_job(self):
        """Тест-кейс: Нет доступа к снабжению.
        Ожидается исключение из обоих списков и закрытие прямой истории.
        """
        # Given
        self.preview(False)
        # When
        states = await self.get(URL)
        catalog = await self.get(URL + "/catalog")
        response = await self.client.get(HISTORY)
        # Then
        for data in (states, catalog):
            self.assertNotIn(NAME, str(data))
            self.assertIn("wb_advertising_sync", str(data))
        self.assertEqual(response.status_code, 404)
        self.assertNotIn("runs", response.text)

    # Тест-кейс: Ручной запуск запрещён
    # allureid: c1c7f73b-b347-4e2d-b421-5373b5240f51
    async def test_no_manual_run(self):
        """Тест-кейс: Ручной запуск запрещён.
        Ожидается запрет внеплановой попытки при доступном чтении.
        """
        # Given
        await self.flow.step()
        before = await self.check_api("partial")
        snapshot = self.flow.google.snapshot()
        # When
        response = await self.client.post(f"{URL}/{NAME}/run", headers={"Origin": "http://test"})
        # Then
        self.assertEqual(response.status_code, 404)
        self.assertFalse(response.json()["ok"])
        self.assertEqual(before, await self.check_api("partial"))
        self.assertEqual(self.flow.google.snapshot(), snapshot)
