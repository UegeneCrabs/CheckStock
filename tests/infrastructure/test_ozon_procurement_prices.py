import json
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from sqlalchemy import delete, select, update

from app.config import settings
from app.core.constants import (
    JOBS,
    OZON_PRICES,
    TIME,
    AdvertisingSource,
    OzonPriceField,
    OzonPriceSource,
    OzonStockView,
    ProcurementPriceIssue,
)
from app.dto.orders import OzonCredentials
from app.dto.ozon_advertising import AdvertisingFact, AdvertisingPeriod
from app.dto.ozon_cabinet import OzonBuyoutProduct, OzonBuyoutSnapshot, OzonCabinetValues
from app.dto.ozon_logistics import LogisticsPeriod, LogisticsSnapshot, LogisticsStoreSnapshot
from app.dto.ozon_prices import PriceChange, PriceObservation, PriceValue, PriceValues
from app.dto.ozon_storage import StoragePeriod, StorageSnapshot, StorageStoreSnapshot
from app.economics import ozon_prices
from app.infrastructure.async_commissions_repository import AsyncCommissionsRepository
from app.infrastructure.async_database import table_for
from app.infrastructure.async_http import AsyncHttp
from app.infrastructure.async_job_repository import SETTINGS
from app.infrastructure.async_logistics_repository import AsyncLogisticsRepository
from app.infrastructure.async_prices_repository import AsyncPricesRepository
from app.infrastructure.async_storage_repository import AsyncStorageRepository
from app.infrastructure.economics_coverage_orm import ozon_order_days
from app.infrastructure.orm import StockItemRecord, UnitEconomics1CSourceValueRecord
from app.infrastructure.ozon_advertising_orm import OzonAdvertisingSourceRecord
from app.infrastructure.ozon_cabinet_orm import OzonCabinetRecord
from app.infrastructure.ozon_cabinet_repository import OzonCabinetRepository
from app.infrastructure.ozon_economics_repository import OzonEconomicsRepository
from app.infrastructure.ozon_margin_repository import OzonMarginRepository
from app.infrastructure.ozon_prices_orm import OzonPriceDailyRecord
from app.infrastructure.ozon_procurement_daily import BuyoutObservation, MarginObservation
from app.infrastructure.ozon_procurement_orm import ProcurementDailyRecord
from app.jobs import async_locks, ozon
from app.jobs.async_scheduling import run_scheduled_step
from tests.infrastructure import test_ozon_procurement_repository as fixtures

Y = date(2026, 12, 17)
D = datetime(2026, 12, 18, 5, tzinfo=TIME.moscow_timezone)
STORE = "tris"
OFFER = "0005"
DAILY = table_for(OzonPriceDailyRecord)
E, F, G = OzonPriceField.SELLER, OzonPriceField.BLACK, OzonPriceField.GREEN
SELLER, PRODUCTS, CANDIDATES = OzonPriceSource.SELLER, OzonPriceSource.PRODUCTS, OzonPriceSource.CANDIDATES


def moment(hour, day=17):
    return datetime(2026, 12, day, hour, tzinfo=TIME.moscow_timezone)


def value(amount, at, *, currency="RUB", attempt=None, source=PRODUCTS):
    return PriceValue(
        amount=amount if amount != "conflict" else None,
        currency=currency,
        received_at=at,
        attempted_at=attempt or at,
        source=source,
        state="conflict" if amount == "conflict" else "missing" if amount is None else "available",
    )


def website(black, green):
    return {
        key: {"amount": amount, "currency": "RUB"}
        for key, amount in (("black_price", black), ("green_price", green))
        if amount is not None
    }


class PricesCase(fixtures.ProcurementDatabaseCase):
    async def asyncSetUp(self):
        self.enterContext(
            patch.multiple(
                fixtures,
                DAY=Y,
                RUN=D,
                OBSERVED=moment(16),
                WEEK=AdvertisingPeriod(start=date(2026, 12, 11), end=Y),
            )
        )
        await super().asyncSetUp()
        self.prices = AsyncPricesRepository(self.db)
        self.commissions = AsyncCommissionsRepository(self.db)
        self.now = moment(10)
        self.enterContext(
            patch.object(
                ozon_prices,
                "settings",
                settings.model_copy(update={"ozon_advertising_daily_path": None}),
                create=True,
            )
        )
        for module in ("app.ozon.async_prices", "app.economics.ozon_prices"):
            clock = self.enterContext(patch(module + ".datetime"))
            clock.now.side_effect = lambda zone: self.now.astimezone(zone)
        self.enterContext(patch("app.ozon.tokens.has_credentials", return_value=True))
        self.enterContext(
            patch(
                "app.ozon.tokens.get_order_credentials",
                side_effect=lambda store: OzonCredentials(client_id=store, api_key="test"),
            )
        )
        self.calls = []
        self.products = {}
        self.actions = (11,)
        self.website_override = None
        self.fail_seller = None
        self.fail_actions = None
        self.sleep = []

        async def pause(seconds):
            self.sleep.append(seconds)
            self.now += timedelta(seconds=seconds)

        client = await self.enterAsyncContext(httpx.AsyncClient(transport=httpx.MockTransport(self.emulate)))
        self.resources = SimpleNamespace(
            database=self.db,
            prices=self.prices,
            commissions=self.commissions,
            http=AsyncHttp(client, sleep=pause),
        )

    def emulate(self, request):
        path = request.url.path
        body = json.loads(request.content) if request.content else {}
        store = request.headers["Client-Id"]
        self.calls.append((store, path, body, self.now))
        if path == SELLER:
            if self.fail_seller == store:
                return httpx.Response(429, headers={"Retry-After": "3"})
            articles = body["filter"]["offer_id"]
            start = int(body["cursor"] or "0")
            page = articles[start : start + 600]
            items = []
            for offer in page:
                if (store, offer) in self.products:
                    product, seller, _, _, commission = self.products[store, offer]
                    items.append(
                        {
                            "product_id": product,
                            "offer_id": offer,
                            "price": {"price": 700, "marketing_seller_price": seller, "currency_code": "RUB"},
                            "commissions": {"sales_percent_fbo": commission},
                        }
                    )
            cursor = str(start + 600) if len(articles) > start + 600 else ""
            return httpx.Response(200, json={"items": items, "cursor": cursor})
        if path == OZON_PRICES.actions_path:
            if self.fail_actions == "timeout":
                raise httpx.ReadTimeout("timeout")
            if self.fail_actions:
                return httpx.Response(503)
            return httpx.Response(200, json={"result": [{"id": i} for i in self.actions]})
        assert path in (PRODUCTS, CANDIDATES)
        start = int(body["last_id"] or "0")
        end = start + body["limit"]
        records = []
        for (shop, _), (product, _, black, green, _) in self.products.items():
            if shop != store:
                continue
            if self.website_override:
                offers = self.website_override(path, body["action_id"])
            else:
                offers = {"FBO": website(black, green)} if path == PRODUCTS else {}
            if offers:
                records.append({"id": product, "website_prices": {"prices_by_schema": offers}})
        return httpx.Response(
            200, json={"products": records[start:end], "last_id": str(end) if len(records) >= end else ""}
        )

    async def add(
        self,
        article=OFFER,
        pid=2233,
        *,
        store=STORE,
        stock=1,
        active=False,
        prices=(500, 400, 350),
        commission=10,
        service=False,
    ):
        await self.product(
            store=store, article=article, product_id=str(pid), sku="7001", stock=stock, service=service
        )
        if active:
            await self.orders(date(2026, 12, 10), store=store, article=article)
        self.products[store, article] = (pid, *prices, commission)

    async def sync(self, *stores):
        return await ozon_prices.sync_all(stores or (STORE,), resources=self.resources)

    async def save(self, at, *, store=STORE, offer=OFFER, pid=2233, currency="RUB", attempt=None, **amounts):
        fields = {"e": E, "f": F, "g": G}
        changes = tuple(
            PriceChange(
                field=fields[key],
                value=value(
                    amount, at, currency=currency, attempt=attempt, source=SELLER if key == "e" else PRODUCTS
                ),
            )
            for key, amount in amounts.items()
        )
        await self.prices.save(store, (PriceObservation(product_id=pid, offer_id=offer, changes=changes),))

    async def histories(self, *stores):
        from app.infrastructure.ozon_procurement_prices import procurement_prices

        return await procurement_prices(self.db, stores or (STORE,), Y)

    async def history(self):
        [only] = await self.histories()
        self.assertEqual((only.store_slug, only.offer_id, only.product_id), (STORE, OFFER, "2233"))
        return only

    async def legacy(self, first, last):
        await self.insert(
            DAILY,
            store_slug=STORE,
            offer_id=OFFER,
            product_id="2233",
            day=Y.isoformat(),
            first_payload=first.model_dump_json(),
            last_payload=last.model_dump_json(),
            complete=0,
            closed_at=D.isoformat(),
        )

    async def legacy_rows(self):
        async with self.db.transaction() as conn:
            return (await conn.execute(select(DAILY).order_by(DAILY.c.day))).all()

    async def issue(self, *, now=D):
        await self.prices.close_days(STORE, D)
        before = await self.legacy_rows()
        calls = len(self.calls)
        flow = await self.schedule()
        flow.now = now
        await flow.step()
        self.assertEqual(calls, len(self.calls))
        self.assertEqual(await self.legacy_rows(), before)
        self.assertEqual(flow.google.swaps, 1, (await flow.state()).error)
        self.assertEqual(flow.google.marker["day"], Y.isoformat())
        self.assertEqual(len(flow.google.tabs), 3)
        rows = flow.google.read_rows("'ОзонRBM'")[1:]
        self.assertTrue(all(len(r) == 13 for r in rows))
        return rows, await flow.state()

    async def catalog(self, day=Y, view=OzonStockView.ALL):
        return (await OzonEconomicsRepository(self.db).catalog((STORE,), stock_view=view, today=day)).products


class ProcurementPriceHistory(PricesCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.add()
        await self.margin(store=STORE, article=OFFER, price=None, commission=None, at=moment(20))

    async def row(self, e, f, g, discount, *, status="success", reason=None, now=D, product=2233):
        rows, state = await self.issue(now=now)
        self.assertEqual(rows, [["ТРИС", 7001, product, OFFER, e, f, g, 80, "—", "—", "—", discount, "—"]])
        self.assertEqual(state.status, status, state.error)
        if reason:
            self.assertIn(reason, state.error)

    # Тест-кейс: Источники продавца и витрины.
    # allureid: 05acf901-72d1-46e4-9c71-9c4d65dccc7f
    async def test_sources(self):
        """Тест-кейс: Источники продавца и витрины.
        Ожидается следующее. Выбраны E продавца, F кандидата FBO и G участника FBS.
        """
        # Given
        self.actions = (11, 12)
        self.products[STORE, OFFER] = (2233, 600, 480, 450, 10)

        def offers(path, action):
            if (path, action) == (PRODUCTS, 11):
                self.now = moment(10).replace(minute=1)
                return {"FBS": website(470, 450)}
            if (path, action) == (CANDIDATES, 12):
                self.now = moment(10).replace(minute=3)
                return {"FBO": website(480, None), "FBS": website(None, 440)}
            return {}

        self.website_override = offers
        # When
        result = await self.sync()
        # Then
        self.assertIsNone(result.error)
        await self.row(600, 480, 450, 20)
        data = await self.history()
        for field, minute, source, scheme in (
            (data.seller, 0, SELLER, None),
            (data.storefront, 3, CANDIDATES, "fbo"),
            (data.card, 1, PRODUCTS, "fbs"),
        ):
            self.assertEqual(
                (field.value.currency, field.value.source, field.value.scheme), ("RUB", source, scheme)
            )
            self.assertEqual(field.value.received_at, moment(10).replace(minute=minute))

    # Тест-кейс: Промежуточное подтверждение.
    # allureid: 909fc31f-0e34-41cb-8ce0-0af6760ce925
    async def test_middle(self):
        """Тест-кейс: Промежуточное подтверждение.
        Ожидается следующее. Сохраняется последнее подтверждение F при пустых первом и последнем снимках.
        """
        # Given
        await self.save(moment(8), e=500, f=None, g=350)
        await self.save(moment(11), f=410)
        await self.save(moment(15), f=400)
        # When
        await self.save(moment(22), f=None)
        # Then
        await self.row(500, 400, 350, 20)
        [old] = await self.legacy_rows()
        [site] = await self.prices.load((STORE,))
        for payload in (old.first_payload, old.last_payload, site.prices.model_dump_json()):
            self.assertIsNone(PriceValues.model_validate_json(payload).black_price.amount)
        self.assertEqual((await self.history()).storefront.value.received_at, moment(15))

    # Тест-кейс: Ошибка следующей попытки.
    # allureid: c3183fea-f75f-41ee-a59e-a877307d67a8
    async def test_failures(self):
        """Тест-кейс: Ошибка следующей попытки.
        Ожидается следующее. Ошибки витрины не меняют дату получения G.
        """
        # Given
        self.now = moment(11)
        self.products[STORE, OFFER] = (2233, 500, 400, 360, 10)
        await self.sync()
        # When
        for now, error in ((moment(19), 503), (moment(4, 18), "timeout")):
            self.now, self.fail_actions = now, error
            self.assertIn("website_prices_failed", (await self.sync()).error)
        # Then
        await self.row(500, 400, 360, 20)
        self.assertEqual((await self.history()).card.value.received_at, moment(11))
        latest = (await self.prices.load((STORE,)))[0]
        self.assertEqual(latest.prices.green_price.received_at, moment(11))

    # Тест-кейс: Запоздалый ответ.
    # allureid: ae7d7370-fb55-4f98-847b-51b5869c736d
    async def test_late(self):
        """Тест-кейс: Запоздалый ответ.
        Ожидается следующее. Новое время попытки не подменяет исходное время E.
        """
        # Given
        await self.save(moment(15), e=500, f=400, g=350)
        # When
        await self.save(moment(14), e=490, attempt=moment(16))
        # Then
        await self.row(500, 400, 350, 20)
        self.assertEqual((await self.history()).seller.value.received_at, moment(15))

    # Тест-кейс: Совпадающие подтверждения.
    # allureid: 533223d6-28fa-4c11-9685-67b6ccb8a5dd
    async def test_duplicate(self):
        """Тест-кейс: Совпадающие подтверждения.
        Ожидается следующее. Две акции и повтор дают одно подтверждение F.
        """
        # Given
        self.now = moment(11)
        self.actions = (31, 32)
        # When
        for _ in range(2):
            await self.sync()
        # Then
        await self.row(500, 400, 350, 20)
        self.assertEqual((await self.history()).storefront.value.action_ids, (31, 32))

    # Тест-кейс: Разные суммы в один момент.
    # allureid: 54fd70a5-8b0b-4c31-a178-67162573410d
    async def test_conflict_amount(self):
        """Тест-кейс: Разные суммы в один момент.
        Ожидается следующее. В один момент разные E запрещают перенос и расчёт L.
        """
        # Given
        await self.save(moment(10, 16), e=480)
        await self.save(moment(12), e=500, f=400, g=350)
        # When
        await self.save(moment(12).astimezone(UTC), e=510)
        # Then
        await self.row("—", 400, 350, "—", status="partial", reason="conflict")

    # Тест-кейс: Несовместимые валюты.
    # allureid: 6fed20b3-5e07-4efb-96e4-d023843e3d2b
    async def test_conflict_currency(self):
        """Тест-кейс: Несовместимые валюты.
        Ожидается следующее. Разные валюты блокируют только G.
        """
        # Given
        await self.save(moment(11, 16), g=330)
        await self.save(moment(12), e=500, f=400, g=350)
        # When
        await self.save(moment(12), g=350, currency="USD")
        # Then
        await self.row(500, 400, "—", 20, status="partial", reason="conflict")

    # Тест-кейс: Поздний конфликт витрины.
    # allureid: 93a883cf-6288-4265-8637-cf3e281ec7ba
    async def test_later_conflict(self):
        """Тест-кейс: Поздний конфликт витрины.
        Ожидается следующее. Конфликт FBO не снимается пустым ответом и не подменяется FBS.
        """
        # Given
        await self.save(moment(10, 16), f=380)
        await self.save(moment(8), e=500, f=390, g=350)
        self.now = moment(14)
        self.actions = (11, 12)
        self.website_override = lambda path, action: {
            "FBO": website(400 if action == 11 else 405, 350),
            "FBS": website(395, None),
        }
        # When
        self.assertIn("website_prices_conflict", (await self.sync()).error)
        await self.save(moment(20), f=None)
        # Then
        await self.row(500, "—", 350, "—", status="partial", reason="conflict")

    # Тест-кейс: Снятие конфликта.
    # allureid: cce8dbdf-80df-49de-a3b9-56f146c83e0c
    async def test_resolved(self):
        """Тест-кейс: Снятие конфликта.
        Ожидается следующее. Новое подтверждение снимает конфликт, повтор старого сообщения его не возвращает.
        """
        # Given
        await self.save(moment(14), e=500, f="conflict", g=350)
        [item] = await self.repository().load((STORE,), Y)
        self.assertEqual(item.storefront_issue, "conflict")
        # When
        await self.save(moment(16), f=390)
        await self.save(moment(14), f="conflict")
        # Then
        await self.row(500, 390, 350, 22)
        self.assertEqual((await self.history()).storefront.value.received_at, moment(16))

    # Тест-кейс: Разные дни трёх цен.
    # allureid: 06adb741-2a19-4a2f-a3ed-75a63e37038a
    async def test_separate_dates(self):
        """Тест-кейс: Разные дни трёх цен.
        Ожидается следующее. Раздельная выборка за два дня отсекает G и сохраняет временную F.
        """
        # Given
        await self.save(moment(22, 15), g=36)
        await self.save(moment(12, 16), f=40)
        # When
        await self.save(moment(9), e=60)
        # Then
        await self.row(60, 40, "—", 33.3333, status="partial")
        result = await self.history()
        self.assertEqual(
            (result.seller.day, result.storefront.day, result.card.day), (Y, date(2026, 12, 16), None)
        )

    # Тест-кейс: Границы двух московских суток.
    # allureid: db934ed3-3272-4f03-8f27-08dcb1ddb690
    async def test_utc_edges(self):
        """Тест-кейс: Границы двух московских суток.
        Ожидается следующее. Для неизменного Y учитываются обе московские полуночи.
        """
        # Given
        utc = moment(0, 16).astimezone(UTC)
        await self.save(utc - timedelta(seconds=1), g=345)
        # When
        await self.save(utc, e=500)
        await self.save(utc + timedelta(days=1), f=400)
        await self.save(utc + timedelta(days=2), g=350)
        # Then
        await self.row(500, 400, "—", 20, status="partial", now=moment(0, 19).replace(minute=1))
        result = await self.history()
        self.assertEqual((result.seller.day, result.storefront.day), (date(2026, 12, 16), Y))

    # Тест-кейс: Запрет цепочки переноса.
    # allureid: eb00d22b-0501-466a-836a-7ad7e0d4722e
    async def test_no_chain(self):
        """Тест-кейс: Запрет цепочки переноса.
        Ожидается следующее. Старая G не переносится повторно.
        """
        # Given
        await self.save(moment(18, 15), g=350)
        await self.prices.fail(
            STORE, (PriceObservation(product_id=2233, offer_id=OFFER, changes=()),), (G,), moment(20, 16)
        )
        # When
        await self.save(moment(9), e=500, f=400)
        # Then
        await self.row(500, 400, "—", 20, status="partial")
        self.assertIsNone((await self.history()).card.day)

    # Тест-кейс: Временная нулевая G.
    # allureid: c8607328-9ed8-43f9-861d-4ac562791afe
    async def test_zero(self):
        """Тест-кейс: Временная нулевая G.
        Ожидается следующее. Временная нулевая G сохраняет числовой тип и ожидание.
        """
        # Given
        await self.save(moment(13, 16), g=0)
        # When
        await self.save(moment(10), e=500, f=400)
        # Then
        await self.row(500, 400, 0, 20, status="partial")
        self.assertEqual((await self.history()).card.day, date(2026, 12, 16))

    # Тест-кейс: Перенесённая E и отрицательная СПП.
    # allureid: b4423a53-9da5-4082-99ec-120c05eda751
    async def test_negative(self):
        """Тест-кейс: Перенесённая E и отрицательная СПП.
        Ожидается следующее. Перенос E разрешает отрицательную L, но не подтверждает маржу.
        """
        # Given
        await self.orders(Y, store=STORE, article=OFFER, fbo=2)
        await self.save(moment(12, 16), e=60)
        # When
        await self.save(moment(10), f=70, g=55)
        # Then
        await self.row(60, 70, 55, -16.6667, status="partial")
        [item] = await self.repository().load((STORE,), Y)
        self.assertIsNone(item.economics.inputs.seller_price)

    # Тест-кейс: Цена другого магазина и артикула.
    # allureid: 3811d5e5-ff7d-4459-8781-608f94afb5c7
    async def test_key(self):
        """Тест-кейс: Цена другого магазина и артикула.
        Ожидается следующее. Различие любого компонента ключа исключает перенос.
        """
        # Given
        records = (
            (STORE, "5", 2233, 500, 400, 350),
            ("toyka", OFFER, 2233, 600, 480, 440),
            (STORE, OFFER, 2232, 700, 560, 510),
        )
        # When
        for shop, article, pid, e, f, g in records:
            await self.save(moment(10, 16), store=shop, offer=article, pid=pid, e=e, f=f, g=g)
        # Then
        await self.row("—", "—", "—", "—", status="partial")

        await self.save(moment(11), offer="A", f=400)
        await self.save(moment(12), e=550)
        (item,) = await self.repository().load((STORE,), Y)
        self.assertEqual((item.seller, item.storefront, item.card), (550, None, None))

    # Тест-кейс: Нет product_id при наличии истории.
    # allureid: 761b79e2-6b5f-4976-9a87-ee583f6f92c9
    async def test_no_product(self):
        """Тест-кейс: Нет product_id при наличии истории.
        Ожидается следующее. Неизвестный product_id не берётся из истории.
        """
        # Given
        async with self.db.transaction(write=True) as db:
            await db.execute(update(table_for(StockItemRecord)).values(mp_product_id=None))
        # When
        await self.save(moment(11), e=500, f=400, g=350)
        # Then
        await self.row(
            "—", "—", "—", "—", product="—", status="partial", reason=ProcurementPriceIssue.IDENTITY
        )

    # Тест-кейс: Неоднозначная привязка.
    # allureid: c10d10a0-ba53-4f8d-bdd6-77342e74aaef
    async def test_ambiguous(self):
        """Тест-кейс: Неоднозначная привязка.
        Ожидается следующее. Неоднозначная витрина не мешает точной привязке продавца.
        """
        # Given
        await self.add("0006", 2233)
        del self.products[STORE, "0006"]
        # When
        await self.sync()
        async with self.db.transaction(write=True) as db:
            stock = table_for(StockItemRecord)
            await db.execute(delete(stock).where(stock.c.article == "0006"))
        # Then
        await self.row(500, "—", "—", "—", status="partial", reason="ambiguous")

    # Тест-кейс: Первое значение старой истории.
    # allureid: 997e53c2-c92e-4ad8-811b-176862c9f960
    async def test_first_only(self):
        """Тест-кейс: Первое значение старой истории.
        Ожидается следующее. Пустое последнее поле позволяет взять первое подтверждение Y.
        """
        # Given
        await self.save(moment(10, 16), f=390)
        # When
        await self.legacy(
            PriceValues(black_price=value(400, moment(9))),
            PriceValues(
                black_price=value(None, moment(22)),
                green_price=value(350, moment(22)),
                seller_price=value(500, moment(22), source=SELLER),
            ),
        )
        # Then
        await self.row(500, 400, 350, 20)
        self.assertEqual((await self.history()).storefront.value.received_at, moment(9))

    # Тест-кейс: Потерянное старое наблюдение.
    # allureid: cfa4c0b9-857b-44c5-9404-914a277f049b
    async def test_lost(self):
        """Тест-кейс: Потерянное старое наблюдение.
        Ожидается следующее. Промежуточное подтверждение без записи не восстанавливается.
        """
        # Given
        await self.legacy(
            PriceValues(black_price=value(None, moment(8))),
            PriceValues(
                black_price=value(None, moment(22)),
                green_price=value(350, moment(22)),
                seller_price=value(500, moment(22), source=SELLER),
            ),
        )
        # When
        await self.save(moment(4, 18), f=410)
        # Then
        await self.row(500, "—", 350, "—", status="partial")

    # Тест-кейс: Совместное чтение историй.
    # allureid: e3ec7d54-e8f4-478b-9bf2-6762fcb9dd66
    async def test_combined(self):
        """Тест-кейс: Совместное чтение историй.
        Ожидается следующее. Новое подтверждение E сохраняется, а более поздний конфликт F блокирует поле.
        """
        # Given
        await self.save(moment(10, 16), g=350)
        await self.save(moment(10), e=500)
        await self.save(moment(15), f=400)
        async with self.db.transaction(write=True) as db:
            await db.execute(delete(DAILY).where(DAILY.c.day == Y.isoformat()))
        # When
        await self.legacy(
            PriceValues(seller_price=value(480, moment(8), source=SELLER)),
            PriceValues(black_price=value("conflict", moment(19))),
        )
        # Then
        await self.row(500, "—", 350, "—", status="partial", reason="conflict")


class ProcurementPriceCollection(PricesCase):
    # Тест-кейс: Неполные заказы при паузе.
    # allureid: d43fd56f-53e4-481c-909a-ca404ac007c6
    async def test_order_gap(self):
        """Тест-кейс: Неполные заказы при паузе.
        Ожидается следующее. Пропуск FBS на первом дне сохраняет приостановленную карточку.
        """
        # Given
        await self.add(stock=0)
        async with self.batch():
            for store in fixtures.STORES_OZON:
                await self.add("A", 9001, store=store)
        window = Y - timedelta(days=20)
        async with self.db.transaction(write=True) as db:
            await db.execute(
                delete(ozon_order_days).where(
                    ozon_order_days.c.store_slug == STORE,
                    ozon_order_days.c.scheme == "fbs",
                    ozon_order_days.c.day == window.isoformat(),
                )
            )
        # When
        all_products = await OzonEconomicsRepository(self.db).catalog(
            fixtures.STORES_OZON, stock_view=OzonStockView.ALL, today=D.date()
        )
        issued = await self.repository().load(fixtures.STORES_OZON, Y)
        # Then
        keys = [(i.product.store_slug, i.product.article) for i in issued]
        self.assertCountEqual(keys, [(i.store_slug, i.article) for i in all_products.products])
        self.assertEqual(len(set(keys)), 8)
        self.assertEqual(keys.count((STORE, OFFER)), 1)

    # Тест-кейс: Неполная реклама при паузе.
    # allureid: 69c527ba-437b-489d-83ce-59a551d4d550
    async def test_ad_gap(self):
        """Тест-кейс: Неполная реклама при паузе.
        Ожидается следующее. Пропущенный первый день рекламы не исключает товар и не меняет цены.
        """
        # Given
        await self.add(stock=0)
        await self.save(moment(9), e=500, f=400, g=350)
        await self.margin(store=STORE, article=OFFER, at=moment(10))
        cpc = table_for(OzonAdvertisingSourceRecord)
        async with self.db.transaction(write=True) as db:
            await db.execute(
                delete(cpc).where(cpc.c.store_slug == STORE, cpc.c.source == AdvertisingSource.CPC)
            )
        with patch.object(fixtures, "WEEK", AdvertisingPeriod(start=date(2026, 12, 12), end=Y)):
            await self.advertising(Y, store=STORE, article=OFFER)
        # When
        catalog = await self.catalog(D.date())
        rows, _ = await self.issue()
        # Then
        self.assertEqual([i.article for i in catalog], [OFFER])
        self.assertEqual(rows, [["ТРИС", 7001, 2233, OFFER, 500, 400, 350, 80, "—", "—", "—", 20, "—"]])

    # Тест-кейс: Сбор на пересечении наборов.
    # allureid: d9095fda-c6c5-4592-b85e-18f1560e876e
    async def test_intersection(self):
        """Тест-кейс: Сбор на пересечении наборов.
        Ожидается следующее. Одно наблюдение общей карточки, отдельные цены на паузе, исключены неактивная и служебная.
        """
        # Given
        await self.add("A", 1)
        await self.add("B", 2, stock=0, active=True, prices=(600, 480, 450), commission=15)
        await self.add("C", 3, stock=0)
        await self.add("S", 4, stock=0, service=True)
        for source in AdvertisingSource:
            await self.advertising(date(2026, 12, 10), store=STORE, source=source)
        before = await self.catalog()
        self.assertEqual([r.article for r in before], ["A", "B"])
        # When
        result = await self.sync()
        # Then
        self.assertIsNone(result.error)
        [requested] = [body["filter"]["offer_id"] for _, path, body, _ in self.calls if path == SELLER]
        self.assertCountEqual(requested, ["A", "B"])
        self.assertEqual([p.offer_id for p in await self.prices.load((STORE,))], ["A"])
        self.assertEqual([c.offer_id for c in await self.commissions.load((STORE,))], ["A"])
        self.assertEqual(before, await self.catalog())
        self.assertEqual([p.article for p in await self.catalog(view=OzonStockView.WORKING)], ["A"])
        self.assertCountEqual(
            [
                (p.offer_id, p.seller.amount, p.storefront.amount, p.card.amount, p.commission.percent)
                for p in await self.histories()
            ],
            [("A", 500, 400, 350, 10), ("B", 600, 480, 450, 15)],
        )

    async def outcomes(self, articles, received=8, cancelled=2):
        await OzonCabinetRepository(self.db).save_buyout(
            OzonBuyoutSnapshot(
                store_slug=STORE,
                day=Y,
                period_from=Y - timedelta(days=30),
                period_to=Y - timedelta(days=1),
                formula_version=3,
                state="available",
                observed_at=moment(11),
                products=tuple(
                    OzonBuyoutProduct(
                        article=article,
                        received=received,
                        cancelled=cancelled,
                        percent=received * 100 / (received + cancelled),
                        fbo_ordered=10,
                        fbo_cancelled=0,
                    )
                    for article in articles
                ),
            )
        )

    async def paused_inputs(self):
        products = (OFFER, "0006")
        await self.outcomes(products)
        expenses = OzonCabinetValues.model_validate(
            {
                "expenses": {
                    "acquiring_percent": 2,
                    "unallocated_percent": 1,
                    "vat_percent": 5,
                    "usn_percent": 6,
                }
            }
        )
        await self.insert(
            table_for(OzonCabinetRecord),
            store_slug=STORE,
            revision=1,
            payload=expenses.model_dump_json(),
            updated_at=moment(7).isoformat(),
            updated_by="test",
        )
        stock = table_for(StockItemRecord)
        async with self.db.transaction() as conn:
            keys = {row.article: row.id for row in await conn.execute(select(stock))}
        for article, purchase in zip(products, (400, 500), strict=True):
            await self.insert(
                table_for(UnitEconomics1CSourceValueRecord),
                stock_item_id=keys[article],
                purchase_price=purchase,
                fulfillment_cost=20,
                team_commission_percent=5,
                source_sheet_id=1,
                source_sheet_title="TRIS OZON",
                source_row=purchase,
                synced_at=moment(8).isoformat(),
            )
        period = LogisticsPeriod.for_day(Y)
        await AsyncLogisticsRepository(self.db).commit(
            LogisticsStoreSnapshot(
                store_slug=STORE,
                period=period,
                observed_at=moment(10),
                products=tuple(
                    LogisticsSnapshot(
                        store_slug=STORE,
                        article=article,
                        period=period,
                        observed_at=moment(10),
                        state="available",
                        inputs={},
                        actual_per_unit=47,
                        modeled_per_unit=None,
                        total_expenses=376,
                        ordered_units=8,
                        paid_units=8,
                        forward_units=8,
                        reverse_units=0,
                        handling_units=8,
                        received_units=8,
                        returned_units=0,
                        retained_units=8,
                        cancelled_units=0,
                        unpaid_units=0,
                        pending_paid_units=0,
                        charges=(),
                        cohorts={
                            "completed_expenses": 376,
                            "completed_units": 8,
                            "retained_units": 8,
                            "early_expenses": 0,
                            "early_units": 0,
                            "early_cancelled_units": 0,
                            "pending_delivery_expenses": 0,
                            "quantities_known": True,
                        },
                    )
                    for article in products
                ),
            )
        )
        storage = StoragePeriod.for_day(Y)
        await AsyncStorageRepository(self.db).commit(
            StorageStoreSnapshot(
                store_slug=STORE,
                period=storage,
                observed_at=moment(10),
                products=tuple(
                    StorageSnapshot(
                        store_slug=STORE,
                        article=article,
                        period=storage,
                        observed_at=moment(10),
                        state="available",
                        expenses=160,
                        sold_units=8,
                        returned_units=0,
                        retained_units=8,
                        per_unit=20,
                        days=(),
                        report_sha256="hash",
                        report_days=(),
                    )
                    for article in products
                ),
            )
        )
        await self.advertising(
            Y,
            200,
            store=STORE,
            article=OFFER,
            at=D,
            extra_facts=(
                AdvertisingFact(
                    day=Y, kind="cpc", amount=200, raw_type="SKU", article="0006", allocation="direct"
                ),
            ),
        )

    # Тест-кейс: Кабинет целиком на паузе.
    # allureid: 19eaf7af-fb9f-4caf-95e2-805f8b318038
    async def test_paused(self):
        """Тест-кейс: Кабинет целиком на паузе.
        Ожидается следующее. Сбор и закрытие доступны кабинету без рабочих позиций.
        """
        # Given
        for article, pid in ((OFFER, 2233), ("0006", 2234)):
            await self.add(article, pid, stock=0, active=True, prices=(1000, 840, 750))
            await self.orders(Y, store=STORE, article=article, fbo=3, fbs=2, cancelled=1)
        await self.paused_inputs()
        self.assertFalse(await self.catalog(view=OzonStockView.WORKING))
        # When
        result = await self.sync()
        # Then
        self.assertEqual(result.products, 2, result.error)
        margin = OzonMarginRepository(self.db)
        ordinary = await margin.capture((STORE,), moment(12))
        self.assertFalse(ordinary)
        self.assertEqual(await self.prices.pending_stores(D), (STORE,))
        self.now = D
        await ozon_prices.close_days(self.resources)
        self.assertEqual(await self.prices.pending_stores(D), ())
        self.assertEqual(await self.legacy_rows(), [])
        self.assertFalse(await self.commissions.load((STORE,)))
        self.assertCountEqual(
            [
                (p.offer_id, p.seller.amount, p.storefront.amount, p.card.amount, p.commission.percent)
                for p in await self.histories()
            ],
            [(article, 1000, 840, 750, 10) for article in (OFFER, "0006")],
        )

        rows, _ = await self.issue()
        self.assertEqual(
            [r[4:12] for r in rows],
            [[1000, 840, 750, 80, 200, 50, 20, 16], [1000, 840, 750, 80, 100, 20, 10, 16]],
        )
        for item in await self.repository().load((STORE,), Y):
            daily = item.economics
            self.assertEqual(
                (daily.orders, daily.expected_buyouts, daily.inputs.advertising_amount), (5, 4, 50)
            )
            amounts = daily.inputs
            self.assertEqual(
                (
                    amounts.commission_amount,
                    amounts.acquiring_amount,
                    amounts.team_amount,
                    amounts.unallocated_amount,
                    amounts.vat_amount,
                    amounts.usn_amount,
                ),
                (100, 15, 50, 10, 40, 48),
            )

    # Тест-кейс: Появление внутри дня.
    # allureid: 754d2881-72b0-46cd-9b15-bd01c694966b
    async def test_intraday(self):
        """Тест-кейс: Появление внутри дня.
        Ожидается следующее. Позднее появление карточки фиксируется с момента её сбора.
        """
        # Given
        self.now = moment(8)
        await self.add("A", 1)
        await self.sync()
        await self.add(stock=0, active=True, prices=(500, 450, 410))
        self.now = moment(9)
        # When
        result = await self.sync()
        # Then
        self.assertEqual(result.products, 2, result.error)
        [later] = [p for p in await self.histories() if p.offer_id == OFFER]
        self.assertEqual(
            (later.seller.amount, later.storefront.amount, later.card.amount, later.commission.percent),
            (500, 450, 410, 10),
        )
        self.assertEqual(later.seller.value.received_at, moment(9))
        await self.outcomes((OFFER,), 3, 1)
        await OzonMarginRepository(self.db).capture((STORE,), moment(12))
        daily = table_for(ProcurementDailyRecord)
        async with self.db.transaction() as db:
            row = (await db.execute(select(daily).where(daily.c.article == OFFER))).one()
        self.assertEqual(MarginObservation.model_validate_json(row.margin_payload).observed_at, moment(12))
        proof = BuyoutObservation.model_validate_json(row.buyout_payload).applied
        self.assertEqual(
            (proof.period_from, proof.period_to, proof.percent),
            (Y - timedelta(days=30), Y - timedelta(days=1), 75),
        )
        rows, _ = await self.issue()
        self.assertEqual(len(rows), 2)
        self.assertEqual(next(r for r in rows if r[3] == OFFER)[4:8], [500, 450, 410, 75])

    # Тест-кейс: Новая карточка к выдаче.
    # allureid: 4c44b2b3-a064-4c92-9b42-88f8d71da56a
    async def test_new_to_report(self):
        """Тест-кейс: Новая карточка к выдаче.
        Ожидается следующее. Появление на D оставляет пропуски Y и не запускает сбор.
        """
        # Given
        await self.add()
        await self.save(moment(4, 18).replace(minute=30), e=900, f=800, g=750)
        await self.add("A", 1)
        await self.save(moment(12), offer="A", pid=1, e=500, f=400, g=350)
        await self.margin(store=STORE, article="A", at=moment(13))
        # When
        rows, state = await self.issue()
        # Then
        self.assertIn(["ТРИС", 7001, 2233, OFFER] + ["—"] * 9, rows)
        self.assertEqual(state.status, "partial")
        self.assertEqual(self.calls, [])

    # Тест-кейс: Пакеты и курсоры.
    # allureid: 39822d53-ca23-4938-a19f-6d33a96c5d66
    async def test_pagination(self):
        """Тест-кейс: Пакеты и курсоры.
        Ожидается следующее. Два пакета Seller, три страницы и одиннадцать страниц акции дают все 1002 подтверждения.
        """
        # Given
        async with self.batch():
            for pid in range(1, 1003):
                await self.add(
                    str(pid), pid, stock=0, active=True, prices=(pid + 30, pid + 20, pid + 10), commission=11
                )
        # When
        result = await self.sync()
        # Then
        self.assertEqual(result.products, 1002, result.error)
        self.assertEqual(
            [
                (len(body["filter"]["offer_id"]), body["cursor"])
                for _, path, body, _ in self.calls
                if path == SELLER
            ],
            [(1000, ""), (1000, "600"), (2, "")],
        )
        self.assertEqual(
            [body["last_id"] for _, path, body, _ in self.calls if path == PRODUCTS],
            ["", *(str(i) for i in range(100, 1001, 100))],
        )
        self.assertEqual(len(self.calls), 15)
        saved = await self.histories()
        self.assertEqual(len(saved), 1002)
        for p in saved:
            pid = int(p.product_id)
            self.assertEqual(
                (p.offer_id, p.seller.amount, p.storefront.amount, p.card.amount, p.commission.percent),
                (str(pid), pid + 30, pid + 20, pid + 10, 11),
            )
        rows, _ = await self.issue()
        self.assertEqual(len(rows), 1002)

    # Тест-кейс: Ограничение запросов одного магазина.
    # allureid: 0fcfa041-9551-4e0b-bb0e-4710ef3b936c
    async def test_rate_limit(self):
        """Тест-кейс: Ограничение запросов одного магазина.
        Ожидается следующее. 429 изолирован, паузы Retry-After соблюдаются, F и G доступны.
        """
        # Given
        await self.add("A", 1, stock=0, active=True, prices=(500, 400, 380))
        await self.add("B", 2, stock=0, active=True, prices=(500, 400, 380))
        await self.add("C", 3, store="toyka")
        await self.save(moment(8), offer="A", pid=1, e=500)
        self.fail_seller = STORE
        # When
        result = await self.sync(STORE, "toyka")
        # Then
        self.assertEqual(result.error, "tris: seller_prices_failed")
        self.assertEqual(self.sleep, [3] * (settings.ozon_request_attempts - 1))
        saved = {p.offer_id: p for p in await self.histories(STORE, "toyka")}
        self.assertEqual(saved["A"].seller.value.received_at, moment(8))
        self.assertEqual(saved["A"].seller.amount, 500)
        self.assertIsNone(saved["B"].seller.amount)
        self.assertIsNone(saved["B"].commission)
        for name in ("A", "B"):
            self.assertEqual((saved[name].storefront.amount, saved[name].card.amount), (400, 380))
        c = saved["C"]
        self.assertEqual(
            (c.seller.amount, c.storefront.amount, c.card.amount, c.commission.percent), (500, 400, 350, 10)
        )

    # Тест-кейс: Параллельный сбор.
    # allureid: 735a96cb-ad05-470d-a4d0-a46b691afd56
    async def test_lock(self):
        """Тест-кейс: Параллельный сбор.
        Ожидается следующее. Занятый кабинет пропускается без потери второго магазина.
        """
        # Given
        for shop in (STORE, "toyka"):
            await self.add(store=shop, stock=0, active=True)
        # When
        async with async_locks.hold(OZON_PRICES.lock_prefix + STORE, self.db):
            await self.sync(STORE, "toyka")
        # Then
        self.assertEqual({s for s, *_ in self.calls}, {"toyka"})
        self.assertEqual([p.store_slug for p in await self.histories(STORE, "toyka")], ["toyka"])
        await self.sync()
        self.assertEqual((await self.history()).seller.amount, 500)

    # Тест-кейс: Отключение сбора.
    # allureid: e4890941-8956-415b-bc91-42abc47b0306
    async def test_disabled(self):
        """Тест-кейс: Отключение сбора.
        Ожидается следующее. Выключенное задание и отключённые кабинеты не обходятся дополнительным сбором.
        """
        # Given
        for shop in (STORE, "toyka"):
            await self.add(store=shop, stock=0, active=True)
        flow = await self.schedule()
        flow.now = self.now
        self.resources.jobs = flow.resources.jobs
        job = next(j for j in ozon.jobs() if j.name == JOBS.ozon_prices.name)
        await self.insert(SETTINGS, name=job.name, enabled=0, updated_at=self.now.isoformat())
        other = await flow.state()
        # When
        flow.now = await run_scheduled_step(job, self.resources)
        self.assertFalse(self.calls)
        async with self.db.transaction(write=True) as db:
            await db.execute(update(SETTINGS).where(SETTINGS.c.name == job.name).values(enabled=1))
        for shop in fixtures.STORES_OZON:
            if shop != STORE:
                await self.insert(
                    SETTINGS,
                    name=job.name,
                    enabled=0,
                    store_slug=shop,
                    marketplace="OZON",
                    updated_at=self.now.isoformat(),
                )
        await run_scheduled_step(job, self.resources)
        # Then
        self.assertEqual({s for s, *_ in self.calls}, {STORE})
        self.assertEqual([p.store_slug for p in await self.histories(STORE, "toyka")], [STORE])
        self.assertEqual(await flow.state(), other)
