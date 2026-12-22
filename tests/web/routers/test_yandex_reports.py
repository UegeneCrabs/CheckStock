import io
import json
import runpy
import sys
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.agents import yandex_reports as agent
from app.dto.agent_query import ReportQuery
from app.dto.yandex_unit_economics import YandexLoadedProduct
from app.economics.yandex import reports as ym
from app.economics.yandex import target_prices as targets
from app.infrastructure.database import database_for_path
from app.infrastructure.orm import OrmBase
from app.repositories import yandex_storefront
from app.web.routers import yandex_reports as web
from app.yandex.economics_models import CalculatorAdvertising, EconomicsState, EconomicsTariff

DAY = "2026-10-01"
START = date.fromisoformat(DAY)
END = date(2026, 10, 3)
VALUES = dict(
    seller_price=500,
    buyer_price=450,
    pay_price=430,
    purchase_price=100,
    commission_percent=10,
    buyout_percent=90,
    delivery_cost=30,
    fulfillment_cost=0,
    transit_cost=0,
    company_commission_percent=0,
    vat_percent=0,
    usn_percent=0,
    loss_percent=0,
    disposal_cost=0,
    payment_acceptance=1,
    acquiring_percent=1.6,
    length=10,
    width=10,
    height=10,
    weight=1,
)
PERIOD = dict(date_from=DAY, date_to=END.isoformat(), page_size=25, daily_details=1)
FILTERS = dict(subject="Категория А", manager="Ирина")


def state(purchase=100):
    return EconomicsState(
        values={**VALUES, "purchase_price": purchase},
        origins={},
        revision=0,
        overrides={},
        cabinet_revision=0,
        pricing=yandex_storefront.resolved_prices(None),
        category={},
        category_commission={"valid": False},
        tariff=EconomicsTariff(valid=True, approximate=False, services=[]),
    )


class ReportTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(web.router)

        @app.middleware("http")
        async def auth(request, call_next):
            request.state.user = None
            return await call_next(request)

        @app.get("/api/agent/v1/{name}")
        async def read(name: str, request: Request):
            return await agent.execute(name, ReportQuery.model_validate(dict(request.query_params)), None)

        self.client = self.enterContext(TestClient(app))
        self.mock(web, "coerce_user", None)
        self.mock(web, "stores_for", ("alpha", "beta"))
        self.mock(web, "user_key", "test")
        self.enterContext(patch.object(web.reports_cache, "get", side_effect=lambda key, fn: fn()))

    def mock(self, module, key, value):
        return self.enterContext(patch.object(module, key, return_value=value))

    def products(self, amounts):
        catalog = []
        products = []
        orders = []
        history = []
        for i, amount in enumerate(amounts):
            sku = "SKU-" + chr(65 + i)
            last = i == len(amounts) - 1
            catalog.append(
                dict(
                    article=sku,
                    name=sku,
                    image_url="",
                    store_slug="alpha",
                    store_name="Alpha",
                    subject="Категория Б" if last else "Категория А",
                    manager="Иван" if last else "Ирина",
                    code="A",
                )
            )
            products.append(
                dict(
                    store_slug="alpha",
                    article=sku,
                    name=sku,
                    price=dict(current=500, with_spp=450),
                    rating=None,
                    reviews_count=None,
                    is_new=None,
                    current_economics=dict(margin=None, roi=None, period_to=DAY),
                    economics_7d=dict(margin=None),
                    data_errors=[],
                    tag_data={},
                    stock=dict(
                        total=1,
                        fbs=1,
                        fbo=0,
                        fulfillment=0,
                        sellable=1,
                        inbound=0,
                        inbound_partial=False,
                        inbound_message="",
                        days=1,
                        average_daily_orders=1,
                    ),
                    advertising=dict(
                        drr=None,
                        ctr=None,
                        cpc=None,
                        sales_spend=None,
                        sales_revenue=None,
                        sales_drr=None,
                        impression_spend=None,
                        impressions_order_basis=None,
                        impressions_drr=None,
                    ),
                )
            )
            orders.append(
                dict(
                    article=sku,
                    day=DAY,
                    orders_count=1,
                    orders_amount=amount,
                    cancel_count=0,
                    cancel_amount=0,
                )
            )
            history.append(dict(article=sku, day=DAY, scheme="COMMON", data=dict(day=DAY, inputs=VALUES)))
        self.mock(web, "stores_for", ("alpha",))
        self.mock(ym, "catalog", catalog)
        self.mock(ym, "load_products", [YandexLoadedProduct.model_validate(p) for p in products])
        self.mock(ym, "get_products_with_stock_history", set())
        self.mock(ym.economics, "context", SimpleNamespace(settings=[]))
        self.mock(ym.economics, "effective", state())
        self.mock(ym.repository, "history", history)
        self.mock(ym.metrics, "get_history", None).side_effect = lambda store, kind, *args: (
            orders if kind == "orders" else [],
            {DAY, "2026-10-02"},
        )

    def profit(self, **params):
        result = self.client.get(web.API + "/unit-profit", params={**PERIOD, **params})
        self.assertEqual(result.status_code, 200)
        return result.json()

    # Тест-кейс: Товары и дни.
    # allureid: 1aaaef06-ace3-498a-bd9d-52a261491939
    def test_products(self):
        """Тест-кейс: Товары и дни.
        Ожидается стабильный отбор, ноль и пропуски на разных датах.
        """
        # Given
        self.products([100] * 2 + list(range(101, 125)) + [999])
        # When
        a, b = [self.profit(page=p, **FILTERS) for p in (1, 2)]
        one = self.profit(article="SKU-A", **FILTERS)
        report = ym.load_rows(("alpha",), None, START, END, collect_details=True)
        # Then
        self.assertEqual((len(a["rows"]), len(b["rows"]), a["pagination"]["total_count"]), (25, 1, 26))
        self.assertEqual(a["totals"], b["totals"])
        self.assertEqual(a["rows"][-1]["article"], "SKU-A")
        self.assertEqual(b["rows"][0]["article"], "SKU-B")
        self.assertEqual(one["rows"], a["rows"][-1:])
        self.assertEqual(a["manager_scope"], dict(restricted=False, matched=True))
        self.assertEqual(len(a["filters"]["articles"]), 27)
        self.assertEqual([d["orders_count"] for d in one["rows"][0]["daily_calculations"]], [1, 0, None])
        self.assertEqual(report.rows[0].orders_amount, 999)
        self.assertEqual(report.details[0].saved[0].orders_count, 1)

    # Тест-кейс: Категории.
    # allureid: ae089781-25cd-4c5e-a94e-e12386879c91
    def test_categories(self):
        """Тест-кейс: Категории.
        Ожидается общий итог без пагинации.
        """
        # Given
        self.products([100, 300, 200])
        # When
        data = self.profit(group_by="subject", page=2)
        # Then
        self.assertEqual([r["orders_amount"] for r in data["rows"]], [400, 200])
        self.assertEqual(data["totals"], self.profit()["totals"])
        self.assertEqual(data["totals"]["orders_amount"], 600)
        self.assertEqual(
            (
                data["daily_details"],
                data["pagination"]["enabled"],
                data["pagination"]["page"],
                data["category_rows"],
            ),
            (False, False, 1, []),
        )

    def target(self, store, sku, purchase):
        return targets.calculate_row(
            targets.TargetProductHistory(
                store_slug=store,
                store_name=store,
                article=sku,
                name=sku,
                image_url="",
                manager=None,
                code="A",
                orders_amount=100,
                margin_complete=True,
                margin_missing_days=[],
                roi=20,
            ),
            state(purchase),
            targets.TargetGoal(8, 50, 8, 50, False, 0),
            targets.TargetAdvertising(complete=True, days=7, missing_orders_dates=[], drr=10, message=""),
        )

    def target_report(self, *rows):
        self.mock(
            targets,
            "load",
            targets.TargetPriceReport(
                ok=True, marketplace="YANDEX MARKET", period_from=DAY, period_to=END.isoformat(), rows=rows
            ),
        )

    # Тест-кейс: Целевые цены.
    # allureid: 8542bdeb-cf0f-4533-bb07-9ce88e22b0fa
    def test_target(self):
        """Тест-кейс: Целевые цены.
        Ожидается расчёт только при известной закупке.
        """
        # Given
        self.products([300, 100])
        self.mock(ym.economics, "effective", None).side_effect = lambda store, article, *args, **kwargs: (
            state(100 if article == "SKU-A" else None)
        )
        self.mock(targets, "weekly_history", None)
        self.mock(
            targets,
            "product_drr",
            CalculatorAdvertising.model_construct(
                complete=True, days=7, missing_orders_dates=[], drr=10, message=""
            ),
        )
        clock = self.enterContext(patch.object(targets, "datetime", wraps=datetime))
        clock.now.return_value = datetime(2026, 10, 8)
        # When
        row = targets.load(("alpha",), None).rows[0]
        a, b = self.client.get(web.API + "/target-price").json()["rows"]
        # Then
        self.assertEqual(a["current_price"], 430)
        self.assertEqual(a["current_drr"], 10)
        self.assertIsNotNone(a["target_price"], a["target_warnings"])
        self.assertIsNone(b["target_price"])
        self.assertNotIn("target_calculation", b)
        self.assertIn("Нет положительной закупочной стоимости для расчёта ROI.", b["target_warnings"])
        self.assertEqual(row.calculator_values.pay_price, a["target_price"])
        self.assertEqual(row.source_values.purchase_price, 100)
        self.assertEqual(row.target_calculation.roi, a["target_actual_roi"])

    # Тест-кейс: Прибыль агента.
    # allureid: 0a163806-ae34-46a1-a084-400da37f2b59
    def test_agent(self):
        """Тест-кейс: Прибыль агента.
        Ожидается доступ к частичной прибыли по страницам.
        """
        # Given
        self.products([100, 300, 200])
        query = ReportQuery(
            store="alpha",
            marketplace="YANDEX MARKET",
            manager="Ирина",
            date_from=START,
            date_to=END,
            limit=1,
            order="asc",
            sort_by="article",
        )
        # When
        result = agent.load("profit", query, None)
        a, b = [
            self.client.get(
                "/api/agent/v1/profit", params={**query.model_dump(exclude_unset=True), "offset": i}
            ).json()
            for i in (0, 1)
        ]
        # Then
        self.assertEqual((a["total_rows"], a["next_offset"], b["rows"][0]["article"]), (2, 1, "SKU-B"))
        row = a["rows"][0]
        self.assertEqual((row["article"], row["margin"], row["roi"]), ("SKU-A", None, None))
        self.assertNotIn("daily_calculations", row)
        self.assertIsNotNone(row["report_margin"])
        self.assertIsNotNone(row["report_roi"])
        self.assertEqual(row["report_margin"], self.profit(article="SKU-A")["rows"][0]["margin"])
        self.assertEqual(result.context.basis, "period_orders_not_confirmed_sales")
        self.assertEqual(result.rows[0].article, "SKU-B")

    # Тест-кейс: Книга прибыли.
    # allureid: 604e87e1-d1e9-4b6e-946e-6806db21cd2d
    def test_book(self):
        """Тест-кейс: Книга прибыли.
        Ожидается выгрузка всех дней и товаров с нулями и пропусками.
        """
        # Given
        self.products([100] * 26 + [999])
        # When
        book = load_workbook(
            io.BytesIO(
                self.client.get(
                    web.PAGES + "/unit-profit.xlsx",
                    params={**PERIOD, **FILTERS, "group_by": "subject", "page": 2},
                ).content
            )
        )
        # Then
        self.assertEqual(book.sheetnames, ["Юниточная прибыль ЯМ", "Расчёт по дням", "Источники"])
        summary, daily, _ = book.worksheets
        self.assertEqual(
            (summary["A3"].value, summary["A4"].value, summary["G4"].value), ("Итого", "Категория А", 2600)
        )
        self.assertEqual(
            [cell.value for cell in summary[2]], [label for _, label in web.report_export.SUMMARY]
        )
        self.assertEqual(
            [cell.value for cell in daily[2][3:]], [label for _, label in web.report_export.DAILY]
        )
        self.assertEqual(daily.max_row, 80)
        self.assertEqual((daily["E4"].value, daily["E4"].data_type, daily["E5"].value), (0, "n", None))

    # Тест-кейс: Книга целевых цен.
    # allureid: 1f7c8021-3895-4b0b-a05e-0e0e4e89c2b7
    def test_target_book(self):
        """Тест-кейс: Книга целевых цен.
        Ожидается порядок выбранных пар кабинет и артикул.
        """
        # Given
        self.target_report(
            self.target("alpha", "SKU", 100),
            self.target("beta", "SKU", 200),
            self.target("alpha", "OTHER", 100),
        )
        # When
        result = self.client.post(
            web.API + "/target-price.xlsx",
            json={"rows": [dict(store_slug=s, article="SKU") for s in ("beta", "alpha")]},
        )
        sheet = load_workbook(io.BytesIO(result.content)).active
        # Then
        self.assertEqual(sheet.max_row, 4)
        self.assertEqual([cell.value for cell in sheet[2]], [label for _, label in web.report_export.TARGET])
        self.assertEqual((sheet["C3"].value, sheet["C4"].value), ("beta", "alpha"))
        self.assertEqual(sheet["H3"].data_type, "n")
        self.assertGreater(sheet["H3"].value, sheet["H4"].value)

    # Тест-кейс: Импорт.
    # allureid: 817576a6-df3a-49f9-bd8e-f80d0fd6adb9
    def test_import(self):
        """Тест-кейс: Импорт.
        Ожидается сохранение исходных метаданных и ручных значений.
        """
        # Given
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("app.repositories.core.DB_PATH", root / "db.sqlite"))
        db = database_for_path(root / "db.sqlite")
        self.addCleanup(db.dispose)
        OrmBase.metadata.create_all(db.engine)
        self.mock(ym.db, "init_db", None)
        self.mock(ym.economics, "bootstrap_1c", None)
        self.mock(ym.economics, "capture_today", SimpleNamespace(captured=0))
        self.mock(ym.yandex_assortment, "active_articles", {"SKU-A"})
        ym.repository.save_source("alpha", "SKU-A", "initial:FBY", {"purchase_price": 100})
        ym.repository.save_settings("alpha", "SKU-A", "COMMON", {"commission_percent": 3}, 0, "test")
        path = root / "input.json"
        original = [{"row": 7, "extra": None}, 4]
        # When
        for source in (original, "new"):
            path.write_text(
                json.dumps(
                    [
                        dict(
                            store_slug="alpha",
                            article=sku,
                            scheme="FBY",
                            values=dict(purchase_price=999, fulfillment_cost=0),
                            source=source,
                        )
                        for sku in ("SKU-A", "SKU-B")
                    ]
                )
            )
            with (
                patch.object(sys, "argv", ["import", "--input", str(path)]),
                redirect_stdout(io.StringIO()) as out,
            ):
                module = runpy.run_module("scripts.imports.import_yandex_economics", run_name="__main__")
            # Then
            self.assertEqual(json.loads(out.getvalue()), dict(imported=1, skipped_inactive=1, captured=0))
            saved = ym.repository.sources("alpha")
            self.assertEqual(
                saved["SKU-A", "initial:FBY"]["values"], dict(purchase_price=100, fulfillment_cost=0)
            )
            self.assertEqual(saved["SKU-A", "migration:FBY"]["values"], original)
            self.assertEqual(len(saved), 2)
            self.assertEqual(
                ym.repository.settings("alpha", "SKU-A", "COMMON")["values"]["commission_percent"], 3
            )
        self.assertEqual(module["rows"][0].values.fulfillment_cost, 0)

    # Тест-кейс: Калькулятор агента.
    # allureid: 412ec2c3-4fc1-4bc3-a49f-469eeecedc8c
    def test_calculator(self):
        """Тест-кейс: Калькулятор агента.
        Ожидается сохранённый сценарий с ручными значениями.
        """
        # Given
        self.mock(ym, "catalog", [dict(article="SKU", name="A")])
        data = SimpleNamespace(
            calculator_values={"fulfillment_cost": 0, "disposal_cost": None},
            calculator_origins={"fulfillment_cost": "manual"},
            calculator_result={"margin": None},
            calculator_pricing=yandex_storefront.resolved_prices(None),
            calculator_tariff=EconomicsTariff(
                valid=True, approximate=False, services=[{"type": "DELIVERY", "amount": 0}]
            ),
            calculator_advertising=CalculatorAdvertising.model_construct(spend=0),
        )
        self.mock(ym.economics, "detail", data)
        # When
        payload = self.client.get(
            "/api/agent/v1/profit-calculator",
            params=dict(store="alpha", marketplace="YANDEX MARKET", article="SKU"),
        ).json()
        # Then
        self.assertEqual(
            payload["context"], dict(mode="saved_calculator", basis="one_unit", marketplace="YANDEX MARKET")
        )
        row = payload["rows"][0]
        self.assertEqual(row["inputs"], data.calculator_values)
        self.assertEqual(row["results"], data.calculator_result)
        self.assertEqual(row["origins"], data.calculator_origins)
        self.assertEqual(row["advertising"], {"spend": 0})
        self.assertEqual(row["pricing"], state().model_dump()["pricing"])
        self.assertEqual(row["tariff"], data.calculator_tariff.model_dump(exclude_unset=True))
