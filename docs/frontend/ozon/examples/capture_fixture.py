import argparse
import asyncio
import json
import os
import socket
from collections import Counter
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from http.cookies import SimpleCookie
from io import BytesIO
from pathlib import Path
from secrets import token_urlsafe
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

import httpx
import uvicorn

parser = argparse.ArgumentParser(
    description="Capture synthetic Ozon HTTP responses on a loopback Uvicorn server"
)
parser.add_argument(
    "--output", type=Path, required=True, help="A new temporary directory for the isolated fixture"
)
parser.add_argument(
    "--serve", action="store_true", help="Keep the isolated server open for manual Postman requests"
)
parser.add_argument("--port", type=int, default=8000, help="Local port for --serve")
ARGS = parser.parse_args()
ROOT = ARGS.output.resolve()
ROOT.mkdir(parents=True, exist_ok=False)
ORIGIN = "http://localhost:5189"
HOST = "localhost:5189"
API = "/api/unit-economics-1c/ozon"
ANA = "/api/analytics/ozon"
S = "trusthome"
A = "one"
CREDS = {
    "login": os.environ.get("CHECKSTOCK_STAGE19_TEST_USERNAME", "stage19-fixture"),
    "password": os.environ.get("CHECKSTOCK_STAGE19_TEST_PASSWORD", token_urlsafe(27)),
}
if ARGS.serve and "CHECKSTOCK_STAGE19_TEST_PASSWORD" not in os.environ:
    parser.error("Set an isolated test password in CHECKSTOCK_STAGE19_TEST_PASSWORD before using --serve")
OTHER = {"login": "stage19-second", "password": token_urlsafe(27)}
SETTINGS = {
    "CHECKSTOCK_DB_PATH": str(ROOT / ("stage19-" + token_urlsafe(5) + ".sqlite")),
    "CHECKSTOCK_DATABASE_URL": "",
    "CHECKSTOCK_UI_ORIGIN": ORIGIN,
    "CHECKSTOCK_ECONOMICS_PREVIEW_ENABLED": "1",
    "CHECKSTOCK_SESSION_COOKIE_SECURE": "0",
    "CHECKSTOCK_OZON_JSON_GZIP": "1",
    "CHECKSTOCK_OZON_JSON_GZIP_MIN_BYTES": "256",
    "CHECKSTOCK_OZON_PRODUCTS_CACHE_IMPORT_MARKER": "",
    "CHECKSTOCK_OZON_ADVERTISING_DAILY_PATH": str(ROOT / "empty-advertising.sqlite"),
}
os.environ.update(SETTINGS)


def fixture_day():
    from app.infrastructure.ozon_list_cache import calculation_day

    return calculation_day()


DAY = fixture_day()
TODAY = DAY.isoformat()
FROM = (DAY - timedelta(days=7)).isoformat()
TO = (DAY - timedelta(days=1)).isoformat()
WEEK = (DAY - timedelta(days=DAY.weekday())).isoformat()
PERIOD = {"date_from": FROM, "date_to": TO}
PAIR = {"store": S, "article": A}
SCOPE_PERIOD = {**PAIR, **PERIOD}
records = []
bodies = {}
calls = Counter()
control = {"fail_category": False, "seller_price": "1000.00"}


async def seller(request):
    from app.core.constants import (
        OZON_API,
        OZON_PRICE_CHANGES,
        OZON_PROMOTIONS,
        OZON_TARIFFS,
        OzonPriceSource,
    )

    path = request.url.path
    calls[f"{request.method} {path}"] += 1
    body = json.loads(request.content) if request.content else {}
    if path == OZON_API.product_info_path:
        offers = body.get("offer_id", []) or [A]
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": 1230 + i,
                        "product_id": 1230 + i,
                        "offer_id": article,
                        "name": "Fixture item",
                        "description_category_id": 41,
                        "type_id": 44,
                        "model_info": {"model_id": 8, "count": 1},
                        "sources": [{"sku": 6789}],
                        "sku": 6789,
                        "stocks": {"has_stock": True},
                        "is_archived": False,
                        "is_autoarchived": False,
                    }
                    for i, article in enumerate(offers)
                ]
            },
        )
    if path == OZON_TARIFFS.category_tree_path:
        if control["fail_category"]:
            return httpx.Response(403, json={"message": "Test category denied"})
        return httpx.Response(
            200,
            json={
                "result": [
                    {
                        "description_category_id": 41,
                        "category_name": "Fixture category",
                        "children": [{"type_id": 44, "type_name": "Fixture subject"}],
                    }
                ]
            },
        )
    if path == OZON_PROMOTIONS.actions_path:
        return httpx.Response(200, json={"result": []})
    if path == OzonPriceSource.SELLER:
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "product_id": 1230,
                        "offer_id": A,
                        "price": {
                            "price": control["seller_price"],
                            "old_price": "1300.00",
                            "min_price": "500.00",
                            "marketing_seller_price": control["seller_price"],
                            "currency_code": "RUB",
                        },
                        "commissions": {"sales_percent_fbo": 15},
                        "marketing_actions": {},
                        "price_indexes": {},
                    }
                ]
            },
        )
    if path == OZON_PRICE_CHANGES.update_path:
        sent = body["prices"][0]
        control["seller_price"] = str(sent["price"])
        return httpx.Response(
            200,
            json={
                "result": [{"product_id": sent["product_id"], "offer_id": A, "updated": True, "errors": []}]
            },
        )
    return httpx.Response(404, json={"message": "Unscripted fixture request"})


async def prepare():
    from app.infrastructure.ozon_source_revisions import migrate_source_revisions
    from tests.web.ozon_target_fixture import seed

    from app.access.auth import hash_password
    from app.config import settings
    from app.container import ApplicationContainer
    from app.dto.identity import CreateUserCommand
    from app.infrastructure.async_database import AsyncDatabase
    from app.infrastructure.database import Database
    from app.repositories import schema

    db = Database(settings.database_path)
    try:
        schema.OrmBase.metadata.create_all(db.engine)
        migrate_source_revisions(db.engine)
    finally:
        db.dispose()
    identity = ApplicationContainer().identity
    for login in (CREDS, OTHER):
        identity.create_user(
            CreateUserCommand(
                login=login["login"],
                full_name=login["login"],
                password_hash=hash_password(login["password"]),
                created_at=datetime.now(UTC),
            )
        )
    db = AsyncDatabase()
    try:
        await seed(db, DAY, datetime.now(UTC))
    finally:
        await db.close()


@asynccontextmanager
async def lifespan(app):
    from app.dto.orders import OzonCredentials
    from app.infrastructure.async_resources import AsyncResources

    with (
        patch(
            "app.container.get_order_credentials",
            side_effect=lambda store: OzonCredentials(store, "fixture-only"),
        ),
        patch("app.ozon.tokens.has_performance_credentials", return_value=True),
    ):
        async with AsyncResources(transport=httpx.MockTransport(seller)) as resources:
            resources.http.limits = None
            app.state.async_resources = resources
            yield


async def hit(
    client,
    name,
    method,
    path,
    *,
    params=None,
    payload=None,
    form=None,
    headers=None,
    expect=None,
    operation=None,
    save=True,
):
    r = await client.request(method, path, params=params, json=payload, data=form, headers=headers)
    ct = r.headers.get("content-type", "")
    value = r.json() if "application/json" in ct else None
    cookie = []
    jar = SimpleCookie()
    for header in r.headers.get_list("set-cookie"):
        jar.load(header)
    for item in jar.values():
        cookie.append({"name": item.key, **{k: (None if v == "" else v) for k, v in item.items()}})
    entry = {
        "id": name,
        "method": method,
        "path": path,
        "operation_path": operation or path,
        "query": params,
        "status": r.status_code,
        "expected": expect,
        "content_type": ct,
        "wire_headers": {
            k: r.headers[k]
            for k in (
                "content-encoding",
                "content-length",
                "vary",
                "cache-control",
                "location",
                "content-disposition",
                "retry-after",
            )
            if k in r.headers
        },
    }
    if path in {"/login", "/api/auth/login"} and method == "POST":
        entry["body"] = {"login": "{{test_username}}", "password": "{{test_password}}"}
    elif payload is not None:
        entry["body"] = payload
    if headers:
        entry["request_headers"] = {
            k: v for k, v in headers.items() if k.lower() not in ("cookie", "authorization")
        }
    if cookie:
        entry["set_cookie_attributes"] = cookie
    if "application/json" in ct and save:
        bodies[name] = value
    if r.content[:2] == b"PK":
        with ZipFile(BytesIO(r.content)) as archive:
            members = archive.namelist()
            assert "[Content_Types].xml" in members and "xl/workbook.xml" in members
            entry["xlsx"] = {"zip_members": len(members), "bytes": len(r.content), "workbook_xml": True}
    records.append(entry)
    print(name, r.status_code, "" if r.status_code < 400 else str(value)[:425], flush=True)
    return r


async def drive(base, app):
    from tests.web.test_ozon_full_cache import WarehouseCacheTests

    from app.infrastructure.async_database import table_for
    from app.infrastructure.orm import InboundSupplySnapshotRecord, SessionRecord, UserRecord

    async with (
        httpx.AsyncClient(base_url=base, headers={"Accept": "application/json"}, timeout=30) as c,
        httpx.AsyncClient(base_url=base, headers={"Accept": "application/json"}, timeout=30) as other,
    ):

        async def h(name, method, path, **kwargs):
            return await hit(c, name, method, path, **kwargs)

        await h("legacy-login-form", "GET", "/login", expect=200, save=False)
        await h("public-no-session", "GET", API + "/products", expect=401)
        await h("html-no-session", "GET", API + "/products", headers={"Accept": "text/html"}, expect=303)
        await h("ui-wrong-host", "GET", "/api/auth/session", expect=404)
        hh = {"Host": HOST, "Origin": ORIGIN}
        await h("ui-no-session", "GET", "/api/auth/session", headers=hh, expect=401)
        await h(
            "ui-wrong-origin",
            "POST",
            "/api/auth/login",
            payload=CREDS,
            headers={"Host": HOST, "Origin": "http://example.invalid"},
            expect=403,
        )
        await h("ui-invalid-body", "POST", "/api/auth/login", payload={}, headers=hh, expect=422)
        await h("ui-login", "POST", "/api/auth/login", payload=CREDS, headers=hh, expect=200)
        await h("ui-session", "GET", "/api/auth/session", headers=hh, expect=200)
        await h("ui-cookie-only-ozon", "GET", API + "/products", expect=401)
        await h("ui-logout", "POST", "/api/auth/logout", headers=hh, expect=204)
        await h("ui-session-after-logout", "GET", "/api/auth/session", headers=hh, expect=401)
        await h(
            "legacy-invalid-login",
            "POST",
            "/login",
            form={**CREDS, "password": "invalid password"},
            expect=401,
            save=False,
        )
        await h("legacy-login", "POST", "/login", form=CREDS, expect=303)
        await hit(other, "legacy-login-second", "POST", "/login", form=OTHER, expect=303)
        await h("ui-context", "GET", "/api/ui/context", expect=200)
        await h(
            "legacy-templates",
            "GET",
            "/api/ui/templates",
            params={"modules": "common/ui"},
            expect=200,
            save=False,
        )
        await h(
            "legacy-cross-origin-cors",
            "OPTIONS",
            API + "/products",
            headers={"Origin": "http://example.invalid", "Access-Control-Request-Method": "GET"},
            expect=405,
        )
        await h("cabinet-list", "GET", API + "/cabinets", expect=200)
        await h("product-list-default", "GET", API + "/products", expect=200)
        await h("product-list-filtered", "GET", API + "/products", params={"store": S, **PERIOD}, expect=200)
        await h("list-unpaired-date", "GET", API + "/products", params={"date_from": FROM}, expect=422)
        await h(
            "list-reversed-dates",
            "GET",
            API + "/products",
            params={"date_from": TO, "date_to": FROM},
            expect=422,
        )
        await h(
            "list-wide-period",
            "GET",
            API + "/products",
            params={"date_from": (DAY - timedelta(days=367)).isoformat(), "date_to": TO},
            expect=422,
        )
        await h("list-unknown-filter", "GET", API + "/products", params={"store": S, "page": 2}, expect=422)
        await h("unknown-store", "GET", API + "/products", params={"store": "outside-fixture"}, expect=403)
        await h("products-full", "GET", API, params={"store": S, **PERIOD}, expect=200)
        await h("product-detail", "GET", API, params=SCOPE_PERIOD, expect=200)
        await h("same-article-other-store", "GET", API, params={**SCOPE_PERIOD, "store": "tris"}, expect=200)
        await h("product-detail-without-store", "GET", API, params={"article": A}, expect=403)
        await h("product-detail-missing", "GET", API, params={"store": S, "article": "unknown"}, expect=404)
        await h("warehouses", "GET", API + "/warehouses", params=PAIR, expect=200)
        await h(
            "warehouses-partial",
            "GET",
            API + "/warehouses",
            params={**PAIR, "article": "partial"},
            expect=200,
        )
        await h(
            "warehouses-inactive",
            "GET",
            API + "/warehouses",
            params={**PAIR, "article": "inactive"},
            expect=200,
        )
        await h(
            "warehouses-missing",
            "GET",
            API + "/warehouses",
            params={**PAIR, "article": "missing"},
            expect=404,
        )
        db = app.state.async_resources.database
        await WarehouseCacheTests.fill_warehouses(SimpleNamespace(db=db, day=DAY, now=datetime.now(UTC)))
        await h("warehouses-complete", "GET", API + "/warehouses", params=PAIR, expect=200)
        inbound = table_for(InboundSupplySnapshotRecord)
        async with db.transaction(write=True) as conn:
            await conn.execute(
                inbound.update()
                .where(inbound.c.store_slug == S)
                .values(last_success=(datetime.now(UTC) - timedelta(days=7)).isoformat())
            )
        await h("warehouses-stale", "GET", API + "/warehouses", params=PAIR, expect=200)
        await h("history", "GET", API + "/history", params=PAIR, expect=200)
        await h("history-extra-period", "GET", API + "/history", params={**PAIR, "days": 7}, expect=200)
        await h("history-invalid-days", "GET", API + "/history", params={**PAIR, "days": 9}, expect=422)
        await h("chart-settings-default", "GET", API + "/history/settings", expect=200)
        chart = {"order": ["orders_count", "stock_units"], "visible": ["orders_count"], "enabled": True}
        await h("chart-settings-save", "PUT", API + "/history/settings", payload=chart, expect=200)
        await h(
            "chart-settings-invalid",
            "PUT",
            API + "/history/settings",
            payload={**chart, "visible": ["sales_units"]},
            expect=422,
        )
        await hit(other, "chart-settings-separate-user", "GET", API + "/history/settings", expect=200)
        await h("target-price-all", "GET", API + "/reports/target-price", expect=200)
        await h("target-price-item", "GET", API + "/reports/target-price", params=PAIR, expect=200)
        await h(
            "target-preview",
            "POST",
            API + f"/reports/target-price/{S}/preview",
            operation=API + "/reports/target-price/{store}/preview",
            payload={"article": A, "target_roi_percent": 25, "target_drr_percent": 5},
            expect=200,
        )
        tgt = await h(
            "target-save",
            "PUT",
            API + f"/reports/target-price/{S}/targets",
            operation=API + "/reports/target-price/{store}/targets",
            payload={"article": A, "target_roi_percent": 34},
            expect=200,
        )
        if tgt.status_code == 200:
            tr = tgt.json().get("revision", "")
            await h(
                "target-conflict",
                "PUT",
                API + f"/reports/target-price/{S}/targets",
                operation=API + "/reports/target-price/{store}/targets",
                payload={"article": A, "target_roi_percent": 40},
                expect=409,
            )
            await h(
                "target-reset",
                "DELETE",
                API + f"/reports/target-price/{S}/targets",
                operation=API + "/reports/target-price/{store}/targets",
                params={"article": A, "revision": tr},
                expect=200,
            )
        goals = await h(
            "target-cabinet",
            "GET",
            API + f"/reports/target-price/settings/{S}",
            operation=API + "/reports/target-price/settings/{store}",
            expect=200,
        )
        if goals.status_code == 200:
            g = goals.json()
            await h(
                "target-cabinet-save",
                "PUT",
                API + f"/reports/target-price/settings/{S}",
                operation=API + "/reports/target-price/settings/{store}",
                payload={"revision": g["revision"], **g["values"], "target_drr_percent": 6},
                expect=200,
            )
        await h(
            "target-xlsx",
            "POST",
            API + "/reports/target-price.xlsx",
            payload={"rows": [{"store_slug": S, "article": A}]},
            expect=200,
        )
        await h("profit", "GET", API + "/reports/unit-profit", params={"store": S, **PERIOD}, expect=200)
        await h(
            "profit-filters", "GET", API + "/reports/unit-profit/filters", params={"store": S}, expect=200
        )
        control["fail_category"] = True
        await h(
            "profit-partial-category",
            "GET",
            API + "/reports/unit-profit",
            params={"store": "tris", "date_from": FROM, "date_to": TO, "page_size": 4},
            expect=200,
        )
        control["fail_category"] = False
        await h(
            "profit-with-pagination",
            "GET",
            API + "/reports/unit-profit",
            params=[
                ("store", S),
                ("store", "tris"),
                ("article", A),
                ("page", 1),
                ("page_size", 20),
                ("daily_details", "true"),
                *PERIOD.items(),
            ],
            expect=200,
        )
        await h(
            "profit-xlsx",
            "GET",
            "/sales/unit-economics-1c/ozon/reports/unit-profit.xlsx",
            params={"store": S, **PERIOD},
            expect=200,
        )
        cab = await h(
            "cabinet", "GET", API + f"/cabinets/{S}", operation=API + "/cabinets/{store}", expect=200
        )
        if cab.status_code == 200:
            cb = cab.json()
            body = {
                "revision": cb["revision"],
                "expenses": {**cb["values"]["expenses"], "acquiring_percent": 1.1},
            }
            await h(
                "cabinet-save",
                "PUT",
                API + f"/cabinets/{S}",
                operation=API + "/cabinets/{store}",
                payload=body,
                expect=200,
            )
            await hit(
                other,
                "cabinet-conflict",
                "PUT",
                API + f"/cabinets/{S}",
                operation=API + "/cabinets/{store}",
                payload=body,
                expect=409,
            )
            await h(
                "cabinet-no-section",
                "PUT",
                API + f"/cabinets/{S}",
                operation=API + "/cabinets/{store}",
                payload={"revision": cb["revision"]},
                expect=422,
            )
        await h("tariffs", "GET", API + "/tariffs", expect=200, save=False)
        await h("logistics-tariffs", "GET", API + "/logistics/tariffs", expect=200)
        await h("category", "GET", API + "/category", params=PAIR, expect=200)
        await h("related", "GET", API + "/related", params=PAIR, expect=200)
        await h("promotions-empty", "GET", API + "/promotions", params=PAIR, expect=200)
        boost = await h("promotion-settings", "GET", API + "/promotions/settings", expect=200)
        if boost.status_code == 200:
            bs = boost.json()
            await h(
                "promotion-settings-save",
                "PUT",
                API + "/promotions/settings",
                payload={"revision": bs["revision"], "values": bs["values"]},
                expect=200,
            )
        control["fail_category"] = True
        await h(
            "category-upstream-denied",
            "GET",
            API + "/category",
            params={"store": "rimili", "article": "probe"},
            expect=502,
        )
        control["fail_category"] = False
        await h(
            "calculator-minimal", "POST", API + "/calculator/calculate", payload={"values": {}}, expect=200
        )
        await h("calculator-empty", "POST", API + "/calculator/calculate", payload={}, expect=422)
        await h(
            "commission",
            "POST",
            API + "/commission/calculate",
            payload={"price": "1000.00", "percent": "15"},
            expect=200,
        )
        await h("logistics", "POST", API + "/logistics/calculate", payload={}, expect=200)
        await h(
            "price-calculator",
            "POST",
            API + "/prices/calculate",
            payload={"values": {"seller_price": "1000", "spp_percent": "10", "wallet_percent": "5"}},
            expect=200,
        )
        scenario = {
            "seller_price": "1000",
            "buyer_price": "900",
            "wallet_price": "855",
            "purchase": "200",
            "fulfillment": "10",
            "buyout_percent": "85",
            "commission_amount": "150",
            "logistics_amount": "80",
            "storage_amount": "0",
            "advertising_amount": "0",
            "acquiring_amount": "0",
            "team_amount": "0",
            "unallocated_amount": "0",
            "vat_amount": "0",
            "usn_amount": "0",
            "advertising_manual": True,
            "acquiring_percent": "0",
            "team_percent": "0",
            "unallocated_percent": "0",
            "vat_percent": "0",
            "usn_percent": "0",
        }
        price_model = {
            "values": {
                "base_price": "1000",
                "seller_price": "1000",
                "spp_percent": "10",
                "wallet_percent": "5",
                "commission_percent": "15",
                "commission_mode": "manual",
                "regular_commission_percent": "15",
            }
        }
        await h(
            "roi-incomplete",
            "POST",
            API + "/calculator/roi",
            payload={"values": {}, "prices": {"values": {}}, "roi": 25},
            expect=422,
        )
        await h(
            "roi",
            "POST",
            API + "/calculator/roi",
            payload={"values": scenario, "prices": price_model, "roi": 25},
            expect=200,
        )
        await h(
            "target-calculator",
            "POST",
            API + "/calculator/target",
            payload={"values": scenario, "prices": price_model, "target": "roi", "value": 25},
            expect=200,
        )
        await h(
            "promotion-calculator",
            "POST",
            API + "/promotions/calculate",
            payload={"product": {"id": 1230}, "currency": "RUB", "values": {}, "prices": {"values": {}}},
            expect=200,
        )
        await h(
            "promotion-table",
            "POST",
            API + "/promotions/table",
            payload={"items": [], "currency": "RUB", "values": {}, "prices": {"values": {}}},
            expect=200,
        )
        await h("analytics-analyzer", "GET", ANA + "/analyzer", params={"week": WEEK}, expect=200)
        await h("analytics-ephemerides", "GET", ANA + "/ephemerides", params={"week": WEEK}, expect=200)
        await h("analytics-sales", "GET", ANA + "/sales-api", params=PERIOD, expect=200)
        await h("analytics-comments", "GET", ANA + "/ephemerides/comments", params={"week": WEEK}, expect=200)
        comment = {**PAIR, "week": WEEK, "kind": "competitor"}
        await h(
            "analytics-comment-save",
            "PUT",
            ANA + "/ephemerides/comments",
            payload={**comment, "text": "Тестовый комментарий", "version": 0},
            expect=200,
        )
        await h(
            "analytics-comment-conflict",
            "PUT",
            ANA + "/ephemerides/comments",
            payload={**comment, "text": "Устаревшая версия", "version": 0},
            expect=409,
        )
        await h(
            "comment-revisions", "GET", ANA + "/ephemerides/comments/revisions", params=comment, expect=200
        )
        forecast = await h(
            "forecast", "GET", ANA + f"/settings/{S}", operation=ANA + "/settings/{store}", expect=200
        )
        if forecast.status_code == 200:
            await h(
                "forecast-save",
                "PUT",
                ANA + f"/settings/{S}",
                operation=ANA + "/settings/{store}",
                payload=forecast.json(),
                expect=200,
            )
        note = await h(
            "note-create",
            "POST",
            ANA + "/analyzer/notes",
            payload={**PAIR, "day": TODAY, "note": "Тестовая заметка"},
            expect=200,
        )
        if note.status_code == 200:
            ident = note.json()["note"]["id"]
            await h(
                "note-edit",
                "PUT",
                ANA + f"/analyzer/notes/{ident}",
                operation=ANA + "/analyzer/notes/{note_id}",
                payload={"note": "Новая тестовая заметка", "previous_note": "Тестовая заметка"},
                expect=200,
            )
        await h("price-history", "GET", API + "/prices", params=PAIR, expect=200)
        price_payload = {**PAIR, "target_field": "seller_price", "target_price": "950.00"}
        await h(
            "price-negotiation-406",
            "POST",
            API + "/prices/preview",
            payload=price_payload,
            headers={"Accept-Encoding": "*;q=0"},
            expect=406,
        )
        price = await h("price-preview", "POST", API + "/prices/preview", payload=price_payload, expect=200)
        if price.status_code == 200:
            oid = price.json()["id"]
            await hit(
                other,
                "price-operation-other-user",
                "POST",
                API + f"/prices/{oid}/check",
                operation=API + "/prices/{operation_id}/check",
                params={"store": S},
                expect=404,
            )
            await h(
                "price-confirm-mock",
                "POST",
                API + f"/prices/{oid}/confirm",
                operation=API + "/prices/{operation_id}/confirm",
                params={"store": S},
                payload={"confirmed": True},
                expect=200,
            )
            await asyncio.sleep(0.2)
            await h(
                "price-confirm-same-id",
                "POST",
                API + f"/prices/{oid}/confirm",
                operation=API + "/prices/{operation_id}/confirm",
                params={"store": S},
                payload={"confirmed": True},
                expect=200,
            )
            await h(
                "price-check-mock",
                "POST",
                API + f"/prices/{oid}/check",
                operation=API + "/prices/{operation_id}/check",
                params={"store": S},
                expect=200,
            )
        capacity = app.state.async_resources.ozon_list_cache.capacity
        original_deadline = capacity.queue_seconds
        capacity.queue_seconds = 0.02
        try:
            async with capacity.slot():
                await h(
                    "full-overloaded",
                    "GET",
                    API,
                    params={"store": "tris", "date_from": FROM, "date_to": TO},
                    expect=503,
                )
        finally:
            capacity.queue_seconds = original_deadline
        comments = "/api/unit-economics-1c/product-comments/OZON"
        comments_path = "/api/unit-economics-1c/product-comments/{marketplace}"
        await h("product-comments-read", "GET", comments, operation=comments_path, expect=200)
        await h(
            "product-comment-save",
            "PUT",
            comments,
            operation=comments_path,
            payload={"store_slug": S, "article": A, "text": "Комментарий тестового товара"},
            expect=200,
        )
        await h(
            "product-comment-import",
            "POST",
            comments + "/import",
            operation=comments_path + "/import",
            payload={"comments": [{"store_slug": S, "article": "partial", "text": "Тестовый импорт"}]},
            expect=200,
        )
        await h("legacy-html-page", "GET", "/sales/unit-economics-1c/ozon", expect=200, save=False)
        await h("legacy-settings-page", "GET", "/admin/integrations/ozon/cabinets", expect=200, save=False)
        for suffix in ("analyzer", "ephemerides", "ephemerides/comments", "sales-api"):
            await h(
                "legacy-analytics-" + suffix.replace("/", "-"),
                "GET",
                "/analytics/ozon/" + suffix,
                expect=200,
                save=False,
            )
        for report in ("target-price", "unit-profit"):
            await h(
                "legacy-report-" + report,
                "GET",
                "/sales/unit-economics-1c/ozon/reports/" + report,
                expect=200,
                save=False,
            )
        await hit(other, "boost-shared-second-user", "GET", API + "/promotions/settings", expect=200)
        sessions = table_for(SessionRecord)
        users = table_for(UserRecord)
        async with db.transaction(write=True) as conn:
            second = await conn.scalar(
                users.select().with_only_columns(users.c.id).where(users.c.login == OTHER["login"])
            )
            await conn.execute(
                sessions.update()
                .where(sessions.c.user_id == second)
                .values(expires_at=(datetime.now(UTC) - timedelta(minutes=1)).isoformat())
            )
        await hit(other, "legacy-expired-session", "GET", API + "/products", expect=401)
        await h("legacy-json-page", "GET", "/sales/unit-economics-1c/ozon", params={"data": 1}, expect=200)
        await h("legacy-logout", "GET", "/logout", expect=303)
        await h("legacy-logout-api", "GET", API + "/products", expect=401)


async def main():
    from app.main import create_app

    await prepare()
    app = create_app()
    app.router.lifespan_context = lifespan
    config = uvicorn.Config(app, log_level="warning", access_log=False)
    server = uvicorn.Server(config)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", ARGS.port if ARGS.serve else 0))
        port = sock.getsockname()[1]
        if ARGS.serve:
            print(
                f"Fixture: http://localhost:{port}, login={CREDS['login']}, date_from={FROM}, date_to={TO}, week={WEEK}",
                flush=True,
            )
            await server.serve(sockets=[sock])
            return
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(10):
                while not server.started:
                    await asyncio.sleep(0.01)
            await drive(f"http://localhost:{port}", app)
        finally:
            server.should_exit = True
            await task

            def dump(name, value):
                (ROOT / name).write_text(
                    json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
                )

            dump("responses.json", bodies)
            dump(
                "cases.json",
                {
                    "test_day": TODAY,
                    "week": WEEK,
                    "period": PERIOD,
                    "requests": records,
                    "seller_mock_calls": dict(calls),
                },
            )
            dump("live-schema.json", app.openapi())


if __name__ == "__main__":
    asyncio.run(main())
