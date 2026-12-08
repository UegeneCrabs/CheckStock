import json
import shutil
import subprocess
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.dto.ozon_economics import OzonProduct, OzonProducts
from app.dto.ozon_product_list import OzonProductListItem
from app.infrastructure.ozon_list_cache import OzonListCache
from app.main import create_app
from app.web.json_gzip import OZON_API


def product(store, *, partial):
    day = "2026-11-20"
    value = None if partial else 0
    coverage = dict(
        dates=(),
        days=int(not partial),
        expected_days=1,
        complete=not partial,
        missing_dates=(day,) if partial else (),
        stale=partial,
    )
    daily = dict(
        day=day,
        inputs={},
        missing=("purchase",) if partial else (),
        issues=("advertising_partial",) if partial else (),
    )
    return OzonProduct.model_validate(
        {
            "marketplace": "OZON",
            "store_slug": store,
            "store_name": store,
            "id": store + "-one",
            "name": "Товар",
            "article": "one",
            "barcode": None,
            "mp_sku": None,
            "mp_product_id": None,
            "image_url": None,
            "rating": value,
            "reviews_count": value,
            "manager": None,
            "tag": None,
            "tag_data": {},
            "is_new": None,
            "sales_days": None,
            "price": {},
            "current_economics": {
                "turnover": value,
                "day_profit": value,
                "turnover_coverage": coverage,
                "calculation": daily,
            },
            "economics_7d": {
                "turnover": value,
                "turnover_coverage": coverage,
                "margin": value,
                "roi": value,
                "period_from": day,
                "period_to": day,
                "margin_coverage": coverage,
                "roi_coverage": coverage,
                "daily": [daily],
            },
            "advertising": {
                "drr": value,
                "spend": value,
                "ctr": value,
                "cpc": value,
                "clicks": value,
                "impressions": value,
                "orders_amount": value,
                "period_from": day,
                "period_to": day,
                "drr_coverage": coverage,
                "coverage": coverage,
                "spend_summary": {
                    "period": {"start": day, "end": day},
                    "amount": value,
                    "days": [],
                    "complete": not partial,
                    "stale": partial,
                },
            },
            "stock": {
                "total": value,
                "fbs": value,
                "fbo": value,
                "fulfillment": value,
                "inbound": value,
                "inbound_partial": partial,
                "inbound_state": "unavailable",
                "days": value,
                "state": None,
                "period_days": 21,
                "orders_21d": value,
                "average_daily_orders": value,
                "coverage": coverage,
            },
            "details": dict.fromkeys(
                (
                    "purchase_cost",
                    "fulfillment_cost",
                    "team_commission_percent",
                    "source_sheet_title",
                    "source_row",
                    "source_synced_at",
                )
            ),
            "data_issues": [{"code": "source_error", "source": "advertising", "detail": "sync_failed"}]
            if partial
            else [],
        }
    )


class ProductListTests(unittest.IsolatedAsyncioTestCase):
    def assert_projection(self, light, full):
        if isinstance(light, dict):
            for key, value in light.items():
                if key == "diagnostic_days":
                    restored = {
                        day: (group["missing"], group["issues"]) for group in value for day in group["days"]
                    }
                    self.assertEqual(
                        restored,
                        {
                            d["day"]: (d["missing"], d["issues"])
                            for d in full["daily"]
                            if d["missing"] or d["issues"]
                        },
                    )
                else:
                    self.assert_projection(value, full[key])
        elif isinstance(light, list):
            self.assertEqual(len(light), len(full))
            for a, b in zip(light, full, strict=True):
                self.assert_projection(a, b)
        else:
            self.assertIs(type(light), type(full))
            self.assertEqual(light, full)

    @unittest.skipUnless(shutil.which("node"), "Для проверки клиентских итогов нужен Node.js")
    def test_existing_weighted_totals(self):
        """Тест-кейс: итоговые строки реального клиента на смешанном наборе данных двух кабинетов."""
        rows = []
        for store, profit, units, cost in (("a", "30", "2", "80"), ("b", "-5", "1", "20")):
            row = product(store, partial=store == "b").model_dump(mode="json")
            row["current_economics"].update(
                day_profit=profit, expected_buyouts=units, day_purchase_value=cost
            )
            row["economics_7d"].update(margin=float(profit), roi_purchase_value=cost)
            row["advertising"]["spend_summary"]["amount"] = "0" if store == "a" else "15.25"
            rows.append(OzonProduct.model_validate(row))
        data = [
            [r.model_dump(mode="json") for r in rows],
            [OzonProductListItem.model_validate(r).model_dump(mode="json") for r in rows],
        ]
        command = [shutil.which("node") or "node", str(Path(__file__).with_name("ozon_list_totals.cjs"))]
        result = subprocess.run(command, input=json.dumps(data).encode(), capture_output=True, check=True)
        totals = json.loads(result.stdout)
        self.assertAlmostEqual(totals["dayMargin"], 25 / 3)
        self.assertEqual(totals["periodRoi"], 25)
        self.assertEqual(totals["ads"], 15.25)

    async def test_list_filters_permissions_and_projection(self):
        """Тест-кейс: реальный HTTP-контракт, одинаковый артикул двух кабинетов, null, ноль и ошибки."""
        products = (product("b", partial=True), product("a", partial=False))
        reports = []

        async def fetch(resources, query, *, custom, list_only, today):
            self.assertTrue(list_only)
            report = OzonProducts(
                products=tuple(p for p in products if p.store_slug in query.stores),
                period_mode="custom" if custom else "preset",
                period_from=query.period_from,
                period_to=query.period_to,
                period_days=(query.period_to - query.period_from).days + 1,
                last_complete_day=date(2026, 11, 26),
            )
            reports.append((query, report))
            return report

        identity = SimpleNamespace(user_for_token=Mock(return_value=SimpleNamespace(is_active=True)))
        with (
            patch(
                "app.main.settings",
                settings.model_copy(update={"ozon_json_gzip": True, "json_gzip_min_bytes": 0}),
            ),
            patch("app.web.routers.ozon_economics.require_preview"),
            patch("app.web.routers.ozon_economics.accessible_stores", return_value=("b", "a", "empty")),
            patch("app.web.routers.ozon_economics.load_products", new_callable=AsyncMock) as load,
        ):
            load.side_effect = fetch
            app = create_app(SimpleNamespace(identity=identity))
            config = settings.model_copy(
                update={"ozon_list_cache_enabled": False, "ozon_full_cache_enabled": False}
            )
            list_cache = OzonListCache(config, AsyncMock())
            self.addAsyncCleanup(list_cache.close)
            app.state.async_resources = SimpleNamespace(ozon_list_cache=list_cache)
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                path = OZON_API + "/products"
                self.assertEqual(
                    (await client.get(path, headers={"Accept": "application/json"})).status_code, 401
                )
                client.cookies.set("paketa_session", "local-test")
                for q, status in (
                    ("?store=hidden", 403),
                    ("?article=one", 422),
                    ("?date_from=2026-11-20", 422),
                    ("?period_days=0", 422),
                ):
                    self.assertEqual((await client.get(path + q)).status_code, status)
                load.assert_not_awaited()
                for q, keys, mode, period_days in (
                    ("", ["b", "a"], "preset", 7),
                    ("?period_days=14", ["b", "a"], "preset", 14),
                    ("?store=a", ["a"], "preset", 7),
                    ("?store=empty", [], "preset", 7),
                    ("?date_from=2026-11-20&date_to=2026-11-26", ["b", "a"], "custom", 7),
                ):
                    response = await client.get(path + q, headers={"Accept-Encoding": "gzip"})
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.headers["content-encoding"], "gzip")
                    data = response.json()
                    self.assertEqual([p["store_slug"] for p in data["products"]], keys)
                    self.assertEqual((data["period_mode"], data["period_days"]), (mode, period_days))
                    self.assert_projection(data, reports[-1][1].model_dump(mode="json"))
                    if mode == "custom":
                        self.assertEqual(
                            (data["period_from"], data["period_to"]), ("2026-11-20", "2026-11-26")
                        )
                complete = data["products"][1]
                self.assertEqual(complete["advertising"]["spend_summary"]["amount"], "0")
                self.assertIsNone(data["products"][0]["advertising"]["spend_summary"]["amount"])
