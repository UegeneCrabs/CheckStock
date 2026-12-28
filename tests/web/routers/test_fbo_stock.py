import asyncio
import hashlib
import json
import unittest
from collections.abc import Awaitable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import Table, insert, select, update

from app.access.auth import SESSION_COOKIE
from app.container import fbo_stock_service
from app.core.constants import INBOUND_SCHEDULE
from app.dto.fbo_stock import FboStockResult, FboTarget
from app.dto.identity import SessionToken, User
from app.dto.inbound_supplies import InboundItem, InboundMarketplace, InboundStage, InboundSupply
from app.infrastructure.async_database import AsyncDatabase, table_for, upsert
from app.infrastructure.fbo_stock_repository import (
    ACTIVITY,
    BARCODES,
    BATCHES,
    CATALOG,
    FULFILLMENTS,
    ITEMS,
    LINKS,
    MOVEMENTS,
    OPERATION_ITEMS,
    OPERATIONS,
    PRICES,
    REQUESTS,
    SNAPSHOTS,
    STOCK,
    SUPPLIES,
    FboStockRepository,
    FboStockUnitOfWork,
)
from app.infrastructure.orm import OrmBase
from app.infrastructure.ozon_cabinet_orm import OzonEconomicsRevisionRecord
from app.stock.fbo_sync import reconcile_saved
from app.web.middleware import AuthenticationMiddleware
from app.web.routers.fbo_stock import router

RIMILI = "/stock/rimili/fbo-stock"
YM = "YANDEX MARKET"
NUMBER = "001-А/7"
KEY = "fbo-wms-test-00001"
MISSING = "fbo_wms_request_number_required"
STATUS = "fbo_fulfillment_status"
WAREHOUSE = (STOCK, SNAPSHOTS, BATCHES, LINKS, ITEMS, OPERATIONS, OPERATION_ITEMS, ACTIVITY)
TABLES = (
    *WAREHOUSE,
    FULFILLMENTS,
    MOVEMENTS,
    REQUESTS,
    CATALOG,
    BARCODES,
    PRICES,
    table_for(OzonEconomicsRevisionRecord),
)
SOURCES = ("A", "B", "АВИТО", "ДЕТСКИЙ МИР")
STATES = {"WB": "2", "OZON": "READY_TO_SUPPLY", YM: "CREATED"}
OMITTED = object()


def fbo_database(path: Path) -> AsyncDatabase:
    return AsyncDatabase(url="", path=path)


def user_for_token(token: SessionToken) -> User | None:
    employees = {"employee": 1, "other": 2}
    if token.value not in employees:
        return None
    return User(
        id=employees[token.value], full_name=token.value, login=token.value, created_at=datetime.now(UTC)
    )


def application(database: AsyncDatabase) -> FastAPI:
    app = FastAPI()
    app.state.container = SimpleNamespace(identity=SimpleNamespace(user_for_token=user_for_token))
    app.state.async_resources = SimpleNamespace(database=database)
    app.add_middleware(AuthenticationMiddleware)
    app.include_router(router)
    return app


class FboStockHttpTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        asyncio.get_running_loop().set_debug(False)
        self.path = Path(self.enterContext(TemporaryDirectory())) / "fbo.sqlite3"
        self.database = self.new_database()
        self.app = application(self.database)
        self.client = await self.new_client(self.app)
        self.mp: InboundMarketplace = "WB"
        async with self.database.transaction(write=True) as connection:
            await connection.run_sync(OrmBase.metadata.create_all, tables=TABLES)
            await connection.execute(insert(FULFILLMENTS), [{"name": source} for source in SOURCES])

    def new_database(self) -> AsyncDatabase:
        database = fbo_database(self.path)
        self.addAsyncCleanup(database.close)
        return database

    async def new_client(self, app: FastAPI, token: str = "employee") -> AsyncClient:
        return await self.enterAsyncContext(
            AsyncClient(
                transport=ASGITransport(app=app),
                base_url="https://checkstock.test",
                cookies={SESSION_COOKIE: token} if token else {},
                headers={"Accept": "application/json"},
            )
        )

    async def sync(self, store: str = "rimili") -> None:
        target = FboTarget(store_slug=store, marketplace=self.mp)
        await fbo_stock_service(self.app.state.async_resources).sync(target)

    async def snapshot(
        self,
        *,
        store: str = "rimili",
        status: str = "",
        stage: InboundStage = "transit",
        quantity: int = 5,
        accepted: int | None = None,
        confirmed: bool = True,
        unavailable: bool = False,
        days_old: int = 0,
        extra_item: bool = False,
        second: bool = False,
    ) -> None:
        now = datetime.now(UTC)
        items = [InboundItem(article="X", quantity=quantity, accepted_quantity=accepted)] if confirmed else []
        if extra_item:
            items.append(InboundItem(article="Y", quantity=2))
        supply = InboundSupply(
            key="S1",
            supply_id="supply-1",
            warehouse="Склад",
            number="YM-123" if self.mp == YM else "WB-77",
            order_id="ID-91" if self.mp == YM else "MP-51",
            status=status or STATES[self.mp],
            status_label=status or STATES[self.mp],
            stage=stage,
            planned_at=(now - timedelta(days=days_old)).isoformat(),
            unavailable=unavailable,
            composition_confirmed=confirmed,
            items=tuple(items),
        )
        supplies = [supply]
        if second:
            supplies.append(supply.model_copy(update={"key": "S2", "supply_id": "supply-2"}))
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                upsert(
                    connection,
                    SNAPSHOTS,
                    {
                        "store_slug": store,
                        "marketplace": self.mp,
                        "status": "ok",
                        "last_success": now.isoformat(),
                        "payload_json": SUPPLIES.dump_json(
                            tuple(supplies), exclude_computed_fields=True
                        ).decode(),
                    },
                    ("store_slug", "marketplace"),
                )
            )
        await self.sync(store)

    async def seed(
        self,
        mp: InboundMarketplace = "WB",
        *,
        store: str = "rimili",
        stock: int = 8,
        selected: bool = False,
        extra_item: bool = False,
        **supply,
    ) -> None:
        self.mp = mp
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                insert(STOCK),
                [
                    {
                        "store_slug": store,
                        "marketplace": mp,
                        "fulfillment": source,
                        "article": "X",
                        "quantity": stock if source == "A" else 8,
                    }
                    for source in SOURCES
                ],
            )
            if extra_item:
                await connection.execute(
                    insert(STOCK).values(
                        store_slug=store, marketplace=mp, fulfillment="A", article="Y", quantity=4
                    )
                )
        await self.snapshot(store=store, extra_item=extra_item, **supply)
        if selected:
            self.success(await self.choose(store=store))

    async def set_stock(self, quantity: int) -> None:
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                update(STOCK)
                .where(
                    STOCK.c.article == "X",
                    STOCK.c.fulfillment == "A",
                    STOCK.c.marketplace == self.mp,
                    STOCK.c.store_slug == "rimili",
                )
                .values(quantity=quantity)
            )

    async def state(self, *tables: Table) -> list:
        async with self.database.transaction() as connection:
            return [
                (await connection.execute(select(table).order_by(*table.primary_key))).all()
                for table in tables
            ]

    async def warehouse(self) -> list:
        return await self.state(*WAREHOUSE)

    async def stored(self) -> dict:
        async with self.database.transaction() as connection:
            payload = (await connection.scalars(select(MOVEMENTS.c.payload_json))).one()
        return json.loads(payload)

    async def saved_response(self, key: str = KEY) -> dict:
        async with self.database.transaction() as connection:
            payload = (
                await connection.scalars(
                    select(REQUESTS.c.response_json).where(
                        REQUESTS.c.request_key == key, REQUESTS.c.status_code == 200
                    )
                )
            ).one()
        return FboStockResult.model_validate_json(payload).model_dump(mode="json")["movement"]

    async def assert_stock(
        self, quantity: int, *, dispatches: tuple[int, ...] = (), returns: tuple[int, ...] = ()
    ) -> None:
        async with self.database.transaction() as connection:
            stock = await connection.execute(
                select(STOCK.c.fulfillment, STOCK.c.quantity).where(
                    STOCK.c.article == "X", STOCK.c.fulfillment.in_(("A", "B"))
                )
            )
            self.assertEqual(dict(stock.all()), {"A": quantity, "B": 8})
            operations = await connection.execute(
                select(OPERATIONS.c.kind, OPERATIONS.c.from_fulfillment, OPERATION_ITEMS.c.quantity)
                .join(OPERATION_ITEMS, OPERATION_ITEMS.c.operation_id == OPERATIONS.c.id)
                .where(OPERATIONS.c.kind.in_(("fbo_dispatch", "fbo_cancel")))
                .order_by(OPERATIONS.c.id)
            )
            self.assertEqual(
                operations.all(),
                [("fbo_dispatch", "A", qty) for qty in dispatches]
                + [("fbo_cancel", "A", qty) for qty in returns],
            )

    async def report(self, *, store: str = "rimili", mp: str = "", client: AsyncClient | None = None) -> dict:
        response = await (client or self.client).get(
            f"/stock/{store}/fbo-stock", params={"mp": mp or self.mp}
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["ok"])
        return response.json()

    async def movement(self, supply_key: str = "S1", **target) -> dict:
        report = await self.report(**target)
        matches = [row for row in report["movements"] if row["supply"]["key"] == supply_key]
        self.assertEqual(len(matches), 1)
        return matches[0]

    async def command(
        self,
        action: str,
        *,
        key: str | None = "",
        client: AsyncClient | None = None,
        store: str = "rimili",
        mp: str = "",
        supply_key: str = "S1",
        **fields,
    ) -> Response:
        return await (client or self.client).post(
            f"/stock/{store}/fbo-stock",
            headers={"Idempotency-Key": key or uuid4().hex} if key is not None else {},
            json={
                "marketplace": mp or self.mp,
                "supply_key": supply_key,
                "action": action,
                "batch_ids": [],
                **fields,
            },
        )

    async def choose(self, ff: str = "A", number: object = NUMBER, **target) -> Response:
        if number is not OMITTED:
            target["wms_request_number"] = number
        return await self.command("select_fulfillment", fulfillment=ff, **target)

    async def post(self, **fields) -> Response:
        return await self.command("post", fulfillment="A", **fields)

    def success(self, response: Response) -> dict:
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["ok"])
        return response.json()["movement"]

    def pair(self, row: dict, ff: str = "A", number: str = NUMBER) -> None:
        self.assertIn("wms_request_number", row)
        self.assertEqual((row["fulfillment"], row["wms_request_number"]), (ff, number))

    async def confirmed(self, response: Response, ff: str = "A", number: str = NUMBER, **target) -> dict:
        row = self.success(response)
        self.pair(row, ff, number)
        self.assertEqual(await self.movement(**target), row)
        return row

    async def rejected(self, request: Awaitable[Response], code: str) -> None:
        before = await self.state(MOVEMENTS, REQUESTS, *WAREHOUSE)
        initial = await self.report()
        response = await request
        if code == "validation":
            self.assertEqual(response.status_code, 422, response.text)
            error = response.json()["detail"][0]
            self.assertEqual(error["loc"], ["body", "wms_request_number"])
            self.assertNotEqual(error["type"], "extra_forbidden")
        else:
            self.assertEqual(response.status_code, 400, response.text)
            self.assertEqual(response.json(), {"ok": False, "code": code})
        self.assertEqual(await self.report(), initial)
        self.assertEqual(await self.state(MOVEMENTS, REQUESTS, *WAREHOUSE), before)

    async def legacy(self, ff: str, *, replay: bool = False) -> None:
        await self.seed()
        data = await self.stored()
        data.pop("wms_request_number", None)
        data.update(
            fulfillment=ff,
            checked_fulfillment=ff,
            processed=bool(ff),
            can_post=bool(ff),
            stock_checked=bool(ff),
        )
        async with self.database.transaction(write=True) as connection:
            await connection.execute(update(MOVEMENTS).values(payload_json=json.dumps(data)))
            if replay:
                payload = '{"marketplace":"WB","supply_key":"S1","action":"select_fulfillment","batch_ids":[]'
                payload += ',"fulfillment":"A"}' if ff else "}"
                await connection.execute(
                    insert(REQUESTS).values(
                        store_slug="rimili",
                        user_id=1,
                        request_key=KEY,
                        payload_hash=hashlib.sha256(payload.encode()).hexdigest(),
                        status_code=200,
                        response_json=json.dumps({"ok": True, "movement": data}),
                        created_at=datetime.now(UTC).isoformat(),
                    )
                )

    async def shortage(self, response: Response, before: list, *, keep: bool = False) -> None:
        row = await self.confirmed(response, "A" if keep else "", NUMBER if keep else "")
        self.assertEqual(row["issue"], "shortage")
        self.assertEqual(row["processed"], keep)
        self.assertEqual(row["checked_fulfillment"], "A")
        self.assertEqual(row["shortages"], [{"article": "X", "required": 5, "available": 3, "missing": 2}])
        self.assertTrue(row["stock_checked"])
        self.assertTrue(row["can_select_fulfillment"])
        self.assertFalse(row["can_post"])
        self.assertEqual(row["posted_at"], "")
        self.assertEqual(row["allocations"], [])
        self.assertEqual(await self.warehouse(), before)

    async def posted(self, mp: InboundMarketplace = "WB") -> dict:
        await self.seed(mp, selected=True)
        row = await self.confirmed(await self.post())
        self.assertEqual(row["remaining_quantity"], 5)
        await self.assert_stock(3, dispatches=(5,))
        return row

    async def batches(self, *batches: tuple[int, str, int]) -> list:
        await self.seed(selected=True)
        async with self.database.transaction(write=True) as connection:
            for batch, ff, qty in batches:
                await connection.execute(
                    insert(BATCHES).values(
                        id=batch,
                        store_slug="rimili",
                        kind="fbo_shipment",
                        from_fulfillment=ff,
                        from_marketplace="WB",
                        to_marketplace="WB",
                        to_fulfillment="Склад",
                        sent_by_name="operator",
                        sent_at=datetime.now(UTC).isoformat(),
                    )
                )
                await connection.execute(
                    insert(ITEMS).values(batch_id=batch, from_article="X", to_article="X", sent_quantity=qty)
                )
                await connection.execute(
                    update(STOCK).where(STOCK.c.fulfillment == ff).values(quantity=STOCK.c.quantity - qty)
                )
        await self.sync()
        report = await self.report()
        self.assertEqual(report["linked_batch_ids"], [])
        self.assertCountEqual([row["id"] for row in report["legacy"]], [batch for batch, _, _ in batches])
        self.assertEqual(report["movements"][0]["issue"], "legacy_review")
        self.pair(report["movements"][0])
        return await self.state(STOCK, OPERATIONS, OPERATION_ITEMS)

    async def linked(
        self, response: Response, before: list, ids: list[int], expected: dict[str, int], ff: str, number: str
    ) -> None:
        row = await self.confirmed(response, ff, number)
        self.assertEqual({a["fulfillment"]: a["quantity"] for a in row["allocations"]}, expected)
        self.assertTrue(row["posted_at"])
        self.assertTrue(row["processed"])
        self.assertFalse(row["can_select_fulfillment"])
        report = await self.report()
        self.assertEqual(report["legacy"], [])
        self.assertCountEqual(report["linked_batch_ids"], ids)
        async with self.database.transaction() as connection:
            links = await connection.execute(select(LINKS.c.batch_id, LINKS.c.supply_key))
            self.assertCountEqual(links.all(), [(batch, "S1") for batch in ids])
        self.assertEqual(await self.state(STOCK, OPERATIONS, OPERATION_ITEMS), before)

    async def returned(self) -> None:
        row = await self.movement()
        self.pair(row)
        self.assertEqual(row["state"], "cancelled")
        self.assertTrue(row["supply"]["archived"])
        self.assertEqual(row["remaining_quantity"], 0)
        self.assertEqual(row["allocations"][0]["quantity"], 2)
        self.assertEqual(row["allocations"][0]["received_quantity"], 2)
        await self.assert_stock(6, dispatches=(5,), returns=(3,))
        async with self.database.transaction() as connection:
            batch = await connection.execute(
                select(ITEMS.c.sent_quantity, ITEMS.c.received_quantity, ITEMS.c.cancelled_quantity)
            )
            self.assertEqual(batch.one(), (5, 2, 3))

    # Тест-кейс: WB. Запись и повторное чтение.
    # allureid: 861b5d2b-7fbe-45bb-9846-104387e64e9b
    async def test_wb_preserves_text_across_restart(self) -> None:
        """Тест-кейс: WB. Запись и повторное чтение.

        Ожидается запись пары без списания и без изменения реквизитов площадки.
        """
        # Given
        await self.seed()
        before = await self.warehouse()
        self.assertFalse((await self.movement())["processed"])
        # When
        response = await self.choose(number="  001-А/7  бZ  ", key=KEY)
        # Then
        row = await self.confirmed(response, "A", "001-А/7  бZ")
        self.assertEqual(row, await self.saved_response())
        self.pair(await self.stored(), "A", "001-А/7  бZ")
        await self.client.aclose()
        await self.database.close()
        self.database = self.new_database()
        self.app = application(self.database)
        self.client = await self.new_client(self.app)
        await reconcile_saved(self.database)
        for actual in (row, await self.movement()):
            self.pair(actual, "A", "001-А/7  бZ")
            self.assertEqual(actual["checked_fulfillment"], "A")
            self.assertEqual(actual["supply"]["number"], "WB-77")
            self.assertEqual(actual["supply"]["order_id"], "MP-51")
            for flag in ("processed", "stock_checked", "can_select_fulfillment", "can_post"):
                self.assertTrue(actual[flag])
            self.assertEqual(actual["posted_at"], "")
            self.assertEqual(actual["allocations"], [])
        self.assertEqual(await self.warehouse(), before)

    # Тест-кейс: Ozon до подтверждения состава.
    # allureid: 01cad34f-b8da-46e2-a411-bfd0cc5fc319
    async def test_ozon_data_filling(self) -> None:
        """Тест-кейс: Ozon до подтверждения состава.

        Ожидается выбор до подтверждения состава и проверка остатков после него.
        """
        # Given
        await self.seed("OZON", status="DATA_FILLING", confirmed=False)
        self.assertTrue((await self.movement())["can_select_fulfillment"])
        # When
        response = await self.choose()
        # Then
        early = await self.confirmed(response)
        self.assertTrue(early["processed"])
        self.assertFalse(early["stock_checked"])
        self.assertFalse(early["can_post"])
        self.assertEqual(early["shortages"], [])
        await self.snapshot()
        ready = await self.movement()
        self.pair(ready)
        self.assertTrue(ready["stock_checked"])
        self.assertTrue(ready["can_post"])
        self.assertEqual(ready["allocations"], [])
        await self.assert_stock(8)

    # Тест-кейс: Яндекс Маркет. Исправление номера.
    # allureid: c5a7004c-9a81-420d-890b-01a1964512fe
    async def test_yandex_number_correction(self) -> None:
        """Тест-кейс: Яндекс Маркет. Исправление номера.

        Ожидается изменение только номера заявки без изменения поставки Маркета.
        """
        # Given
        await self.seed(YM, selected=True)
        self.pair(await self.movement())
        before = await self.warehouse()
        # When
        response = await self.choose(number="0007")
        # Then
        row = await self.confirmed(response, "A", "0007")
        self.assertEqual(row["checked_fulfillment"], "A")
        self.assertEqual(row["supply"]["number"], "YM-123")
        self.assertEqual(row["supply"]["order_id"], "ID-91")
        self.assertTrue(row["can_post"])
        self.assertFalse(row["posted_at"])
        self.assertEqual(await self.warehouse(), before)

    # Тест-кейс: Смена ФФ и совпадающие номера.
    # allureid: d0d62e93-a5fa-4d9d-bb59-1f78b448f888
    async def test_switch_fulfillment_same_number(self) -> None:
        """Тест-кейс: Смена ФФ и совпадающие номера.

        Ожидается повтор номера на двух поставках с независимым выбором ФФ.
        """
        # Given
        await self.seed(selected=True, second=True)
        other = await self.confirmed(
            await self.choose("B", "0007", supply_key="S2"), "B", "0007", supply_key="S2"
        )
        await self.set_stock(3)
        self.assertEqual((await self.movement())["shortages"][0]["missing"], 2)
        before = await self.warehouse()
        # When
        response = await self.choose("B", "0007")
        # Then
        row = await self.confirmed(response, "B", "0007")
        self.assertEqual(row["checked_fulfillment"], "B")
        self.assertTrue(row["stock_checked"])
        self.assertTrue(row["can_post"])
        self.assertEqual(row["shortages"], [])
        self.assertEqual(await self.movement("S2"), other)
        self.assertEqual(await self.warehouse(), before)

    # Тест-кейс: Новый выбор старой поставки WB.
    # allureid: ce0d2f25-c5d5-438a-b7c7-13b91d889102
    async def test_legacy_reselection_requires_number(self) -> None:
        """Тест-кейс: Новый выбор старой поставки WB.

        Ожидается отказ новому выбору без номера и сохранение прежнего ФФ.
        """
        # Given
        await self.legacy("A")
        # When
        await self.rejected(self.choose("B", OMITTED), MISSING)
        # Then
        row = await self.movement()
        self.pair(row, "A", "")
        self.assertTrue(row["can_post"])

    # Тест-кейс: Пустой номер на Ozon.
    # allureid: 7a78f756-4bfb-4b7f-970b-680189b26c6b
    async def test_ozon_empty_number(self) -> None:
        """Тест-кейс: Пустой номер на Ozon.

        Ожидается обязательность номера даже до подтверждения состава.
        """
        # Given
        await self.seed("OZON", status="DATA_FILLING", confirmed=False)
        self.assertTrue((await self.movement())["can_select_fulfillment"])
        # When
        await self.rejected(self.choose(number=""), MISSING)
        # Then
        row = await self.movement()
        self.pair(row, "", "")
        self.assertFalse(row["processed"])
        self.assertFalse(row["can_post"])

    # Тест-кейс: Пробелы вместо номера на Яндекс Маркете.
    # allureid: 89868399-bb8c-44ce-97c1-6a471215f6c2
    async def test_yandex_whitespace_number(self) -> None:
        """Тест-кейс: Пробелы вместо номера на Яндекс Маркете.

        Ожидается отказ без перезаписи прежней пары.
        """
        # Given
        await self.seed(YM, selected=True)
        # When
        await self.rejected(self.choose(number="   "), MISSING)
        # Then
        self.pair(await self.movement())

    # Тест-кейс: Номер без ФФ.
    # allureid: b276e03f-91a0-40a6-995a-e75d97abae4b
    async def test_number_without_fulfillment(self) -> None:
        """Тест-кейс: Номер без ФФ.

        Ожидается отказ без сброса выбранного ФФ.
        """
        # Given
        await self.seed(selected=True)
        # When
        await self.rejected(self.choose("", "009"), "fbo_fulfillment_required")
        # Then
        row = await self.movement()
        self.pair(row)
        self.assertTrue(row["processed"])
        self.assertTrue(row["can_post"])

    # Тест-кейс: Явный null.
    # allureid: f729d569-bb2c-4340-9057-bc2ec30af428
    async def test_null_number(self) -> None:
        """Тест-кейс: Явный null.

        Ожидается ошибка 422 на поле номера и сохранение прежней пары.
        """
        # Given
        await self.seed(selected=True)
        # When
        await self.rejected(self.choose(number=None), "validation")
        # Then
        self.pair(await self.movement())

    # Тест-кейс: Число вместо текста.
    # allureid: 2ff35292-f3ee-49c8-b111-ee5a64720162
    async def test_numeric_number(self) -> None:
        """Тест-кейс: Число вместо текста.

        Ожидается ошибка 422 на поле номера и сохранение прежней пары.
        """
        # Given
        await self.seed(selected=True)
        # When
        await self.rejected(self.choose(number=17), "validation")
        # Then
        self.pair(await self.movement())

    # Тест-кейс: Разрыв строки LF.
    # allureid: 54d30920-d0a2-41dc-b3eb-d4a650dc68c1
    async def test_line_feed_number(self) -> None:
        """Тест-кейс: Разрыв строки LF.

        Ожидается ошибка 422 на поле номера и сохранение прежней пары.
        """
        # Given
        await self.seed(selected=True)
        # When
        await self.rejected(self.choose(number="001\nА"), "validation")
        # Then
        self.pair(await self.movement())

    # Тест-кейс: Разрыв строки CR.
    # allureid: c3e9d3fc-4d1e-4b76-97eb-9908b7e4f97f
    async def test_carriage_return_number(self) -> None:
        """Тест-кейс: Разрыв строки CR.

        Ожидается ошибка 422 на поле номера и сохранение прежней пары.
        """
        # Given
        await self.seed(selected=True)
        # When
        await self.rejected(self.choose(number="001\rА"), "validation")
        # Then
        self.pair(await self.movement())

    # Тест-кейс: Ручная очистка.
    # allureid: 665be95f-741a-4c79-9fbf-9a5a015d494b
    async def test_clear_both_fields(self) -> None:
        """Тест-кейс: Ручная очистка.

        Ожидается снятие выбора, номера и результата проверки.
        """
        # Given
        await self.seed(selected=True)
        before = await self.warehouse()
        # When
        response = await self.choose("", "")
        # Then
        row = await self.confirmed(response, "", "")
        self.assertEqual(row["checked_fulfillment"], "")
        self.assertFalse(row["processed"])
        self.assertFalse(row["stock_checked"])
        self.assertFalse(row["can_post"])
        self.assertTrue(row["can_select_fulfillment"])
        self.assertEqual(row["shortages"], [])
        self.assertEqual(await self.warehouse(), before)

    # Тест-кейс: WB. Нехватка при выборе.
    # allureid: 64c3e283-ada5-4b4e-9cee-d4945012d0c8
    async def test_wb_shortage_on_selection(self) -> None:
        """Тест-кейс: WB. Нехватка при выборе.

        Ожидается сброс пары и повторное требование номера.
        """
        # Given
        await self.seed(stock=3)
        before = await self.warehouse()
        # When
        response = await self.choose()
        # Then
        await self.shortage(response, before)
        await self.rejected(self.choose(number=OMITTED), MISSING)

    # Тест-кейс: Яндекс Маркет. Нехватка при смене.
    # allureid: d3512f30-7850-4df5-8286-1606d55d7c68
    async def test_yandex_shortage_on_change(self) -> None:
        """Тест-кейс: Яндекс Маркет. Нехватка при смене.

        Ожидается сброс без возврата к предыдущему ФФ.
        """
        # Given
        await self.seed(YM, stock=3)
        old = await self.confirmed(await self.choose("B", "OLD-31"), "B", "OLD-31")
        self.assertTrue(old["can_post"])
        before = await self.warehouse()
        # When
        response = await self.choose()
        # Then
        await self.shortage(response, before)

    # Тест-кейс: Ozon. Нехватка при выборе.
    # allureid: cce3cb56-f8b1-488d-a5d8-ac5ced45af41
    async def test_ozon_shortage_on_selection(self) -> None:
        """Тест-кейс: Ozon. Нехватка при выборе.

        Ожидается сохранение пары при нехватке и отсутствие автоматического списания.
        """
        # Given
        await self.seed("OZON", stock=3)
        before = await self.warehouse()
        # When
        response = await self.choose()
        # Then
        await self.shortage(response, before, keep=True)
        await self.set_stock(5)
        await self.sync()
        ready = await self.movement()
        self.pair(ready)
        self.assertTrue(ready["can_post"])
        self.assertEqual(ready["shortages"], [])
        self.assertFalse(ready["posted_at"])
        await self.assert_stock(5)

    # Тест-кейс: Чтение и сверка при нехватке.
    # allureid: e4db60a6-e80b-4b89-a8e0-5d7c728eb070
    async def test_report_and_sync_preserve_pair(self) -> None:
        """Тест-кейс: Чтение и сверка при нехватке.

        Ожидается чтение без записи и сверка без снятия выбора.
        """
        # Given
        await self.seed(selected=True)
        self.assertTrue((await self.movement())["can_post"])
        await self.set_stock(3)
        before = await self.state(MOVEMENTS)
        # When
        read = await self.movement()
        self.assertEqual(await self.state(MOVEMENTS), before)
        await self.sync()
        # Then
        for row in (read, await self.movement()):
            self.pair(row)
            self.assertTrue(row["processed"])
            self.assertFalse(row["can_post"])
            self.assertTrue(row["stock_checked"])
            self.assertEqual(row["checked_fulfillment"], "A")
            self.assertEqual(
                row["shortages"], [{"article": "X", "required": 5, "available": 3, "missing": 2}]
            )
            self.assertFalse(row["posted_at"])
            self.assertEqual(row["allocations"], [])
        self.pair(await self.stored())
        await self.assert_stock(3)

    # Тест-кейс: WB. Нехватка при первом проведении.
    # allureid: 7b992590-a3ba-4335-a678-6e7e10f06c62
    async def test_wb_shortage_on_post(self) -> None:
        """Тест-кейс: WB. Нехватка при первом проведении.

        Ожидается сброс пары без частичного списания.
        """
        # Given
        await self.seed(extra_item=True, selected=True)
        self.assertTrue((await self.movement())["can_post"])
        await self.set_stock(3)
        before = await self.warehouse()
        # When
        response = await self.post()
        # Then
        await self.shortage(response, before)
        await self.assert_stock(3)

    # Тест-кейс: Яндекс Маркет. Нехватка при первом проведении.
    # allureid: 95a94f94-085f-479e-b253-3ab2df953a95
    async def test_yandex_shortage_on_post(self) -> None:
        """Тест-кейс: Яндекс Маркет. Нехватка при первом проведении.

        Ожидается сброс пары без частичного списания.
        """
        # Given
        await self.seed(YM, selected=True)
        self.assertTrue((await self.movement())["can_post"])
        await self.set_stock(3)
        before = await self.warehouse()
        # When
        response = await self.post()
        # Then
        await self.shortage(response, before)
        await self.assert_stock(3)

    # Тест-кейс: Ozon. Нехватка при первом проведении.
    # allureid: 5b6eee57-374a-4043-bd57-f89ac56e7d42
    async def test_ozon_shortage_on_post(self) -> None:
        """Тест-кейс: Ozon. Нехватка при первом проведении.

        Ожидается сохранение пары и однократное списание после пополнения.
        """
        # Given
        await self.seed("OZON", selected=True)
        self.assertTrue((await self.movement())["can_post"])
        await self.set_stock(3)
        before = await self.warehouse()
        # When
        response = await self.post()
        # Then
        await self.shortage(response, before, keep=True)
        await self.set_stock(5)
        self.assertTrue((await self.movement())["can_post"])
        posted = await self.confirmed(await self.post())
        self.assertTrue(posted["posted_at"])
        self.assertEqual(posted["remaining_quantity"], 5)
        await self.assert_stock(0, dispatches=(5,))

    # Тест-кейс: Нехватка при корректировке проведённой WB.
    # allureid: 329df4a7-338e-4883-84a3-6b084d734126
    async def test_shortage_on_adjustment(self) -> None:
        """Тест-кейс: Нехватка при корректировке проведённой WB.

        Ожидается сохранение прежнего списания и списание ровно разницы после пополнения.
        """
        # Given
        posted = await self.posted()
        # When
        await self.snapshot(quantity=10)
        short = await self.movement()
        # Then
        self.assertEqual(short["issue"], "shortage")
        self.assertEqual(short["shortages"], [{"article": "X", "required": 10, "available": 8, "missing": 2}])
        self.assertEqual(short["allocations"][0]["quantity"], 5)
        self.assertEqual((await self.state(ITEMS))[0][0].sent_quantity, 5)
        await self.assert_stock(3, dispatches=(5,))
        await self.set_stock(5)
        await self.sync()
        adjusted = await self.movement()
        self.assertEqual(adjusted["shortages"], [])
        self.assertEqual(adjusted["allocations"][0]["quantity"], 10)
        await self.assert_stock(0, dispatches=(5, 5))
        for row in (short, adjusted):
            self.pair(row)
            self.assertFalse(row["can_select_fulfillment"])
            self.assertEqual(row["posted_at"], posted["posted_at"])

    # Тест-кейс: Старое движение и проведение.
    # allureid: a71c79f9-7bfd-44b0-ab6b-da9393edec0d
    async def test_post_legacy_without_number(self) -> None:
        """Тест-кейс: Старое движение и проведение.

        Ожидается проведение прежнего выбора без номера.
        """
        # Given
        await self.legacy("A")
        initial = await self.movement()
        self.assertTrue(initial["can_post"])
        # When
        response = await self.post()
        # Then
        self.pair(initial, "A", "")
        self.assertTrue(initial["processed"])
        self.assertTrue(initial["stock_checked"])
        posted = await self.confirmed(response, "A", "")
        self.assertTrue(posted["posted_at"])
        self.assertEqual(posted["remaining_quantity"], 5)
        self.assertFalse(posted["can_select_fulfillment"])
        self.assertFalse(posted["can_post"])
        await self.assert_stock(3, dispatches=(5,))

    # Тест-кейс: Проведение, приёмка и история.
    # allureid: 63905fab-b4bc-4f15-b699-82161ed908af
    async def test_post_receipt_and_history(self) -> None:
        """Тест-кейс: Проведение, приёмка и история.

        Ожидается исходный номер после проведения, приёмки и закрытия.
        """
        # Given
        await self.seed(selected=True)
        # When
        response = await self.post(wms_request_number="OTHER-77")
        # Then
        posted = await self.confirmed(response)
        self.assertEqual(posted["state"], "active")
        self.assertEqual(posted["remaining_quantity"], 5)
        await self.snapshot(status="4", accepted=2)
        partial = await self.movement()
        self.assertEqual(partial["allocations"][0]["received_quantity"], 2)
        self.assertEqual(partial["remaining_quantity"], 3)
        await self.snapshot(status="5", accepted=5)
        accepted = await self.movement()
        self.assertEqual(accepted["state"], "accepted")
        self.assertTrue(accepted["supply"]["archived"])
        self.assertEqual(accepted["remaining_quantity"], 0)
        for row in (posted, partial, accepted):
            self.pair(row)
            self.assertFalse(row["can_select_fulfillment"])
        await self.assert_stock(3, dispatches=(5,))

    # Тест-кейс: Запрет замены ФФ при проведении.
    # allureid: a1d95e99-1838-494d-b619-bbeb3f50c73f
    async def test_post_cannot_replace_choice(self) -> None:
        """Тест-кейс: Запрет замены ФФ при проведении.

        Ожидается отказ замене ФФ и номера через проведение.
        """
        # Given
        await self.seed(selected=True)
        self.assertTrue((await self.movement())["can_post"])
        self.assertIn("B", (await self.report())["fulfillments"])
        # When
        await self.rejected(
            self.command("post", fulfillment="B", wms_request_number="OTHER-77"), "fbo_fulfillment_required"
        )
        # Then
        row = await self.movement()
        self.pair(row)
        self.assertFalse(row["posted_at"])
        self.assertEqual(row["allocations"], [])

    # Тест-кейс: Неподтверждённый снимок при проведении.
    # allureid: 7b46f2a6-a16a-4a41-9c35-929782ec657d
    async def test_post_stale_snapshot(self) -> None:
        """Тест-кейс: Неподтверждённый снимок при проведении.

        Ожидается запрет проведения без потери пары.
        """
        # Given
        await self.seed(selected=True)
        self.assertTrue((await self.movement())["can_post"])
        stamp = datetime.now(UTC) - timedelta(seconds=INBOUND_SCHEDULE.stale_after_seconds, hours=1)
        async with self.database.transaction(write=True) as connection:
            await connection.execute(update(SNAPSHOTS).values(last_success=stamp.isoformat()))
        # When
        await self.rejected(self.post(), "fbo_supply_unconfirmed")
        # Then
        row = await self.movement()
        self.pair(row)
        self.assertFalse(row["can_post"])
        self.assertFalse(row["posted_at"])
        self.assertEqual(row["allocations"], [])

    # Тест-кейс: Смена после проведения.
    # allureid: 19d30f61-40c8-41c5-b1e7-4d34266ac50b
    async def test_locked_after_post(self) -> None:
        """Тест-кейс: Смена после проведения.

        Ожидается блокировка смены ФФ без изменения распределения.
        """
        # Given
        posted = await self.posted()
        self.assertFalse(posted["can_select_fulfillment"])
        # When
        await self.rejected(self.choose("B", "NEW-11"), "fbo_fulfillment_locked")
        # Then
        self.assertEqual(await self.movement(), posted)

    # Тест-кейс: Архивная непроведённая поставка.
    # allureid: 5568bce2-d30e-4b73-9aa4-f7377b0caffd
    async def test_archive(self) -> None:
        """Тест-кейс: Архивная непроведённая поставка.

        Ожидается запрет выбора по истечении 90 дней.
        """
        # Given
        await self.seed(days_old=91)
        initial = await self.movement()
        self.assertTrue(initial["supply"]["archived"])
        self.assertFalse(initial["can_select_fulfillment"])
        # When
        await self.rejected(self.choose(), STATUS)
        # Then
        self.pair(await self.movement(), "", "")

    # Тест-кейс: Недоступная поставка.
    # allureid: 53c1c312-a4e4-4e36-8108-79a2b90f0511
    async def test_unavailable(self) -> None:
        """Тест-кейс: Недоступная поставка.

        Ожидается блокировка исправления номера при недоступности поставки.
        """
        # Given
        await self.seed(selected=True)
        await self.snapshot(unavailable=True)
        initial = await self.movement()
        self.assertTrue(initial["supply"]["unavailable"])
        self.assertFalse(initial["can_select_fulfillment"])
        # When
        await self.rejected(self.choose(number="NEW-11"), STATUS)
        # Then
        self.pair(await self.movement())

    # Тест-кейс: Неподтверждённый состав вне DATA_FILLING.
    # allureid: 4843e08d-f318-42d1-a154-feda8a290553
    async def test_unconfirmed_ozon_ready(self) -> None:
        """Тест-кейс: Неподтверждённый состав вне DATA_FILLING.

        Ожидается запрет выбора при неподтверждённом составе после этапа заполнения.
        """
        # Given
        await self.seed("OZON", confirmed=False)
        self.assertFalse((await self.movement())["can_select_fulfillment"])
        # When
        await self.rejected(self.choose(), STATUS)
        # Then
        row = await self.movement()
        self.pair(row, "", "")
        self.assertFalse(row["stock_checked"])
        self.assertFalse(row["can_post"])

    # Тест-кейс: Источник только для поступлений.
    # allureid: ab855ad0-9fb5-4c8d-beae-5c2c0784276a
    async def test_inbound_only(self) -> None:
        """Тест-кейс: Источник только для поступлений.

        Ожидается исключение из списка и запрет выбора ФФ только для поступлений.
        """
        # Given
        await self.seed(selected=True)
        self.assertCountEqual((await self.report())["fulfillments"], ["A", "B"])
        # When
        await self.rejected(self.choose("АВИТО", "NEW-11"), "stock_fulfillment_inbound_only")
        # Then
        self.pair(await self.movement())

    # Тест-кейс: ФФ вне справочника.
    # allureid: 11228073-063c-4941-ade5-0ee62a4be651
    async def test_unknown_fulfillment(self) -> None:
        """Тест-кейс: ФФ вне справочника.

        Ожидается отказ без перезаписи прежней пары.
        """
        # Given
        await self.seed(selected=True)
        self.assertNotIn("UNKNOWN-FF", (await self.report())["fulfillments"])
        self.assertTrue((await self.movement())["can_select_fulfillment"])
        # When
        await self.rejected(self.choose("UNKNOWN-FF", "NEW-11"), "fbo_invalid_fulfillment")
        # Then
        self.pair(await self.movement())

    # Тест-кейс: Сессия отсутствует.
    # allureid: 5c886861-47a4-4539-93fb-1cc9ab2473fd
    async def test_anonymous(self) -> None:
        """Тест-кейс: Сессия отсутствует.

        Ожидается отказ в чтении и записи без раскрытия данных.
        """
        # Given
        await self.seed(selected=True)
        before = await self.state(MOVEMENTS, REQUESTS, *WAREHOUSE)
        anonymous = await self.new_client(self.app, token="")
        # When
        read = await anonymous.get(RIMILI)
        write = await self.choose("B", "NEW-11", client=anonymous)
        # Then
        for response in (read, write):
            self.assertEqual(response.status_code, 401)
            self.assertFalse(response.json()["ok"])
            self.assertNotIn("movement", response.text)
            self.assertNotIn("fulfillment", response.text)
            self.assertNotIn(NUMBER, response.text)
        self.pair(await self.movement())
        self.assertEqual(await self.state(MOVEMENTS, REQUESTS, *WAREHOUSE), before)

    # Тест-кейс: Утрата права доступа.
    # allureid: 29c9fa1e-052e-48af-bb03-fdac14740969
    async def test_access_before_replay(self) -> None:
        """Тест-кейс: Утрата права доступа.

        Ожидается проверка доступа до чтения результата предыдущей операции.
        """
        # Given
        await self.seed()
        other = await self.new_client(self.app, "other")
        initial = await self.confirmed(await self.choose(key=KEY), client=other)
        before = await self.state(MOVEMENTS, REQUESTS, *WAREHOUSE)
        # When
        with patch(
            "app.web.routers.fbo_stock.has_store_marketplace", side_effect=lambda user, **kwargs: user.id != 1
        ):
            read = await self.client.get(RIMILI)
            replay = await self.choose(key=KEY)
            control = await self.movement(client=other)
        # Then
        for response in (read, replay):
            self.assertEqual(response.status_code, 403)
            self.assertNotIn(NUMBER, response.text)
            self.assertNotIn("S1", response.text)
        self.assertEqual(control, initial)
        self.assertEqual(await self.state(MOVEMENTS, REQUESTS, *WAREHOUSE), before)

    # Тест-кейс: Запрос без ключа.
    # allureid: f7d6dd05-a4b6-4f68-8de0-8fd9685a3cdd
    async def test_missing_key(self) -> None:
        """Тест-кейс: Запрос без ключа.

        Ожидается отказ и отсутствие новой записи в журнале.
        """
        # Given
        await self.seed()
        self.assertTrue((await self.movement())["can_select_fulfillment"])
        # When
        await self.rejected(self.choose(key=None), "fbo_invalid_request")
        # Then
        self.pair(await self.movement(), "", "")
        self.assertEqual(await self.state(REQUESTS), [[]])

    # Тест-кейс: Изоляция данных и ключей.
    # allureid: 8c339204-f46f-494f-a676-4d8913d63104
    async def test_isolation(self) -> None:
        """Тест-кейс: Изоляция данных и ключей.

        Ожидается независимость магазинов и пользователей, конфликт ключа при смене площадки.
        """
        # Given
        await self.seed("OZON")
        await self.seed(store="tris")
        await self.seed()
        before = await self.warehouse()
        other = await self.new_client(self.app, "other")
        # When
        first = await self.confirmed(await self.choose(key=KEY))
        self.pair(await self.movement(store="tris"), "", "")
        self.pair(await self.movement(mp="OZON"), "", "")
        second = await self.confirmed(
            await self.choose("B", "TR-02", store="tris", key=KEY), "B", "TR-02", store="tris"
        )
        self.assertEqual(await self.movement(), first)
        self.pair(await self.movement(mp="OZON"), "", "")
        third = await self.confirmed(await self.choose("B", "U2-03", client=other, key=KEY), "B", "U2-03")
        await self.rejected(self.choose(mp="OZON", key=KEY), "fbo_request_conflict")
        # Then
        self.assertEqual(await self.movement(), third)
        self.assertEqual(await self.movement(store="tris"), second)
        self.pair(await self.movement(mp="OZON"), "", "")
        requests = (await self.state(REQUESTS))[0]
        self.assertCountEqual(
            [(r.store_slug, r.user_id, r.request_key) for r in requests],
            [("rimili", 1, KEY), ("tris", 1, KEY), ("rimili", 2, KEY)],
        )
        self.assertEqual(await self.warehouse(), before)

    # Тест-кейс: Повтор старого выбора.
    # allureid: b468c8ee-d94e-42c5-8522-ce3063b520b0
    async def test_legacy_replay_choice(self) -> None:
        """Тест-кейс: Повтор старого выбора.

        Ожидается возврат прежнего результата до новой валидации, без перезаписи свежей пары.
        """
        # Given
        await self.legacy("A", replay=True)
        before = await self.warehouse()
        old = await self.saved_response()
        current = await self.confirmed(await self.choose("B", "NEW-02"), "B", "NEW-02")
        saved = await self.state(MOVEMENTS, REQUESTS)
        # When
        response = await self.choose("A", OMITTED, key=KEY)
        # Then
        self.assertEqual(self.success(response), old)
        self.pair(old, "A", "")
        self.assertEqual(await self.movement(), current)
        self.assertEqual(await self.state(MOVEMENTS, REQUESTS), saved)
        self.assertEqual(await self.warehouse(), before)

    # Тест-кейс: Повтор старой очистки.
    # allureid: caa3f191-7066-4dc8-a1d3-8524fd78cbaf
    async def test_legacy_replay_clear(self) -> None:
        """Тест-кейс: Повтор старой очистки.

        Ожидается возврат прежнего результата до новой валидации, без перезаписи свежей пары.
        """
        # Given
        await self.legacy("", replay=True)
        before = await self.warehouse()
        old = await self.saved_response()
        current = await self.confirmed(await self.choose("B", "NEW-02"), "B", "NEW-02")
        saved = await self.state(MOVEMENTS, REQUESTS)
        # When
        response = await self.choose("", "", key=KEY)
        # Then
        self.assertEqual(self.success(response), old)
        self.pair(old, "", "")
        self.assertEqual(await self.movement(), current)
        self.assertEqual(await self.state(MOVEMENTS, REQUESTS), saved)
        self.assertEqual(await self.warehouse(), before)

    # Тест-кейс: Повтор после потери ответа.
    # allureid: 98ccdb56-00e3-4c88-aad4-6e2047754a90
    async def test_replay_trimmed_number(self) -> None:
        """Тест-кейс: Повтор после потери ответа.

        Ожидается воспроизведение потерянного ответа по нормализованному номеру.
        """
        # Given
        await self.seed()
        before = await self.warehouse()
        await self.choose(number=f" {NUMBER} ", key=KEY)
        initial = await self.movement()
        self.pair(initial)
        self.assertEqual(await self.saved_response(), initial)
        current = await self.confirmed(await self.choose("B", "NEW-02"), "B", "NEW-02")
        # When
        response = await self.choose(key=KEY)
        # Then
        self.assertEqual(self.success(response), initial)
        self.assertEqual(await self.movement(), current)
        self.assertEqual(len((await self.state(REQUESTS))[0]), 2)
        self.assertEqual(await self.warehouse(), before)

    # Тест-кейс: Конфликт номера.
    # allureid: 69186c91-d6e9-43dd-89df-a0e61876176b
    async def test_conflicting_number(self) -> None:
        """Тест-кейс: Конфликт номера.

        Ожидается конфликт при том же ключе и другом номере без потери первого ответа.
        """
        # Given
        await self.seed()
        before = await self.warehouse()
        initial = await self.confirmed(await self.choose(key=KEY))
        # When
        await self.rejected(self.choose(number="001-А/8", key=KEY), "fbo_request_conflict")
        # Then
        self.assertEqual(await self.confirmed(await self.choose(key=KEY)), initial)
        self.assertEqual(await self.saved_response(), initial)
        self.assertEqual(len((await self.state(REQUESTS))[0]), 1)
        self.assertEqual(await self.warehouse(), before)

    # Тест-кейс: Конкурентный повтор.
    # allureid: edbee8e0-2782-489d-842d-0ed1217f12ae
    async def test_concurrent_replay(self) -> None:
        """Тест-кейс: Конкурентный повтор.

        Ожидается один зафиксированный результат при двух одновременных запросах.
        """
        # Given
        await self.seed()
        before = await self.warehouse()
        second = await self.new_client(application(self.new_database()))
        reader = await self.new_client(application(self.new_database()))
        barrier = asyncio.Barrier(2)
        transaction = FboStockRepository.transaction

        @asynccontextmanager
        async def simultaneous(repository, target):
            await barrier.wait()
            async with transaction(repository, target) as unit:
                yield unit

        # When
        with patch.object(FboStockRepository, "transaction", simultaneous):
            async with asyncio.timeout(15):
                first, other = await asyncio.gather(self.choose(key=KEY), self.choose(client=second, key=KEY))
        # Then
        row = await self.confirmed(first, client=reader)
        self.assertEqual(self.success(other), row)
        self.assertEqual(await self.saved_response(), row)
        self.assertEqual(len((await self.state(REQUESTS))[0]), 1)
        self.assertEqual(await self.warehouse(), before)

    # Тест-кейс: Сбой до фиксации.
    # allureid: cf67c7c0-29ac-4a80-8381-2cd545128bb5
    async def test_rollback_and_retry(self) -> None:
        """Тест-кейс: Сбой до фиксации.

        Ожидается полный откат с освобождением ключа и успешным повтором.
        """
        # Given
        await self.seed(selected=True)
        initial = await self.movement()
        self.pair(initial)
        before = await self.state(MOVEMENTS, REQUESTS, *WAREHOUSE)
        warehouse = await self.warehouse()
        reader = await self.new_client(application(self.new_database()))
        # When
        with patch.object(FboStockUnitOfWork, "finish", side_effect=RuntimeError("test rollback")):
            with self.assertRaisesRegex(RuntimeError, "test rollback"):
                await self.choose("B", "NEW-02", key=KEY)
        # Then
        self.assertEqual(await self.movement(client=reader), initial)
        self.assertEqual(await self.state(MOVEMENTS, REQUESTS, *WAREHOUSE), before)
        retry = await self.confirmed(await self.choose("B", "NEW-02", key=KEY), "B", "NEW-02", client=reader)
        self.assertEqual(await self.saved_response(), retry)
        self.assertEqual(await self.warehouse(), warehouse)

    # Тест-кейс: Привязка на тот же ФФ.
    # allureid: bf5e6a6d-3205-4ad1-81ad-7006a134ffb1
    async def test_link_same_source(self) -> None:
        """Тест-кейс: Привязка на тот же ФФ.

        Ожидается сохранение прежнего номера на том же ФФ без нового списания.
        """
        # Given
        before = await self.batches((101, "A", 2), (102, "A", 3))
        # When
        response = await self.command("link", batch_ids=[101, 102], wms_request_number="OTHER-77")
        # Then
        await self.linked(response, before, [101, 102], {"A": 5}, "A", NUMBER)

    # Тест-кейс: Привязка на другой ФФ.
    # allureid: 8a4d7aaa-4478-4803-856d-3d8cbf76f66c
    async def test_link_new_source(self) -> None:
        """Тест-кейс: Привязка на другой ФФ.

        Ожидается очистка номера без повторного списания.
        """
        # Given
        before = await self.batches((103, "B", 5))
        # When
        response = await self.command("link", batch_ids=[103])
        # Then
        await self.linked(response, before, [103], {"B": 5}, "B", "")

    # Тест-кейс: Привязка нескольких ФФ.
    # allureid: 519771de-6626-47e4-99c1-4626284d6e2f
    async def test_link_mixed_sources(self) -> None:
        """Тест-кейс: Привязка нескольких ФФ.

        Ожидается очистка номера без повторного списания.
        """
        # Given
        before = await self.batches((104, "A", 2), (105, "B", 3))
        # When
        response = await self.command("link", batch_ids=[104, 105])
        # Then
        await self.linked(response, before, [104, 105], {"A": 2, "B": 3}, "", "")

    # Тест-кейс: Некорректная привязка.
    # allureid: 8d86bc03-dfd7-4a82-a2a7-890f5f22f9d2
    async def test_partial_link(self) -> None:
        """Тест-кейс: Некорректная привязка.

        Ожидается отказ привязке неполного состава без изменения пары.
        """
        # Given
        await self.batches((106, "A", 2), (107, "A", 3))
        # When
        await self.rejected(self.command("link", batch_ids=[107]), "fbo_invalid_link")
        # Then
        row = await self.movement()
        self.pair(row)
        self.assertEqual(row["allocations"], [])
        self.assertFalse(row["posted_at"])

    # Тест-кейс: Ручной возврат WB.
    # allureid: 59c9ce81-0ec5-45c6-9857-55c677fa0cbf
    async def test_manual_return(self) -> None:
        """Тест-кейс: Ручной возврат WB.

        Ожидается возврат только непринятого остатка с исходной парой.
        """
        # Given
        await self.posted()
        await self.snapshot(status="4", accepted=2)
        await self.snapshot(status="deleted", stage="cancelled", accepted=2)
        initial = await self.movement()
        self.pair(initial)
        self.assertEqual(initial["issue"], "cancelled_review")
        self.assertEqual(initial["remaining_quantity"], 3)
        await self.assert_stock(3, dispatches=(5,))
        # When
        response = await self.command("return", wms_request_number="OTHER-77")
        # Then
        await self.confirmed(response)
        await self.returned()

    # Тест-кейс: Автоматический возврат Ozon.
    # allureid: 78813c1e-abbb-4325-9b1a-4cce516edc59
    async def test_automatic_return(self) -> None:
        """Тест-кейс: Автоматический возврат Ozon.

        Ожидается однократный возврат остатка на исходный ФФ с сохранением номера.
        """
        # Given
        await self.posted("OZON")
        await self.snapshot(accepted=2)
        initial = await self.movement()
        self.pair(initial)
        self.assertEqual(initial["remaining_quantity"], 3)
        await self.assert_stock(3, dispatches=(5,))
        # When
        await self.snapshot(status="CANCELLED", stage="cancelled", accepted=2)
        # Then
        await self.returned()
        await self.sync()
        await self.returned()
