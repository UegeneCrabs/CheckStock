import unittest
from datetime import datetime
from unittest.mock import patch

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.analytics import ephemerides
from app.wb import api
from app.web.routers import ephemerides as routes
from tests.analytics.ephemerides_fixture import ReportData


class TestClock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 16, 12, tzinfo=tz)


class WbEphemeridesApiTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(routes.router)

        @app.middleware("http")
        async def signed_in(request: Request, call_next):
            request.state.user = {"login": "test"}
            return await call_next(request)

        self.data = ReportData()
        self.data.product()
        self.data.product(store="tris")
        self.enterContext(self.data.sources())
        for module in (routes, ephemerides):
            self.enterContext(patch.object(module, "datetime", TestClock))
        self.enterContext(patch.object(routes, "accessible_stores", return_value=("rimili",)))
        goals = self.enterContext(patch.object(routes, "ephemerides_goal_repository")).return_value
        goals.for_weeks.return_value = {}
        self.wb = self.enterContext(
            patch.object(api, "request", side_effect=AssertionError("unexpected WB call"))
        )
        self.client = self.enterContext(TestClient(app))

    # Тест-кейс: Ответ API и доступ.
    # allureid: 3e4af6c4-5b5f-4658-96a7-1e4f8a649ecb
    def test_report_scope(self):
        """Тест-кейс: Ответ API и доступ.

        Ожидается ответ с доступным магазином и обеими неделями без запуска сбора.
        """
        # Given
        self.data.history("2026-12-10", "70/10/over/04")
        self.data.funnel("2026-12-06", 200, 40, 4)
        self.data.funnel("2026-12-10", 100, 10, 3)
        self.data.funnel("2026-12-10", 500, 100, 6, store="tris")
        # When
        response = self.client.get("/api/analytics/ephemerides?week=2026-12-09")
        # Then
        self.assertEqual(response.status_code, 200)
        report = response.json()
        self.assertEqual(report["current"]["start"], "2026-12-07")
        self.assertEqual([r["store_slug"] for r in report["rows"]], ["rimili"])
        row = report["rows"][0]
        self.assertEqual((row["stockStatus"], row["stockEnds"]), ("over", "04"))
        self.assertEqual((row["previous"]["cartConversion"], row["previous"]["orderConversion"]), (20, 10))
        self.assertEqual((row["current"]["cartConversion"], row["current"]["orderConversion"]), (10, 30))
        for period, opens in (("current", 100), ("previous", 200)):
            self.assertEqual(row[period]["weights"]["cartOpens"], opens)
            self.assertEqual(
                row[period]["coverage"]["orderConversionDetails"],
                {"expected": 7, "known": 1, "complete": False},
            )
        self.wb.assert_not_called()

    # Тест-кейс: Неверный период.
    # allureid: f1e8de25-0d81-4590-bcbd-03303e1c8912
    def test_future_week(self):
        """Тест-кейс: Неверный период.

        Ожидается отказ до запроса данных.
        """
        # Given
        future = "2026-12-21"
        # When
        response = self.client.get("/api/analytics/ephemerides", params={"week": future})
        # Then
        self.assertEqual(response.status_code, 422)
        self.assertIn("текущую", response.json()["detail"])
        self.wb.assert_not_called()
