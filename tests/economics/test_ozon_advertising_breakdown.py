import asyncio
import json
import unittest
from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from sqlalchemy import event, select

from app.core.constants import (
    OZON_ADVERTISING as API,
)
from app.core.constants import (
    AdvertisingDailyLoadState as Load,
)
from app.core.constants import (
    AdvertisingError,
    AdvertisingState,
    HTTPMethod,
)
from app.core.constants import (
    AdvertisingKind as Kind,
)
from app.core.constants import (
    AdvertisingSource as Source,
)
from app.dto.ozon_advertising import (
    AdvertisingFact,
    AdvertisingPeriod,
    AdvertisingSourceStatus,
    PerformanceReportRequest,
)
from app.economics import ozon_advertising_breakdown as breakdown
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.orm import OrmBase
from app.infrastructure.ozon_advertising_orm import OzonAdvertisingFactRecord
from app.infrastructure.ozon_article_daily_repository import exceptions, loads, open_article_repository
from app.jobs.locks import SyncJobBusyError
from app.ozon.advertising_article_days import ARTICLE_SOURCES, article_days, kopecks
from app.ozon.advertising_normalizer import kind_source, refresh_slot
from app.ozon.async_performance import request_key
from tests.economics.ozon_advertising_fixture import (
    DAY,
    NOW,
    PREVIOUS,
    AdvertisingFixture,
    D,
    T,
    candidate,
    index,
    snapshot,
)
from tests.economics.ozon_margin_fixture import result

YESTERDAY = T - timedelta(days=1)
CPC = Source.CPC
ALL = Source.ALL_PRODUCTS
SELECTED = Source.SELECTED
PAIR = AdvertisingPeriod(start=PREVIOUS, end=D)
FACTS = table_for(OzonAdvertisingFactRecord)


def seller(*articles, sku="9001"):
    return httpx.Response(200, json={"items": [{"offer_id": a, "sources": [{"sku": sku}]} for a in articles]})


def amounts(facts, kind=Kind.CPC):
    return tuple(
        sum(kopecks(row.amount) for row in facts if row.kind == kind and row.article == article)
        for article in ("A", "B", None)
    )


def closed_request(period=DAY, slot=None, *, source=ALL):
    return PerformanceReportRequest(
        method=HTTPMethod.GET if source == ALL else HTTPMethod.POST,
        path=API.all_products_path if source == ALL else API.selected_path,
        period=period,
        refresh_slot=slot,
    )


@contextmanager
def reject_write(database, table):
    attempted = []

    def fail(conn, cursor, statement, parameters, context, many):
        if (
            context.isinsert or context.isupdate or context.isdelete
        ) and context.compiled.statement.table.name == table.name:
            attempted.append(True)
            raise RuntimeError("interrupted")

    engine = database.engine.sync_engine
    event.listen(engine, "before_cursor_execute", fail)
    try:
        yield attempted
    finally:
        event.remove(engine, "before_cursor_execute", fail)


class AdvertisingReconciliationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        asyncio.get_running_loop().set_debug(False)
        tmp = Path(self.enterContext(TemporaryDirectory()))
        self.db = AsyncDatabase(path=tmp / "main.db", url="")
        self.addAsyncCleanup(self.db.close)
        tables = [
            t
            for t in OrmBase.metadata.tables.values()
            if t.name.startswith(("ozon_advertising_", "ozon_economics_store_revisions"))
        ]
        async with self.db.transaction(write=True) as conn:
            await conn.run_sync(OrmBase.metadata.create_all, tables=tables)
        self.daily = await self.enterAsyncContext(open_article_repository(tmp / "days.db"))
        self.fx = AdvertisingFixture(self.db, self.daily)
        self.store = self.fx.store

    async def details(self, source=CPC, day=D):
        async with self.db.transaction() as conn:
            payloads = await conn.scalars(
                select(FACTS.c.payload)
                .filter_by(store_slug=self.store, source=source, day=day.isoformat())
                .order_by(FACTS.c.position)
            )
            return tuple(AdvertisingFact.model_validate_json(payload) for payload in payloads)

    async def daily_amounts(self, source=CPC, day=D):
        data = await self.daily.read(self.store, AdvertisingPeriod(start=day, end=day))
        coverage = next(item for item in data.coverage if item.source == source)
        rows = {r.article: r.spend_kopecks for r in data.rows if r.source == source}
        async with self.daily.database.transaction() as conn:
            remaining = await conn.scalars(
                select(exceptions.c.amount_kopecks).filter_by(
                    store_slug=self.store, day=day, source=source, article=None
                )
            )
            self.assertEqual(sum(remaining), coverage.unallocated_kopecks)
        return rows.get("A", 0), rows.get("B", 0), coverage.unallocated_kopecks

    async def assert_amounts(self, expected, kind=Kind.CPC, day=D):
        source = kind_source(kind)
        selected = (await self.fx.read(source, day)).snapshot
        self.assertEqual(amounts(selected.facts, kind), expected)
        self.assertEqual(amounts(await self.details(source, day), kind), expected)
        if source in ARTICLE_SOURCES:
            self.assertEqual(await self.daily_amounts(source, day), expected)

    async def assert_profit(self, a="4487.18", b="5452.88", *, partial=False):
        statuses = await self.fx.statuses()
        for article, expected in (("A", a), ("B", b)):
            value = result(article, store=self.store, statuses=statuses)
            self.assertEqual(value.profit, Decimal(expected))
            self.assertFalse(value.missing)
            self.assertEqual("advertising_partial" in value.issues, partial)

    async def assert_transfer(self, kind, before, previous, cents):
        await self.assert_amounts((cents + 5994, 0, 0), kind)
        source = kind_source(kind)
        new = (await self.fx.read(source)).snapshot
        self.assertEqual(new.synced_at, before.synced_at)
        self.assertEqual(new.facts[:-1], before.facts[:-1])
        self.assertEqual(await self.fx.read(source, PREVIOUS), previous)
        self.assertEqual(await self.fx.cursor(), T)
        self.assertEqual(self.fx.performance, [])
        self.assertEqual(self.fx.lookups, [])
        await self.assert_profit()

    async def vendor_report(self, *codes, bought="9001", period=DAY, cached=DAY, slot=None):
        self.fx.catalog.return_value = index(("1001", "A"), ("9002", "B"))
        spend = "29.97" if len(codes) == 2 else "59.94"
        extra = tuple(
            candidate(Kind.CPO_ALL, spend, purchased_sku=bought, order_id=str(i)) for i in range(len(codes))
        )
        await self.fx.seed(*extra, skip=((D, ALL), (PREVIOUS, ALL)) if period == PAIR else ((D, ALL),))
        data = snapshot(ALL, extra=extra)
        if period == PAIR:
            data = data.model_copy(
                update={"period": PAIR, "facts": (*snapshot(ALL, PREVIOUS).facts, *data.facts)}
            )
        await self.fx.save(data)
        request = closed_request(cached, slot)
        payload = {
            "rows": [
                {
                    "date": D.isoformat(),
                    "adv_sku": "9001",
                    "sku": bought,
                    "order_id": str(i),
                    "adv_money_spent": spend,
                    "vendor_code": code,
                }
                for i, code in enumerate(codes)
            ]
        }
        await self.fx.reports.save_response(
            self.store, request_key(request), request, json.dumps(payload).encode()
        )
        return data

    async def late_error(self, source):
        data = (await self.fx.read(source)).snapshot
        await self.fx.reports.fail(
            AdvertisingSourceStatus(
                store_slug=self.store,
                source=source,
                period=DAY,
                state=AdvertisingState.ERROR,
                error=AdvertisingError.DAILY_LIMIT,
                attempted_at=NOW - timedelta(minutes=5),
            )
        )
        return data

    async def pending_selected(self):
        await self.fx.seed(candidate(Kind.CPO_SELECTED))
        await self.late_error(SELECTED)
        self.fx.catalog.return_value = index(("1001", "A"))
        self.fx.seller = seller("A")
        rows = [
            {
                "advSku": sku,
                "sku": sku,
                "date": D.isoformat(),
                "orderId": str(i),
                "ordersSource": label,
                "moneySpent": amount,
            }
            for i, (sku, label, amount) in enumerate(
                (
                    ("1001", API.selected_source, "700"),
                    ("1001", API.combo_source, "52.88"),
                    ("9001", API.selected_source, "59.94"),
                )
            )
        ]
        self.fx.responses = {
            API.token_path: {"access_token": "fixture", "expires_in": 900},
            API.campaigns_path: {"list": []},
            API.selected_path: {"UUID": "new"},
            API.status_path.format(uuid="old"): {"state": "OK"},
            API.status_path.format(uuid="new"): {"state": "OK"},
            API.download_path: {"rows": rows},
        }
        return request_key(closed_request(source=SELECTED))

    async def interrupted(self):
        try:
            ok = await self.fx.sync()
        except RuntimeError as err:
            self.assertEqual(str(err), "interrupted")
        else:
            self.assertFalse(ok)

    async def traffic(self):
        data = await self.daily.read(self.store, DAY, "A")
        row = next(item for item in data.rows if item.source == CPC)
        return row.impressions, row.clicks, row.spend_kopecks

    # Тест-кейс: Закрытый день и cpc.
    # allureid: c0151532-c627-4c8e-8c03-c846c888e412
    async def test_closed_cpc(self):
        """Тест-кейс: Закрытый день и cpc.
        Ожидается расход 1 259,94 ₽ по виду у A и прибыль 4 487,18 ₽ без удвоения.
        """
        # Given
        kind = Kind.CPC
        await self.fx.seed(candidate(kind))
        source = kind_source(kind)
        before = (await self.fx.read(source)).snapshot
        previous = await self.fx.read(source, PREVIOUS)
        self.assertEqual(amounts(before.facts, kind), (120000, 0, 5994))
        # When
        await self.fx.sync()
        first = await self.fx.read(source)
        await self.fx.sync()
        # Then
        self.assertEqual(await self.fx.read(source), first)
        await self.assert_transfer(kind, before, previous, 120000)

    # Тест-кейс: Закрытый день и cpo_selected.
    # allureid: 9b4a3973-4040-41be-b878-d4bbe312dac4
    async def test_closed_cpo_selected(self):
        """Тест-кейс: Закрытый день и cpo_selected.
        Ожидается расход 759,94 ₽ по виду у A и прибыль 4 487,18 ₽ без удвоения.
        """
        # Given
        kind = Kind.CPO_SELECTED
        await self.fx.seed(candidate(kind))
        source = kind_source(kind)
        before = (await self.fx.read(source)).snapshot
        previous = await self.fx.read(source, PREVIOUS)
        self.assertEqual(amounts(before.facts, kind), (70000, 0, 5994))
        # When
        await self.fx.sync()
        first = await self.fx.read(source)
        await self.fx.sync()
        # Then
        self.assertEqual(await self.fx.read(source), first)
        await self.assert_transfer(kind, before, previous, 70000)

    # Тест-кейс: Закрытый день и cpo_combo.
    # allureid: 6c758166-ac2b-436a-b4ae-8bd5ec1100f2
    async def test_closed_cpo_combo(self):
        """Тест-кейс: Закрытый день и cpo_combo.
        Ожидается расход 112,82 ₽ по виду у A и прибыль 4 487,18 ₽ без удвоения.
        """
        # Given
        kind = Kind.CPO_COMBO
        await self.fx.seed(candidate(kind))
        source = kind_source(kind)
        before = (await self.fx.read(source)).snapshot
        previous = await self.fx.read(source, PREVIOUS)
        self.assertEqual(amounts(before.facts, kind), (5288, 0, 5994))
        # When
        await self.fx.sync()
        first = await self.fx.read(source)
        await self.fx.sync()
        # Then
        self.assertEqual(await self.fx.read(source), first)
        await self.assert_transfer(kind, before, previous, 5288)

    # Тест-кейс: Закрытый день и cpo_all.
    # allureid: 2448c7c6-6da7-46ad-8aa6-0412c5b84e68
    async def test_closed_cpo_all(self):
        """Тест-кейс: Закрытый день и cpo_all.
        Ожидается расход 1 059,94 ₽ по виду у A и прибыль 4 487,18 ₽ без удвоения.
        """
        # Given
        kind = Kind.CPO_ALL
        await self.fx.seed(candidate(kind))
        source = kind_source(kind)
        before = (await self.fx.read(source)).snapshot
        previous = await self.fx.read(source, PREVIOUS)
        self.assertEqual(amounts(before.facts, kind), (100000, 0, 5994))
        # When
        await self.fx.sync()
        first = await self.fx.read(source)
        await self.fx.sync()
        # Then
        self.assertEqual(await self.fx.read(source), first)
        await self.assert_transfer(kind, before, previous, 100000)

    # Тест-кейс: Один запрос Seller на SKU.
    # allureid: aa4fff63-9ef4-40e2-bb20-e59207fb2340
    async def test_seller_once_per_store_run(self):
        """Тест-кейс: Один запрос Seller на SKU.
        Ожидается один запрос на SKU за запуск и перенос обеих сумм.
        """
        # Given
        await self.fx.seed(
            candidate(), candidate(Kind.CPO_SELECTED, "12.34", day=PREVIOUS, purchased_sku="9002")
        )
        self.fx.catalog.return_value = index(("1001", "A"))
        self.fx.seller = seller("A")
        # When
        await self.fx.sync()
        # Then
        self.assertEqual(self.fx.lookups, [["9001"]])
        await self.assert_amounts((125994, 0, 0))
        await self.assert_amounts((71234, 0, 0), Kind.CPO_SELECTED, PREVIOUS)

    # Тест-кейс: Одинаковый SKU разных магазинов.
    # allureid: 7677999a-6487-4d0b-b182-79eccc1a569b
    async def test_independent_stores(self):
        """Тест-кейс: Одинаковый SKU разных магазинов.
        Ожидается сопоставление SKU с разными артикулами по магазинам.
        """
        # Given
        other = AdvertisingFixture(self.db, self.daily, store="z")
        await self.fx.seed()
        await other.seed(candidate(amount="312"))
        for fixture, article in ((self.fx, "A"), (other, "B")):
            fixture.catalog.return_value = index(("1001", "A"))
            fixture.seller = seller(article)
        # When
        with self.fx.environment():
            await asyncio.gather(self.fx.run(), other.run())
        # Then
        await self.assert_amounts((125994, 0, 0))
        self.assertEqual(amounts((await other.read()).snapshot.facts), (120000, 31200, 0))
        self.assertEqual(other.lookups, self.fx.lookups)
        self.assertEqual(self.fx.lookups, [["9001"]])
        self.assertEqual(
            result("B", store=other.store, statuses=await other.statuses()).profit, Decimal("5140.88")
        )

    # Тест-кейс: Рекламируемый и купленный SKU различаются.
    # allureid: e152c9ac-521e-4a7d-be5c-511ea072bcad
    async def test_advertised_not_purchased_sku(self):
        """Тест-кейс: Рекламируемый и купленный SKU различаются.
        Ожидается списание 59,94 ₽ с рекламируемого товара A.
        """
        # Given
        await self.fx.seed(candidate(Kind.CPO_SELECTED, purchased_sku="9002", order_id="123"))
        # When
        await self.fx.sync()
        # Then
        await self.assert_amounts((75994, 0, 0), Kind.CPO_SELECTED)
        row = (await self.details(SELECTED))[-1]
        self.assertEqual(
            (row.order_id, row.advertised_sku, row.purchased_sku, row.article), ("123", "9001", "9002", "A")
        )
        await self.assert_profit()

    # Тест-кейс: Резервная привязка всех товаров.
    # allureid: 4b99225e-ee26-4180-9771-ebbb22d247ab
    async def test_vendor_code_original_window(self):
        """Тест-кейс: Резервная привязка всех товаров.
        Ожидается перенос 59,94 ₽ на A в обоих хранилищах по точному ответу.
        """
        # Given
        before = await self.vendor_report("A", period=PAIR, cached=PAIR)
        previous = await self.fx.read(ALL, PREVIOUS)
        # When
        await self.fx.sync()
        # Then
        await self.assert_amounts((105994, 0, 0), Kind.CPO_ALL)
        new = (await self.fx.read(ALL)).snapshot
        self.assertEqual((new.period, new.synced_at), (PAIR, before.synced_at))
        self.assertEqual(await self.fx.read(ALL, PREVIOUS), previous)
        self.assertEqual(self.fx.performance, [])
        await self.assert_profit()

    # Тест-кейс: Конфликт кодов продавца.
    # allureid: 2f563184-84c1-4ff1-b2b2-4799b84fd3a0
    async def test_conflicting_vendor_codes(self):
        """Тест-кейс: Конфликт кодов продавца.
        Ожидается сохранение 59,94 ₽ без артикула при конфликте кодов.
        """
        # Given
        before = await self.vendor_report("A", "B")
        # When
        await self.fx.sync()
        # Then
        await self.assert_amounts((100000, 0, 5994), Kind.CPO_ALL)
        self.assertEqual((await self.fx.read(ALL)).snapshot.synced_at, before.synced_at)
        self.assertEqual(self.fx.lookups, [["9001"]])

    # Тест-кейс: Чужой код купленного SKU.
    # allureid: 2f0155f3-67e4-4488-b64e-08e38335ac60
    async def test_foreign_purchased_sku(self):
        """Тест-кейс: Чужой код купленного SKU.
        Ожидается сохранение 59,94 ₽ без артикула при несовпадении SKU.
        """
        # Given
        before = await self.vendor_report("B", bought="9002")
        # When
        await self.fx.sync()
        # Then
        await self.assert_amounts((100000, 0, 5994), Kind.CPO_ALL)
        self.assertEqual((await self.fx.read(ALL)).snapshot.synced_at, before.synced_at)
        self.assertEqual(self.fx.lookups, [["9001"]])

    # Тест-кейс: Чужой период ответа.
    # allureid: 74ac738a-3173-493b-a269-dad509998168
    async def test_foreign_period(self):
        """Тест-кейс: Чужой период ответа.
        Ожидается отказ от привязки по ответу за другой период.
        """
        # Given
        before = await self.vendor_report("A", period=PAIR)
        # When
        await self.fx.sync()
        # Then
        await self.assert_amounts((100000, 0, 5994), Kind.CPO_ALL)
        self.assertEqual((await self.fx.read(ALL)).snapshot.synced_at, before.synced_at)
        self.assertEqual(self.fx.lookups, [["9001"]])

    # Тест-кейс: Чужой интервал обновления.
    # allureid: 115daef6-1b54-4dd2-9f76-0ba27fb561ee
    async def test_foreign_slot(self):
        """Тест-кейс: Чужой интервал обновления.
        Ожидается отказ от привязки по ответу из другого интервала.
        """
        # Given
        before = await self.vendor_report("A", slot=refresh_slot(NOW.replace(hour=23, minute=30) - (T - D)))
        # When
        await self.fx.sync()
        # Then
        await self.assert_amounts((100000, 0, 5994), Kind.CPO_ALL)
        self.assertEqual((await self.fx.read(ALL)).snapshot.synced_at, before.synced_at)
        self.assertEqual(self.fx.lookups, [["9001"]])

    # Тест-кейс: Неоднозначный ответ Seller.
    # allureid: baa07669-c628-4b72-aecd-c02adbfddf73
    async def test_ambiguous_seller(self):
        """Тест-кейс: Неоднозначный ответ Seller.
        Ожидается один запрос Seller без переноса денег при двух артикулах.
        """
        # Given
        await self.fx.seed()
        self.fx.catalog.return_value = index(("1001", "A"), ("9001", "A"), ("9001", "B"))
        self.fx.seller = seller("B", "A")
        original = await self.details()
        # When
        await self.fx.sync()
        # Then
        self.assertEqual(self.fx.lookups, [["9001"]])
        self.assertEqual(await self.details(), original)
        await self.assert_amounts((120000, 0, 5994))

    # Тест-кейс: Ошибка Seller.
    # allureid: 4ed41c29-44a3-4c5e-87b9-5a5e66ff3bc4
    async def test_failed_seller(self):
        """Тест-кейс: Ошибка Seller.
        Ожидается сохранение всех сумм при ошибке Seller.
        """
        # Given
        await self.fx.seed()
        self.fx.catalog.return_value = index()
        self.fx.seller = httpx.Response(503, json={})
        original = await self.details()
        # When
        await self.fx.sync()
        # Then
        self.assertEqual(self.fx.lookups, [["9001"]])
        self.assertEqual(await self.details(), original)
        await self.assert_amounts((120000, 0, 5994))

    # Тест-кейс: Посторонний результат Seller.
    # allureid: 441f7acf-4788-48c9-8cad-a88b5de4ae08
    async def test_unrequested_sku(self):
        """Тест-кейс: Посторонний результат Seller.
        Ожидается отказ от привязки по чужому SKU.
        """
        # Given
        await self.fx.seed()
        self.fx.catalog.return_value = index(("1001", "A"))
        self.fx.seller = seller("A", sku="9003")
        original = await self.details()
        # When
        await self.fx.sync()
        # Then
        self.assertEqual(self.fx.lookups, [["9001"]])
        self.assertEqual(await self.details(), original)
        await self.assert_amounts((120000, 0, 5994))

    # Тест-кейс: Частичное уточнение.
    # allureid: 6d306ef3-397c-431d-8799-6c883e79ecfe
    async def test_partial_resolution(self):
        """Тест-кейс: Частичное уточнение.
        Ожидается привязка только 39,94 ₽ к A с остатком 20 ₽ у кабинета.
        """
        # Given
        await self.fx.seed(candidate(amount="39.94"), candidate(amount="20", sku="9003"))
        # When
        await self.fx.sync()
        await self.fx.sync()
        # Then
        await self.assert_amounts((123994, 0, 2000))
        self.assertEqual([f.advertised_sku for f in await self.details() if not f.article], ["9003"])
        await self.assert_profit("4507.18")

    # Тест-кейс: Расход и возврат с нулевой суммой.
    # allureid: 121b3144-4eb4-4d52-9ef7-d6bbe611d8f9
    async def test_zero_sum_refund(self):
        """Тест-кейс: Расход и возврат с нулевой суммой.
        Ожидается изменение прибыли A и B на −59,94 и +59,94 ₽ при общем итоге 10 000 ₽.
        """
        # Given
        await self.fx.seed(candidate(), candidate(amount="-59.94", sku="9002"))
        self.assertEqual(await self.daily_amounts(), (120000, 0, 0))
        # When
        await self.fx.sync()
        await self.fx.sync()
        # Then
        await self.assert_amounts((125994, -5994, 0))
        self.assertTrue(all(f.article for f in await self.details()))
        await self.assert_profit(b="5512.82")

    # Тест-кейс: Нет рекламируемого SKU.
    # allureid: d27bccee-b286-4f1d-8c35-a04bde662935
    async def test_missing_sku(self):
        """Тест-кейс: Нет рекламируемого SKU.
        Ожидается сохранение 59,94 ₽ у кабинета без новых запросов.
        """
        # Given
        await self.fx.seed(candidate(sku=None))
        self.fx.catalog.return_value = index()
        # When
        await self.fx.sync()
        # Then
        self.assertEqual((self.fx.performance, self.fx.lookups), ([], []))
        await self.assert_amounts((120000, 0, 5994))

    # Тест-кейс: Нет исходной детализации.
    # allureid: 668841ac-bbdf-483c-90fa-827e239be734
    async def test_aggregate_only(self):
        """Тест-кейс: Нет исходной детализации.
        Ожидается сохранение дневной суммы без выгрузки отчёта.
        """
        # Given
        await self.fx.seed(candidate(sku=None))
        await self.fx.reports.save(snapshot(CPC))
        # When
        await self.fx.sync()
        # Then
        self.assertEqual((self.fx.performance, self.fx.lookups), ([], []))
        self.assertEqual(await self.daily_amounts(), (120000, 0, 5994))

    # Тест-кейс: Показы без расхода.
    # allureid: 0b2bee00-b1f3-4648-8f06-ed2941bf8553
    async def test_impressions(self):
        """Тест-кейс: Показы без расхода.
        Ожидается перенос только 15 показов, прибыль прежняя.
        """
        # Given
        await self.fx.seed(candidate(amount=0, impressions=15, clicks=0))
        # When
        await self.fx.sync()
        await self.fx.sync()
        # Then
        self.assertEqual(await self.traffic(), (30, 2, 120000))
        self.assertEqual((await self.details())[-1].article, "A")
        await self.assert_profit("4547.12")

    # Тест-кейс: Клики при нулевой сумме.
    # allureid: 62c5b44b-130f-4bb1-97a8-c24dd64adbf9
    async def test_clicks(self):
        """Тест-кейс: Клики при нулевой сумме.
        Ожидается перенос 15 показов и 2 кликов без изменения прибыли.
        """
        # Given
        await self.fx.seed(candidate(amount=0, impressions=15, clicks=2))
        # When
        await self.fx.sync()
        await self.fx.sync()
        # Then
        self.assertEqual(await self.traffic(), (30, 4, 120000))
        self.assertEqual((await self.details())[-1].article, "A")
        await self.assert_profit("4547.12")

    # Тест-кейс: Нулевая строка без активности.
    # allureid: 12d49bee-c8e5-426e-8d29-b89749ae2888
    async def test_no_activity(self):
        """Тест-кейс: Нулевая строка без активности.
        Ожидается пропуск нулевой строки при поиске повторов.
        """
        # Given
        await self.fx.seed(candidate(amount=0, impressions=0, clicks=0))
        self.fx.catalog.return_value = index()
        # When
        await self.fx.sync()
        # Then
        self.assertEqual((self.fx.performance, self.fx.lookups), ([], []))
        await self.assert_amounts((120000, 0, 0))
        await self.assert_profit("4547.12")

    # Тест-кейс: Граница семи закрытых дней.
    # allureid: 9056102f-c96a-4494-8a53-391db2f35646
    async def test_oldest_eligible_date(self):
        """Тест-кейс: Граница семи закрытых дней.
        Ожидается уточнение T−7 без изменения T−8.
        """
        # Given
        first = T - timedelta(days=7)
        before = first - timedelta(days=1)
        await self.fx.seed(candidate(day=first))
        await self.fx.save(snapshot(CPC, before, extra=(candidate(day=before),)))
        # When
        await self.fx.sync()
        # Then
        await self.assert_amounts((5994, 0, 0), day=first)
        await self.assert_amounts((120000, 0, 5994), day=before)
        self.assertEqual(await self.fx.cursor(), T)
        self.assertEqual(self.fx.performance, [])

    # Тест-кейс: Полночь и закрытие вчерашнего дня.
    # allureid: c5cb8345-14df-4302-bc60-089434485521
    async def test_moscow_day_transition(self):
        """Тест-кейс: Полночь и закрытие вчерашнего дня.
        Ожидается закрытие вчерашнего дня с 04:30 и отдельная версия за сегодня.
        """
        # Given
        midnight = NOW.replace(hour=0, minute=0)
        last = midnight - timedelta(minutes=1)
        await self.fx.seed(candidate(day=YESTERDAY), today=False, skip=((YESTERDAY, CPC),), cursor=False)
        old = snapshot(CPC, YESTERDAY).model_copy(update={"facts": (candidate(day=YESTERDAY),)})
        await self.fx.save(
            old.model_copy(update={"finalized": False, "synced_at": last, "refresh_slot": refresh_slot(last)})
        )

        async def provide(client, store, source, period, resolver):
            day = period.start
            data = snapshot(source, day)
            extra = candidate(amount="12", day=T, sku="9003") if day == T else candidate(day=YESTERDAY)
            return await resolver.attach(
                data.model_copy(
                    update={
                        "facts": (extra,) if source == CPC else (),
                        "synced_at": breakdown.datetime.now(NOW.tzinfo),
                    }
                )
            )

        # When
        with patch.object(breakdown, "source_snapshot", side_effect=provide):
            await self.fx.sync(midnight)
            initial = await self.fx.read(CPC, YESTERDAY)
            await self.fx.sync(midnight + timedelta(hours=4, minutes=29))
            pending = await self.fx.read(CPC, YESTERDAY)
            await self.fx.sync(midnight + timedelta(hours=4, minutes=30))
        # Then
        self.assertFalse(initial.snapshot.finalized)
        self.assertEqual(initial, pending)
        closed = (await self.fx.read(CPC, YESTERDAY)).snapshot
        self.assertTrue(closed.finalized)
        self.assertIsNone(closed.refresh_slot)
        await self.assert_amounts((5994, 0, 0), day=YESTERDAY)
        await self.assert_amounts((0, 0, 1200), day=T)
        self.assertFalse((await self.fx.read(CPC, T)).snapshot.finalized)

    # Тест-кейс: Режим только сегодня.
    # allureid: c87508e3-9b45-4163-b679-bd0757ee9b2c
    async def test_today_only(self):
        """Тест-кейс: Режим только сегодня.
        Ожидается обновление только текущего интервала без изменения истории.
        """
        # Given
        await self.fx.seed(today=False)
        first = NOW.replace(hour=10, minute=0)
        requests = []

        async def provide(client, store, source, period, resolver):
            requests.append((source, period, client.refresh_slot))
            amount = "59.94" if client.refresh_slot == refresh_slot(first) else "70"
            facts = (candidate(amount=amount, day=T),) if source == CPC else ()
            return await resolver.attach(snapshot(source, T).model_copy(update={"facts": facts}))

        # When
        with patch.object(breakdown, "source_snapshot", side_effect=provide):
            await self.fx.sync(first, today_only=True)
            before = await self.daily_amounts(day=T)
            await self.fx.sync(first + timedelta(minutes=15), today_only=True)
            await self.fx.sync(first + timedelta(minutes=30), today_only=True)
        # Then
        self.assertEqual(before, (5994, 0, 0))
        self.assertEqual(await self.daily_amounts(day=T), (7000, 0, 0))
        self.assertEqual(
            [slot for source, period, slot in requests if source == CPC],
            [refresh_slot(first), refresh_slot(first + timedelta(minutes=30))],
        )
        self.assertTrue(all(period.start == period.end == T for _, period, _ in requests))
        self.assertEqual(await self.fx.cursor(), T)
        await self.assert_amounts((120000, 0, 5994))

    # Тест-кейс: Совпадение повтора и плановой загрузки.
    # allureid: 60257661-bcf5-4b5b-87ee-308eee790963
    async def test_pending_and_unmatched(self):
        """Тест-кейс: Совпадение повтора и плановой загрузки.
        Ожидается однократный перенос расходов без новой загрузки соседних дат.
        """
        # Given
        await self.fx.seed(skip=((D, CPC),))
        await self.fx.reports.save(snapshot(CPC, extra=(candidate(),)))
        self.assertEqual(await self.fx.cursor(), D)
        # When
        await self.fx.sync()
        # Then
        await self.assert_amounts((125994, 0, 0))
        self.assertEqual(self.fx.performance, [])
        self.assertGreaterEqual(await self.fx.cursor(), D)

    # Тест-кейс: Продолжение отчёта по UUID.
    # allureid: d48c3d96-3181-42bb-8944-e8cd12ef58c6
    async def test_resume_uuid(self):
        """Тест-кейс: Продолжение отчёта по UUID.
        Ожидается получение прежнего отчёта без новой генерации.
        """
        # Given
        key = await self.pending_selected()
        await self.fx.reports.record_report(self.store, key, "old", pending=True)
        # When
        await self.fx.sync()
        await self.fx.sync()
        # Then
        self.assertEqual(self.fx.performance.count(API.status_path.format(uuid="old")), 1)
        self.assertEqual(self.fx.performance.count(API.download_path), 1)
        self.assertNotIn(API.selected_path, self.fx.performance)
        self.assertFalse((await self.fx.reports.report(self.store, key)).pending)
        await self.assert_amounts((75994, 0, 0), Kind.CPO_SELECTED)

    # Тест-кейс: Ограничение генерации Performance.
    # allureid: 3a1584da-9749-4811-933b-f18c5f8b73aa
    async def test_performance_cooldown(self):
        """Тест-кейс: Ограничение генерации Performance.
        Ожидается сохранение сумм до снятия запрета, затем одна генерация.
        """
        # Given
        await self.pending_selected()
        self.fx.seller = seller()
        await self.fx.reports.block_exports(self.store, NOW + timedelta(minutes=1))
        # When
        await self.fx.sync()
        blocked = self.fx.performance.copy()
        initial = await self.details(SELECTED)
        self.fx.seller = seller("A")
        await self.fx.sync(NOW + timedelta(minutes=2))
        # Then
        self.assertNotIn(API.selected_path, blocked)
        self.assertEqual(amounts(initial, Kind.CPO_SELECTED), (70000, 0, 5994))
        self.assertEqual(self.fx.performance.count(API.selected_path), 1)
        await self.assert_amounts((75994, 0, 0), Kind.CPO_SELECTED)

    # Тест-кейс: Прерывание между хранилищами.
    # allureid: f6c08627-048d-487a-b069-0c28026cbe71
    async def test_interrupted_main(self):
        """Тест-кейс: Прерывание между хранилищами.
        Ожидается завершение записи в основную БД без повторного списания.
        """
        # Given
        await self.fx.seed()
        before = (await self.fx.read()).snapshot
        # When
        with reject_write(self.db, FACTS) as attempts:
            await self.interrupted()
        copied = await self.daily_amounts()
        original = (await self.fx.read()).snapshot
        await self.fx.sync()
        await self.fx.sync()
        # Then
        self.assertTrue(attempts)
        self.assertEqual(copied, (125994, 0, 0))
        self.assertEqual(before, original)
        self.assertEqual((await self.fx.read()).snapshot.synced_at, before.synced_at)
        await self.assert_amounts((125994, 0, 0))
        await self.assert_profit()

        for article, expected in (("B", (123994, 2000, 0)), ("A", (125994, 0, 0))):
            with self.subTest(second_article=article):
                # Given
                self.fx = AdvertisingFixture(self.db, self.daily, store=f"z-{article}")
                self.store = self.fx.store
                await self.fx.seed(candidate(amount="39.94"), candidate(amount="20", sku="9003"))
                with reject_write(self.db, FACTS) as attempts:
                    await self.interrupted()
                self.assertTrue(attempts)
                self.assertEqual(await self.daily_amounts(), (123994, 0, 2000))
                self.fx.catalog.return_value = index(("9001", "B"), ("9003", "B"))
                self.assertFalse(await self.fx.sync())
                self.assertEqual(await self.daily_amounts(), (123994, 0, 2000))
                # When
                self.fx.catalog.return_value = index(("9001", "A"), ("9003", article))
                accepted = await self.fx.sync()
                await self.fx.sync()
                # Then
                self.assertTrue(accepted)
                await self.assert_amounts(expected)

    # Тест-кейс: Отказ дневной транзакции.
    # allureid: fab672c7-8bfe-4494-ae6a-6a5133842410
    async def test_rollback_daily(self):
        """Тест-кейс: Отказ дневной транзакции.
        Ожидается откат изменений дневных сумм и исключений при сбое.
        """
        # Given
        await self.fx.seed(candidate(amount="39.94"), candidate(amount="20", sku="9003"))
        before = await self.details()
        # When
        with reject_write(self.daily.database, exceptions) as attempts:
            await self.interrupted()
        copied = await self.daily_amounts()
        original = await self.details()
        await self.fx.sync()
        # Then
        self.assertTrue(attempts)
        self.assertEqual(copied, (120000, 0, 5994))
        self.assertEqual(before, original)
        await self.assert_amounts((123994, 0, 2000))

    # Тест-кейс: Более новая версия при записи.
    # allureid: 0d6a795f-93ea-4a48-bae4-ad64f0d72c01
    async def test_newer_version_wins(self):
        """Тест-кейс: Более новая версия при записи.
        Ожидается сохранение новой версии без добавления прежних 59,94 ₽ и загрузка соседнего дня.
        """
        # Given
        await self.fx.seed(skip=((PREVIOUS, SELECTED),))
        request = closed_request(AdvertisingPeriod(start=PREVIOUS, end=PREVIOUS), source=SELECTED)
        await self.fx.reports.save_response(self.store, request_key(request), request, b'{"rows":[]}')
        initial = (await self.fx.read()).snapshot
        later = initial.synced_at + timedelta(minutes=1)
        row = initial.facts[0].model_copy(update={"advertised_sku": "9001", "amount": Decimal("70")})
        new = initial.model_copy(update={"synced_at": later, "facts": (initial.facts[0], row)})

        async def update_before_write(store):
            await self.fx.save(new)
            return index(("9001", "A"))

        # When
        self.fx.catalog.side_effect = update_before_write
        await self.fx.sync()
        adjacent = await self.fx.read(SELECTED, PREVIOUS)
        self.fx.catalog.side_effect = None
        await self.fx.sync()
        # Then
        self.assertEqual(adjacent.state, AdvertisingState.READY)
        self.assertEqual(adjacent.snapshot.facts, ())
        self.assertEqual((await self.fx.read()).snapshot, new)
        await self.assert_amounts((127000, 0, 0))
        await self.assert_profit("4477.12")

        # Given: следующая версия есть только в основной БД, день уже пройден.
        newest = initial.model_copy(update={"synced_at": later + timedelta(minutes=1)})
        await self.fx.save(newest, sidecar=False)
        self.assertEqual(await self.fx.cursor(), T)
        # When
        await self.fx.sync()
        await self.fx.sync()
        # Then
        await self.assert_amounts((125994, 0, 0))
        self.assertEqual((await self.fx.read()).snapshot.synced_at, newest.synced_at)
        await self.assert_profit()

        # Given: теперь более свежая версия есть только в дневном файле.
        await self.daily.record(self.store, CPC, D, NOW, article_days(new)[0])
        resolved = (await self.fx.read()).snapshot
        # When
        accepted = await self.daily.reconcile(newest, resolved, frozenset({D}))
        # Then
        self.assertFalse(accepted)
        self.assertEqual(await self.daily_amounts(), (127000, 0, 0))

    # Тест-кейс: Пересекающиеся окна.
    # allureid: 65842990-07b2-4101-94bd-2cbc3f29f50b
    async def test_overlapping_windows(self):
        """Тест-кейс: Пересекающиеся окна.
        Ожидается уточнение только нового окна за D без потери соседних фактов.
        """
        # Given
        following = D + timedelta(days=1)
        await self.fx.seed(skip=((D, CPC), (PREVIOUS, CPC), (following, CPC)))
        data = snapshot(CPC, extra=(candidate(),))
        old = snapshot(CPC, PREVIOUS)
        left = old.facts[0].model_copy(update={"amount": Decimal(11)})
        right = left.model_copy(update={"day": following, "amount": Decimal(22)})
        await self.fx.save(
            old.model_copy(update={"period": PAIR, "facts": (left, candidate(amount="312", sku="9003"))})
        )
        window = AdvertisingPeriod(start=D, end=following)
        await self.fx.save(data.model_copy(update={"period": window, "facts": (*data.facts, right)}))
        await self.assert_amounts((120000, 0, 5994))
        # When
        await self.fx.sync()
        # Then
        await self.assert_amounts((125994, 0, 0))
        await self.assert_amounts((1100, 0, 0), day=PREVIOUS)
        await self.assert_amounts((2200, 0, 0), day=following)
        self.assertEqual((await self.fx.read()).snapshot.period, window)
        self.assertEqual((await self.fx.read(CPC, PREVIOUS)).snapshot.period, PAIR)
        self.assertEqual(self.fx.lookups, [])
        await self.assert_profit()

        # Given: у трёх дат одного окна общий SKU, но только за D дневная версия новее.
        self.fx.catalog.return_value = index(("1001", "A"))
        self.fx.seller = seller("A")
        window = AdvertisingPeriod(start=PREVIOUS, end=following)
        pending = data.facts[-1]
        facts = (
            left,
            pending.model_copy(update={"day": PREVIOUS}),
            *data.facts,
            right,
            pending.model_copy(update={"day": following}),
        )
        stamp = NOW - timedelta(minutes=2)
        await self.fx.save(data.model_copy(update={"period": window, "synced_at": stamp, "facts": facts}))
        assigned = data.facts[0].model_copy(update={"amount": Decimal(1270)})
        newer = data.model_copy(update={"facts": (assigned,)})
        await self.daily.record(self.store, CPC, D, NOW, article_days(newer)[0])
        # When
        await self.fx.sync()
        # Then
        self.assertEqual(self.fx.lookups, [["9001"]])
        await self.assert_amounts((7094, 0, 0), day=PREVIOUS)
        await self.assert_amounts((8194, 0, 0), day=following)
        self.assertEqual((await self.fx.read()).snapshot.facts, data.facts)
        self.assertEqual(await self.details(), data.facts)
        self.assertEqual(await self.daily_amounts(), (127000, 0, 0))

    # Тест-кейс: Сохранение поздней ошибки.
    # allureid: 7ad1bd90-0fd5-426d-ad42-d12215df53a6
    async def test_late_error_kept(self):
        """Тест-кейс: Сохранение поздней ошибки.
        Ожидается сохранение последней ошибки и пометки об устаревании.
        """
        # Given
        await self.fx.seed()
        original = (await self.fx.read()).snapshot
        newer = original.model_copy(update={"synced_at": original.synced_at + timedelta(minutes=1)})
        await self.fx.save(newer, sidecar=False)
        before = await self.late_error(CPC)
        await self.daily.record(
            self.store, CPC, D, NOW - timedelta(minutes=5), error=AdvertisingError.DAILY_LIMIT
        )
        # When
        await self.fx.sync()
        after = await self.fx.read()
        # Then
        await self.assert_amounts((125994, 0, 0))
        self.assertTrue(after.stale)
        self.assertEqual(after.error, AdvertisingError.DAILY_LIMIT)
        self.assertEqual(after.snapshot.synced_at, before.synced_at)
        daily = await self.daily.read(self.store, DAY)
        coverage = next(item for item in daily.coverage if item.source == CPC)
        self.assertEqual(coverage.status, Load.ERROR)
        await self.assert_profit(partial=True)

    # Тест-кейс: Исчезновение подтверждённого артикула.
    # allureid: 9bb00e8d-b1cc-4e40-a476-57bfe3aa237f
    async def test_missing_article_review(self):
        """Тест-кейс: Исчезновение подтверждённого артикула.
        Ожидается статус needs_review и сохранение принятых сумм.
        """
        # Given
        await self.fx.seed()
        original = await self.details()
        data = snapshot(CPC)
        row = data.facts[0].model_copy(update={"article": "B", "amount": Decimal("1259.94")})
        new = article_days(data.model_copy(update={"facts": (row,)}))[0]
        proposed = data.model_copy(
            update={"synced_at": NOW - timedelta(minutes=1), "facts": (candidate(amount="1259.94"),)}
        )
        assigned = proposed.facts[0].model_copy(update={"article": "B", "allocation": row.allocation})
        resolved = proposed.model_copy(update={"facts": (assigned,)})
        # When
        reconciled = await self.daily.reconcile(proposed, resolved, frozenset({D}))
        daily = await self.daily.read(self.store, DAY)
        status = await self.daily.record(self.store, CPC, D, NOW, new)
        async with self.daily.database.transaction() as conn:
            code = await conn.scalar(
                select(loads.c.error_code).filter_by(store_slug=self.store, source=CPC, day=D)
            )
        # Then
        self.assertFalse(reconciled)
        self.assertEqual(next(item.status for item in daily.coverage if item.source == CPC), Load.REVIEW)
        self.assertEqual(status, Load.REVIEW)
        self.assertEqual(code, AdvertisingError.PREVIOUS_ARTICLE_MISSING)
        self.assertEqual(await self.details(), original)
        await self.assert_amounts((120000, 0, 5994))

    # Тест-кейс: Два одновременных запуска магазина.
    # allureid: 643b3b52-d357-49d7-9e8e-073610744480
    async def test_concurrent_runs(self):
        """Тест-кейс: Два одновременных запуска магазина.
        Ожидается перенос ровно 5 994 копеек после двух запусков.
        """
        # Given
        await self.fx.seed()
        previous = await self.fx.read(CPC, PREVIOUS)
        # When
        with self.fx.environment():
            outcomes = await asyncio.gather(self.fx.run(), self.fx.run(), return_exceptions=True)
        # Then
        self.assertIn(True, outcomes)
        self.assertTrue(all(item is True or isinstance(item, SyncJobBusyError) for item in outcomes))
        self.assertEqual(await self.fx.read(CPC, PREVIOUS), previous)
        await self.assert_amounts((125994, 0, 0))
        await self.assert_profit()
