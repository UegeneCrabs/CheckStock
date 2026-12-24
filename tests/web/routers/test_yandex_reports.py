import asyncio
import io
import json
import runpy
import sys
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime
from enum import StrEnum
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, get_ident, local
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.agents import extended_reports, yandex_price_history
from app.agents import yandex_reports as agent
from app.agents.catalog import documentation
from app.agents.schema import build_analytics_schema
from app.core.stores import STORES
from app.dto.agent_query import ReportQuery
from app.dto.identity import User
from app.dto.yandex_economics import EconomicsOrigins, EconomicsResult, StoredValues
from app.dto.yandex_unit_economics import YandexLoadedProduct
from app.economics.yandex import reports as ym
from app.economics.yandex import target_prices as targets
from app.infrastructure.database import database_for_path
from app.infrastructure.orm import OrmBase
from app.repositories import yandex_storefront
from app.web.routers import agent_full
from app.web.routers import yandex_reports as web
from app.web.routers.agent_analytics import employee
from app.yandex.economics_history import ChartPoint, ProductEconomicsHistory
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

        app.include_router(agent_full.router, prefix="/api/agent/v1")
        self.app = app
        self.employee = User(id=1, full_name="Ирина", login="test", created_at=datetime(2025, 6, 1))
        app.dependency_overrides[employee] = lambda: self.employee
        self.enterContext(patch.dict(STORES, {"alpha": STORES["rimili"]}))

        self.client = self.enterContext(TestClient(app))
        self.mock(web, "coerce_user", None)
        self.mock(web, "stores_for", ("alpha", "beta"))
        self.mock(web, "user_key", "test")
        self.enterContext(patch.object(web.reports_cache, "get", side_effect=lambda key, fn: fn()))

    def mock(self, module, key, value):
        return self.enterContext(patch.object(module, key, return_value=value))

    def products(self, amounts, *, mock_catalog=True):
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
        if mock_catalog:
            self.mock(ym, "catalog", catalog)
        loaded = [YandexLoadedProduct.model_validate(p) for p in products]
        self.mock(ym, "load_products", loaded)
        self.mock(ym, "get_products_with_stock_history", set())
        self.mock(ym.economics, "context", SimpleNamespace(settings=[]))
        self.mock(ym.economics, "effective", state())
        self.mock(ym.repository, "history", history)
        self.mock(ym.metrics, "get_history", None).side_effect = lambda store, kind, *args: (
            orders if kind == "orders" else [],
            {DAY, "2026-10-02"},
        )
        return catalog, loaded

    def agent_response(self, name, **params):
        return self.client.get(
            f"/api/agent/v1/{name}", params={"store": "alpha", "marketplace": "YANDEX MARKET", **params}
        )

    def agent_report(self, name, **params):
        response = self.agent_response(name, **params)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def calculator_detail(self):
        data = SimpleNamespace(
            calculator_values=StoredValues(fulfillment_cost=0, disposal_cost=None),
            calculator_origins=EconomicsOrigins(fulfillment_cost="manual"),
            calculator_result=EconomicsResult(margin=None),
            calculator_pricing=yandex_storefront.resolved_prices(None),
            calculator_tariff=EconomicsTariff(
                valid=True, approximate=False, services=[{"type": "DELIVERY", "amount": 0}]
            ),
            calculator_advertising=CalculatorAdvertising.model_construct(spend=0),
        )
        self.mock(ym.economics, "detail", data)
        return data

    # Тест-кейс: Публичная диспетчеризация экономических отчётов Яндекса.
    # allureid: f0b962ed-186a-401e-9626-6ce139321b0e
    def test_typed_agent_dispatch(self):
        """Тест-кейс: Публичная диспетчеризация экономических отчётов Яндекса.
        Ожидается предметное имя внутри загрузчика и прежний HTTP-контракт.
        """
        # Given
        _, products = self.products([100])
        product = products[0]
        products[0] = product.model_copy(
            update=dict(
                is_new=True,
                rating=4.5,
                reviews_count=3,
                tag_data=product.tag_data.model_copy(update={"ends": "22 неделя"}),
            )
        )
        self.mock(agent.calculations, "load_products", products)
        self.target_report(self.target("alpha", "SKU-A", 100))
        calculator = self.calculator_detail()
        point = ChartPoint(
            date=DAY,
            label="1 окт",
            orders_count=1,
            turnover_rub=100,
            price_with_spp_rub=None,
            price_with_spp_estimated=False,
            buyout_percent=None,
            advertising_rub=0,
            drr_percent=None,
            delivered_count=None,
            sales_boost_rub=None,
            impressions_boost_rub=None,
            margin_rub=None,
            margin_complete=False,
            messages=[],
            fbs_units=1,
            fbo_units=0,
            fulfillment_units=0,
            stock_units=1,
        )
        self.mock(
            agent.economics_history, "product_history", ProductEconomicsHistory([], [point], DAY, "FBY")
        )
        self.mock(
            agent.yandex_source_values, "get_values", {"SKU-A": {"purchase_price": 40, "synced_at": DAY}}
        )
        self.mock(yandex_storefront, "get_calculation_prices", [])
        self.mock(agent.reports, "stocks", [dict(article="SKU-A", quantity=2, warehouse_breakdown=[])])
        history = ym.metrics.get_history.side_effect
        ym.metrics.get_history.side_effect = lambda store, kind, start, end: (
            ([dict(article="SKU-A", day=DAY, spend=0, impressions=10, clicks=0)], {DAY})
            if kind == "advertising" and start == end == DAY
            else history(store, kind, start, end)
        )
        self.mock(agent.reports, "read", [])
        self.mock(extended_reports, "stock_history", [])
        original_load = agent.load
        calls = []

        def capture(name, query, user):
            data = original_load(name, query, user)
            calls.append((name, data))
            return data

        self.enterContext(patch.object(agent, "load", side_effect=capture))
        cases = {
            "product-newness": (
                agent.ProductReportRow,
                {"is_new": True, "sales_days": None, "age_known": False},
                {},
            ),
            "product-reputation": (agent.ProductReportRow, {"rating": 4.5, "reviews_count": 3}, {}),
            "product-tags": (
                agent.ProductReportRow,
                {"goal_week": None, "status": None, "ends": "22 неделя"},
                {},
            ),
            "current-economics": (
                agent.ProductReportRow,
                {"margin_per_unit_rub": None, "spp_percent": 10, "calculation_available": False},
                {},
            ),
            "profit-calculator": (
                agent.AgentCalculator,
                {"advertising": {"spend": 0}},
                {"basis": "one_unit", "mode": "saved_calculator"},
            ),
            "costs": (
                agent.ProductReportRow,
                {"purchase_price": 40, "fulfillment_cost": None, "synced_at": DAY},
                {},
            ),
            "prices": (
                agent.ProductReportRow,
                {"seller_price": None, "buyer_price": None, "pay_price": None},
                {"basis": "current_storefront_prices"},
            ),
            "yandex-price-history": (
                agent.ProductReportRow,
                {"day": DAY, "captured_at": None, "seller_price": 500, "buyer_price_origin": None},
                {"basis": "saved_daily_economics_snapshots", "coverage": "unknown"},
            ),
            "stock-value": (
                agent.ProductReportRow,
                {"quantity": 2, "stock_value_rub": 80, "warehouse_breakdown": []},
                {},
            ),
            "profit": (
                agent.AgentProfit,
                {"margin_complete": False, "margin": None, "roi": None},
                {"basis": "period_orders_not_confirmed_sales"},
            ),
            "target-prices": (
                agent.AgentTarget,
                {
                    "target_spp_price": self.target("alpha", "SKU-A", 100).target_spp_price,
                    "target_warnings": [],
                },
                {"period_from": DAY, "period_to": END.isoformat()},
            ),
            "economics-history": (
                agent.ProductReportRow,
                {"day": DAY, "date": DAY, "orders_count": 1},
                {"basis": "website_product_chart", "max_days": 21, "current_day_incomplete": True},
            ),
            "advertising": (
                agent.ProductReportRow,
                {"spend": 0, "impressions": 10, "clicks": 0},
                {"missing_days": [], "complete": True, "impressions_basis": "advertising_only"},
            ),
        }

        # When
        schema = build_analytics_schema(
            [route for route in agent_full.router.routes if getattr(route, "methods", None) == {"GET"}]
        )
        results = {}
        for name in cases:
            params = {}
            if name in {"profit", "advertising", "yandex-price-history"}:
                params.update(date_from=DAY, date_to=END if name == "profit" else DAY)
            if name in {"profit-calculator", "economics-history"}:
                params["article"] = "SKU-A"
            results[name] = self.agent_report(name, **params)

        # Then
        self.assertEqual(set(cases), agent.ECONOMIC)
        for (name, data), (expected, (model, fields, context)) in zip(calls, cases.items(), strict=True):
            with self.subTest(report=expected):
                self.assertEqual(name, expected)
                self.assertIsInstance(data, agent.YandexReportData)
                self.assertIsInstance(data.context, agent.ReportContext)
                self.assertIsInstance(data.rows[0], model)
                row = results[expected]["rows"][0]
                self.assertEqual(row["article"], "SKU-A")
                for key, value in fields.items():
                    self.assertEqual(row[key], value, key)
                self.assertEqual(
                    results[expected]["context"],
                    {"basis": "website_yandex", "marketplace": "YANDEX MARKET", **context},
                )
                guide = documentation(expected)["marketplace_guides"]["YANDEX MARKET"]
                self.assertEqual(
                    schema["paths"][f"/{expected}"]["get"]["x-marketplace-guides"]["YANDEX MARKET"],
                    guide,
                )
                keys = {field["name"].split(".")[0] for field in guide["fields"]}
                self.assertEqual(row, data.rows[0].model_dump(mode="json", exclude_unset=True, include=keys))
        row = results["profit-calculator"]["rows"][0]
        for key, model in (
            ("inputs", calculator.calculator_values),
            ("results", calculator.calculator_result),
            ("origins", calculator.calculator_origins),
            ("pricing", calculator.calculator_pricing),
            ("tariff", calculator.calculator_tariff),
            ("advertising", calculator.calculator_advertising),
        ):
            self.assertEqual(row[key], jsonable_encoder(model, exclude_unset=True))
        self.assertIn("report_margin", results["profit"]["rows"][0])
        self.assertIn("report_roi", results["profit"]["rows"][0])
        self.assertIn("target_price", results["target-prices"]["rows"][0])
        self.assertEqual(self.agent_response("stock-history", date_from=DAY, date_to=DAY).status_code, 200)
        for name, message in (
            ("advertising-campaigns", "Метод не поддерживает выбранную площадку"),
            ("profit-calculator", "Укажите article"),
            ("economics-history", "Укажите article"),
            ("prices", "Укажите store или точный article"),
        ):
            response = (
                self.client.get("/api/agent/v1/prices", params={"marketplace": "YANDEX MARKET"})
                if name == "prices"
                else self.agent_response(name)
            )
            self.assertEqual((response.status_code, response.json()["detail"]), (422, message))
        self.assertEqual(len(calls), len(cases))
        self.assertTrue(all(isinstance(name, StrEnum) for name, _ in calls))
        self.assertEqual({name.value for name in type(calls[0][0])}, set(cases))

    # Тест-кейс: Видимость, поиск и фильтры товарных отчётов.
    # allureid: 766648dc-5113-4909-9862-b0ce72730544
    def test_agent_catalog_filters(self):
        """Тест-кейс: Видимость, поиск и фильтры товарных отчётов.
        Ожидается фильтрация доступных карточек с сохранением нулей и неизвестных значений.
        """
        # Given
        catalog, products = self.products([100, 100, 100, 100], mock_catalog=False)
        catalog[0].update(name="Кружка", barcode="4600000000001")
        references = {
            "SKU-A": {"manager": "Ирина"},
            "SKU-B": {"manager": "Ирина"},
            "SKU-C": {"manager": "Олег"},
        }
        # Exercise the actual economic catalog with a local assortment, including an inactive card.
        self.mock(ym.yandex_assortment, "active_articles", {"SKU-A", "SKU-B", "SKU-C"})
        self.mock(ym.yandex_source_values, "get_values", references)
        self.mock(ym.repository, "current_sources", {})
        self.mock(ym.db, "get_catalog_items", catalog).side_effect = lambda store, mp: (
            catalog if store == "alpha" else [dict(article="SKU-X", name="Недоступный товар")]
        )
        a, b = products[:2]
        products[0] = a.model_copy(
            update=dict(
                name="Кружка",
                is_new=True,
                reviews_count=0,
                tag_data=a.tag_data.model_copy(update=dict(goal_week=0, status="В Пути")),
                current_economics=a.current_economics.model_copy(update=dict(margin=0, roi=0)),
                price=a.price.model_copy(update=dict(current=100, with_spp=80, pay_price=72)),
            )
        )
        products[1] = b.model_copy(
            update=dict(
                is_new=False,
                tag_data=b.tag_data.model_copy(update=dict(goal_week=10, status="В наличии")),
                price=b.price.model_copy(update=dict(current=0)),
                data_errors=["Источник недоступен"],
            )
        )
        self.mock(agent.calculations, "load_products", products)

        # When / Then
        for is_new, article in ((True, "SKU-A"), (False, "SKU-B")):
            (row,) = self.agent_report("product-newness", manager="иРиНа", is_new=is_new)["rows"]
            self.assertEqual(
                (row["article"], row["is_new"], row["sales_days"], row["age_known"]),
                (article, is_new, None, False),
            )
        for params in ({"search": "РУЖ"}, {"search": "000000001"}, {"search": "sku-a"}, {"article": "SKU-A"}):
            (row,) = self.agent_report("product-reputation", **params)["rows"]
            self.assertEqual((row["article"], row["rating"], row["reviews_count"]), ("SKU-A", None, 0))
        for params in ({"article": "SKU"}, {"article": "SKU-D"}, {"article": "SKU-C", "manager": "Ирина"}):
            response = self.agent_response("product-reputation", **params)
            self.assertEqual(
                (response.status_code, response.json()["detail"]), (404, "Товар не найден или недоступен")
            )
        response = self.agent_response("product-reputation", store="beta")
        self.assertEqual(
            (response.status_code, response.json()["detail"]),
            (403, "Нет доступа к разделу, магазину или площадке"),
        )
        comparisons = (
            ("goal_week", "gte", "10", "SKU-B"),
            ("goal_week", "lte", "0", "SKU-A"),
            ("goal_week", "eq", "0", "SKU-A"),
            ("status", "eq", "в пути", "SKU-A"),
        )
        invalid = (
            {"tag_column": "goal_week"},
            {"tag_column": "status", "tag_operator": "gte", "tag_value": "в пути"},
            {"tag_column": "goal_week", "tag_value": "NaN"},
            {"tag_column": "goal_week", "tag_value": "abc"},
        )
        for column, operator, value, article in comparisons:
            (row,) = self.agent_report(
                "product-tags", tag_column=column, tag_operator=operator, tag_value=value
            )["rows"]
            self.assertEqual(row["article"], article)
        for params in invalid:
            response = self.agent_response("product-tags", **params)
            self.assertEqual(
                (response.status_code, response.json()["detail"]), (422, "Некорректные параметры отчёта")
            )
        a, b = self.agent_report("current-economics", manager="Ирина", order="asc")["rows"]
        self.assertEqual(
            (a["margin_per_unit_rub"], a["roi_percent"], a["spp_percent"], a["calculation_available"]),
            (0, 0, 20, True),
        )
        self.assertEqual(
            (b["margin_per_unit_rub"], b["spp_percent"], b["calculation_available"], b["has_source_errors"]),
            (None, None, False, True),
        )

    # Тест-кейс: Цены, затраты и стоимость остатков из сохранённых данных.
    # allureid: c9f7c56e-b95f-49c7-845f-c5dee305bf7c
    def test_agent_prices_costs_and_stock(self):
        """Тест-кейс: Цены, затраты и стоимость остатков из сохранённых данных.
        Ожидается сохранение нулей, пропусков и детализации по складам.
        """
        # Given
        self.products([100, 100])
        stamp = "2025-06-01T10:00:00+00:00"
        self.mock(
            agent.yandex_source_values,
            "get_values",
            {
                "SKU-A": {
                    "purchase_price": 40,
                    "fulfillment_cost": 0,
                    "source_sheet_id": "internal",
                    "synced_at": stamp,
                },
            },
        )
        clock = self.enterContext(patch.object(yandex_storefront, "datetime", wraps=datetime))
        clock.now.return_value = datetime.fromisoformat(stamp)
        self.mock(
            yandex_storefront,
            "get_calculation_prices",
            [
                yandex_storefront.CalculationPrice(
                    "SKU-A",
                    yandex_storefront.ArticlePrice(
                        seller_price=120,
                        seller_checked_at=stamp,
                        buyer_price=100,
                        price_checked_at=stamp,
                        buyer_seller_price=120,
                        pay_price=90,
                        pay_checked_at=stamp,
                        pay_seller_price=120,
                        pay_buyer_price=100,
                        status="ok",
                        checked_at=stamp,
                    ),
                )
            ],
        )
        self.mock(
            yandex_price_history.yandex_economics,
            "history",
            [
                dict(
                    article="SKU-A",
                    day="2025-06-01",
                    scheme="COMMON",
                    captured_at=stamp,
                    data=dict(
                        inputs=dict(seller_price=110, buyer_price=0), origins=dict(buyer_price="Снимок")
                    ),
                ),
                dict(
                    article="SKU-A", day="2025-06-01", scheme="FBS", data=dict(inputs=dict(seller_price=999))
                ),
                dict(
                    article="SKU-A", day="2025-06-02", scheme="FBS", data=dict(inputs=dict(seller_price=130))
                ),
                dict(
                    article="SKU-A", day="2025-06-02", scheme="FBY", data=dict(inputs=dict(seller_price=140))
                ),
            ],
        )
        warehouse_rows = [
            dict(article="SKU-A", scheme="fbs", warehouse="A", quantity=2, updated_at=stamp),
            dict(article="SKU-A", scheme="fbs", warehouse="B", quantity=1, updated_at=stamp),
        ]
        stock_sources = {
            "mp_stock": [
                dict(article="SKU-A", scheme="fbs", warehouse=None, quantity=3, updated_at=stamp),
                dict(article="SKU-B", scheme="fbo", warehouse=None, quantity=0, updated_at=stamp),
            ],
            "mp_warehouse_stock": warehouse_rows,
            "ff_stock": [dict(article="SKU-A", warehouse="ФФ", quantity=0, updated_at=stamp)],
            "ff_transit_items": [],
        }
        self.mock(agent.reports, "read", []).side_effect = lambda sql, params: [
            row.copy() for row in stock_sources[sql.split(" FROM ", 1)[1].split()[0]]
        ]

        # When / Then
        prices = self.agent_report("prices", order="asc")["rows"]
        for row, expected in zip(prices, [(120, 100, 90), (None, None, None)], strict=True):
            self.assertEqual(tuple(row[k] for k in ("seller_price", "buyer_price", "pay_price")), expected)
            self.assertNotIn("day", row)
            self.assertNotIn("captured_at", row)
        dates = dict(date_from="2025-06-01", date_to="2025-06-03")
        response = self.agent_response("prices", **dates)
        self.assertEqual(
            (response.status_code, response.json()["detail"]),
            (422, "Для Яндекс Маркета доступны текущие цены; история цен этим методом не предоставляется"),
        )
        history = self.agent_report("yandex-price-history", **dates, article="SKU-A", order="asc")
        first, second = history["rows"]
        self.assertEqual(
            (
                first["day"],
                first["seller_price"],
                first["buyer_price"],
                first["buyer_price_origin"],
                first["pay_price"],
                first["captured_at"],
            ),
            ("2025-06-01", 110, 0, "Снимок", None, stamp),
        )
        self.assertEqual(
            (second["day"], second["seller_price"], second["seller_price_origin"]), ("2025-06-02", None, None)
        )
        self.assertEqual(history["context"]["coverage"], "unknown")
        self.assertTrue(any("не подтверждает время наблюдения" in warning for warning in history["warnings"]))
        for params, message in (
            ({}, "Укажите date_from и date_to"),
            ({"date_from": "2025-06-01"}, "Укажите обе даты"),
        ):
            response = self.agent_response("yandex-price-history", **params)
            self.assertEqual((response.status_code, response.json()["detail"]), (422, message))
        a, b = self.agent_report("costs", order="asc")["rows"]
        self.assertEqual(
            (a["purchase_price"], a["fulfillment_cost"], b["purchase_price"], b["fulfillment_cost"]),
            (40, 0, None, None),
        )
        self.assertNotIn("source_sheet_id", a)
        # Оба чтения должны пересечься, а пагинация каждого запроса остаться в его рабочем потоке.
        barrier = Barrier(2, timeout=5)
        worker = local()
        loop_thread = get_ident()
        load_report = agent.load
        page = agent.reports.page

        def read_costs(name, query, user):
            self.assertNotEqual(get_ident(), loop_thread)
            worker.article = query.article
            barrier.wait()
            return load_report(name, query, user)

        def checked_page(rows, query, **kwargs):
            self.assertNotEqual(get_ident(), loop_thread)
            self.assertEqual(worker.article, query.article)
            return page(rows, query, **kwargs)

        async def concurrent_costs():
            return await asyncio.gather(
                *(
                    agent.execute(
                        "costs",
                        ReportQuery(store="alpha", marketplace="YANDEX MARKET", article=article),
                        self.employee,
                    )
                    for article in ("SKU-A", "SKU-B")
                )
            )

        with (
            patch.object(agent, "load", side_effect=read_costs),
            patch.object(agent.reports, "page", side_effect=checked_page),
        ):
            first_costs, second_costs = asyncio.run(concurrent_costs())
        self.assertEqual(first_costs.rows, [a])
        self.assertEqual(second_costs.rows, [b])
        self.assertIsNot(first_costs.context, second_costs.context)
        rows = {row["scheme"]: row for row in self.agent_report("stock-value")["rows"]}
        self.assertEqual((rows["fbs"]["warehouse"], rows["fbs"]["stock_value_rub"]), (None, 120))
        self.assertEqual(
            rows["fbs"]["warehouse_breakdown"],
            [
                {"warehouse": row["warehouse"], "quantity": row["quantity"], "updated_at": stamp}
                for row in warehouse_rows
            ],
        )
        self.assertEqual(rows["ff"]["stock_value_rub"], 0)
        self.assertNotIn("warehouse_breakdown", rows["ff"])
        self.assertEqual(
            (
                rows["fbo"]["quantity"],
                rows["fbo"]["warehouse_breakdown"],
                rows["fbo"]["purchase_price"],
                rows["fbo"]["stock_value_rub"],
            ),
            (0, [], None, None),
        )
        for params in ({"warehouse": "A"}, {"scheme": "fbs"}):
            result = self.agent_report("stock-value", **params)
            self.assertEqual((result["rows"], result["total_rows"]), ([], 0))
            response = self.agent_response("stock-value", **params, article="SKU-A")
            self.assertEqual(
                (response.status_code, response.json()["detail"]), (404, "Товар не найден или недоступен")
            )

    # Тест-кейс: Группировка сохранённой рекламы с пропусками и нулями.
    # allureid: 2d3c4e57-fbbf-4acc-a7f2-e5866607ddde
    def test_agent_advertising_groups(self):
        """Тест-кейс: Группировка сохранённой рекламы с пропусками и нулями.
        Ожидается фильтрация до группировки и пагинация рассчитанных групп.
        """
        # Given
        self.products([100, 100, 100])
        first, second, missing = "2025-06-01", "2025-06-02", "2025-06-03"
        self.mock(
            ym.metrics,
            "get_history",
            (
                [
                    dict(day=first, article="SKU-A", spend=20, impressions=100, clicks=5),
                    dict(day=second, article="SKU-A", spend=0, impressions=0, clicks=0),
                    dict(day=first, article="SKU-B", spend=None, impressions=50, clicks=0),
                    dict(day=second, article="SKU-C", spend=100, impressions=500, clicks=10),
                ],
                {first, second},
            ),
        )
        params = dict(date_from=first, date_to=missing, manager="иРина", order="asc")

        # When
        a, b = [
            self.agent_report("advertising", **params, group_by="article", limit=1, offset=i) for i in (0, 1)
        ]
        by_day = self.agent_report("advertising", **params, group_by="day")
        complete = self.agent_report("advertising", **{**params, "date_to": second}, group_by="day")

        # Then
        self.assertEqual(
            (a["total_rows"], a["next_offset"], b["total_rows"], b["next_offset"]), (2, 1, 2, None)
        )
        self.assertEqual(
            a["rows"],
            [
                dict(article="SKU-A", spend=20, impressions=100, clicks=5, ctr_percent=5, cpc_rub=4),
            ],
        )
        self.assertEqual(
            b["rows"],
            [
                dict(article="SKU-B", spend=None, impressions=50, clicks=0, ctr_percent=0, cpc_rub=None),
            ],
        )
        self.assertEqual(
            by_day["rows"],
            [
                dict(
                    day=first, spend=None, impressions=150, clicks=5, ctr_percent=5 / 150 * 100, cpc_rub=None
                ),
                dict(day=second, spend=0, impressions=0, clicks=0, ctr_percent=None, cpc_rub=None),
            ],
        )
        for report in (a, b, by_day):
            self.assertEqual(
                report["context"],
                dict(
                    marketplace="YANDEX MARKET",
                    basis="website_yandex",
                    missing_days=[missing],
                    complete=False,
                    impressions_basis="advertising_only",
                ),
            )
        self.assertEqual(complete["rows"], by_day["rows"])
        self.assertEqual((complete["context"]["missing_days"], complete["context"]["complete"]), ([], True))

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
        result = agent.load(agent.YandexEconomicReport.PROFIT, query, self.employee)
        a, b = [
            self.client.get(
                "/api/agent/v1/profit", params={**query.model_dump(exclude_unset=True), "offset": i}
            ).json()
            for i in (0, 1)
        ]
        # Then
        self.assertEqual((a["total_rows"], a["next_offset"], b["rows"][0]["article"]), (2, 1, "SKU-B"))
        self.assertEqual((b["total_rows"], b["next_offset"]), (2, None))
        for page in (a, b):
            self.assertEqual(
                page["context"],
                {
                    "marketplace": "YANDEX MARKET",
                    "basis": "period_orders_not_confirmed_sales",
                },
            )
        row = a["rows"][0]
        self.assertEqual((row["article"], row["margin"], row["roi"]), ("SKU-A", None, None))
        self.assertNotIn("daily_calculations", row)
        self.assertIsNotNone(row["report_margin"])
        self.assertIsNotNone(row["report_roi"])
        self.assertEqual(row["report_margin"], self.profit(article="SKU-A")["rows"][0]["margin"])
        self.assertEqual(row["report_roi"], self.profit(article="SKU-A")["rows"][0]["roi"])
        self.assertEqual(row["margin_missing_days"], [DAY, END.isoformat()])
        self.assertIsInstance(result, agent.YandexReportData)
        self.assertIsInstance(result.context, agent.ReportContext)
        self.assertIsInstance(result.rows[0], agent.AgentProfit)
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
