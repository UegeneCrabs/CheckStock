import asyncio
import json
import sys
import unittest
from collections import Counter, defaultdict
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from sqlalchemy import event, select

from app.application.ozon_cache_revision import ReportRevision
from app.application.ozon_procurement import build_table
from app.core import constants
from app.core.constants import (
    OZON_STOCK_SOURCE,
    TIME,
    AdvertisingError,
    AdvertisingSource,
    OzonPriceField,
    OzonStockView,
)
from app.core.stores import STORES
from app.dto.inbound_supplies import InboundItem, InboundSupply
from app.dto.orders import OzonOrderDayState
from app.dto.ozon_advertising import (
    AdvertisingFact,
    AdvertisingImport,
    AdvertisingPeriod,
    AdvertisingSnapshot,
    AdvertisingSourceStatus,
    AllProductsOrdersReport,
    SelectedOrdersReport,
)
from app.dto.ozon_cabinet import OzonBuyoutProduct, OzonBuyoutSnapshot, OzonCabinetValues, OzonProductGoals
from app.dto.ozon_calendar import OzonCalendarJournal, OzonCalendarOverride
from app.dto.ozon_economics import OzonProductsQuery
from app.dto.ozon_margin import OzonMarginInputs, OzonMarginSnapshot
from app.dto.ozon_prices import PriceChange, PriceObservation, PriceValue, PriceValues
from app.economics import ozon_advertising_breakdown as breakdown
from app.infrastructure.async_advertising_repository import AsyncAdvertisingRepository
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_prices_repository import AsyncPricesRepository
from app.infrastructure.async_turnover_repository import AsyncTurnoverRepository
from app.infrastructure.economics_coverage_orm import ozon_order_days
from app.infrastructure.orm import (
    FulfillmentStockRecord,
    InboundSupplySnapshotRecord,
    OrmBase,
    SalesOrderLineRecord,
    SalesSyncStateRecord,
    StockItemRecord,
    SyncHealthRecord,
)
from app.infrastructure.ozon_advertising_orm import OzonAdvertisingSourceRecord
from app.infrastructure.ozon_article_daily_repository import open_article_repository
from app.infrastructure.ozon_cabinet_orm import OzonBuyoutDailyRecord, OzonCabinetRecord
from app.infrastructure.ozon_cabinet_repository import OzonCabinetRepository
from app.infrastructure.ozon_calendar_repository import records_table
from app.infrastructure.ozon_economics_repository import OzonEconomicsRepository
from app.infrastructure.ozon_list_revision import OzonListRevisionReader
from app.infrastructure.ozon_margin_orm import OzonMarginDailyRecord
from app.infrastructure.ozon_prices_orm import OzonPriceDailyRecord
from app.ozon.advertising_normalizer import source_days
from app.ozon.async_performance import PerformanceApiFailure, response_error
from app.ozon.drr import calculator
from app.repositories import schema
from tests.economics.ozon_margin_fixture import reports, result

RUN = datetime(2026, 12, 16, 5, tzinfo=TIME.moscow_timezone)
DAY = date(2026, 12, 15)
STORE = "trusthome"
ARTICLE = "001-07"
STORES_OZON = tuple(STORES)
WEEK = AdvertisingPeriod(start=date(2026, 12, 9), end=DAY)
OBSERVED = RUN - timedelta(hours=6)


class ProcurementDatabaseCase(unittest.IsolatedAsyncioTestCase):
    database_url = ""

    async def asyncSetUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.db = AsyncDatabase(url=self.database_url, path=Path(directory) / "procurement.sqlite")
        self.addAsyncCleanup(self.db.close)
        self.enterContext(patch("app.ozon.tokens.has_performance_credentials", return_value=True))
        self.revision = AsyncMock(return_value=ReportRevision((), None))
        names = (
            *[key for key in schema.OrmBase.metadata.tables if key.startswith("ozon_procurement_")],
            "ozon_fbo_commissions_current",
            "ozon_fbo_commissions_daily",
            "ozon_buyout_daily",
            "ozon_storage_runs",
            "ozon_storage_daily",
            "ozon_logistics_daily",
            "ozon_logistics_runs",
            "ozon_buyout_runs",
            "ozon_cabinet_settings",
            "unit_economics_1c_source_values",
            "stock_items",
            "mp_stock",
            "marketplace_stock_daily_history",
            "ff_stock",
            "sync_health",
            "inbound_supply_snapshots",
            "sales_order_lines",
            "sales_sync_state",
            "ozon_order_days",
            "economics_source_days",
            "ozon_fbo_handoff",
            "ozon_prices_current",
            "ozon_prices_daily",
            "ozon_margin_daily",
            "economics_daily",
            "ozon_economics_store_revisions",
            "ozon_cache_source_revisions",
            "ozon_advertising_daily_facts",
            "ozon_advertising_source_windows",
        )
        async with self.db.transaction(write=True) as conn:
            await conn.run_sync(
                OrmBase.metadata.create_all, tables=[OrmBase.metadata.tables[n] for n in names]
            )
            await conn.execute(
                table_for(SyncHealthRecord).insert(),
                [
                    dict(
                        store_slug=store,
                        marketplace="OZON",
                        scope=OZON_STOCK_SOURCE,
                        ok=1,
                        checked_at=(RUN - timedelta(minutes=2)).isoformat(),
                    )
                    for store in STORES_OZON
                ],
            )
            await conn.execute(
                ozon_order_days.insert(),
                [
                    dict(
                        store_slug=store,
                        scheme=scheme,
                        day=day.isoformat(),
                        payload=OzonOrderDayState(
                            store_slug=store,
                            scheme=scheme,
                            day=day,
                            listed=True,
                            finalized=True,
                            ok=True,
                            attempted_at=RUN,
                        ).model_dump_json(),
                    )
                    for store in STORES_OZON
                    for age in range(22)
                    for day in (DAY - timedelta(days=age),)
                    for scheme in ("fbo", "fbs")
                ],
            )
            await conn.execute(
                table_for(OzonAdvertisingSourceRecord).insert(),
                [
                    dict(
                        store_slug=store,
                        source=source,
                        period_from=WEEK.start.isoformat(),
                        period_to=DAY.isoformat(),
                        payload=AdvertisingSourceStatus(
                            store_slug=store,
                            source=source,
                            period=WEEK,
                            state="ready",
                            attempted_at=RUN,
                            snapshot=AdvertisingSnapshot(
                                store_slug=store,
                                source=source,
                                period=WEEK,
                                synced_at=RUN,
                                includes_cpc=False,
                                finalized=True,
                            ),
                        ).model_dump_json(),
                    )
                    for store in STORES_OZON
                    for source in AdvertisingSource
                ],
            )
        self.sidecar = None

    async def schedule(self):
        from tests.integrations.test_ozon_procurement_sheet import ScheduledSheet

        flow = ScheduledSheet(self, self.db, self.repository())
        await flow.setup()
        return flow

    def repository(self):
        from app.infrastructure.ozon_procurement_repository import OzonProcurementRepository

        return OzonProcurementRepository(self.db, self.sidecar, self.revision)

    async def rows(self):
        items = await self.repository().load(STORES_OZON, DAY)
        return build_table(DAY, items).rows

    @asynccontextmanager
    async def batch(self):
        self._batch = defaultdict(list)
        try:
            yield
            async with self.db.transaction(write=True) as conn:
                for table, rows in self._batch.items():
                    await conn.execute(table.insert(), rows)
        finally:
            self._batch = None

    _batch = None

    async def insert(self, table, **values):
        if self._batch is not None:
            self._batch[table].append(values)
        else:
            async with self.db.transaction(write=True) as conn:
                await conn.execute(table.insert().values(**values))

    async def product(
        self,
        *,
        store=STORE,
        article=ARTICLE,
        product_id=None,
        sku="4455",
        stock=0,
        service=False,
        confirmed=True,
    ):
        updated = OBSERVED if confirmed else RUN - timedelta(minutes=1)
        await self.insert(
            table_for(StockItemRecord),
            store_slug=store,
            marketplace="OZON",
            article=article,
            barcode="123",
            name=article,
            mp_product_id=product_id or ("2233" if article == ARTICLE else "2234"),
            mp_sku=sku,
            is_service=int(service),
            mp_updated_at=updated.isoformat(),
        )
        if stock:
            await self.insert(
                table_for(FulfillmentStockRecord),
                store_slug=store,
                marketplace="OZON",
                article=article,
                fulfillment="ФФ",
                quantity=stock,
            )

    async def orders(self, day=DAY, *, store=STORE, article=ARTICLE, fbo=1, fbs=0, cancelled=0, amount=0):
        for index in range(fbo + fbs):
            await self.insert(
                table_for(SalesOrderLineRecord),
                store_slug=store,
                marketplace="OZON",
                article=article,
                order_key=f"{article}-{day}-{index}",
                line_key="line",
                scheme="fbo" if index < fbo else "fbs",
                ordered_at=f"{day}T12:00:00+03:00",
                synced_at=RUN.isoformat(),
                quantity=1,
                cancelled_quantity=int(index < cancelled),
                order_amount=amount,
                cancelled_amount=amount if index < cancelled else 0,
            )

    async def buyout_snapshot(
        self,
        store,
        article,
        *,
        received=4,
        cancelled=1,
        returned=0,
        unknown=0,
        days=30,
        day=None,
        partial=False,
    ):
        day = day or RUN.date()
        snapshot = OzonBuyoutSnapshot(
            formula_version=3,
            store_slug=store,
            day=day,
            period_from=day - timedelta(days=days),
            period_to=day - timedelta(days=1),
            observed_at=RUN - (RUN.date() - day) - timedelta(minutes=10),
            state="partial" if partial else "available",
            missing_dates=(WEEK.start,) if partial else (),
            products=(
                OzonBuyoutProduct(
                    article=article,
                    received=received,
                    returned=returned,
                    cancelled=cancelled,
                    unknown_cancelled=unknown,
                    percent=100 * (received - returned) / (received + cancelled)
                    if received + cancelled and not partial and not unknown
                    else None,
                ),
            ),
        )
        await self.insert(
            table_for(OzonBuyoutDailyRecord),
            store_slug=store,
            day=day.isoformat(),
            payload=snapshot.model_dump_json(),
        )

    async def cabinet_defaults(self, store, percent):
        values = OzonCabinetValues.model_validate(
            {"buyout": {"default_percent": percent}, "goals": {"target_drr_percent": 7}}
        )
        await self.insert(
            table_for(OzonCabinetRecord),
            store_slug=store,
            revision=1,
            payload=values.model_dump_json(),
            updated_at=OBSERVED.isoformat(),
            updated_by="test",
        )

    async def advertising(
        self,
        day=DAY,
        amount=0,
        *,
        store=STORE,
        article=ARTICLE,
        source=AdvertisingSource.CPC,
        finalized=True,
        at=RUN,
        includes_cpc=False,
        extra_facts=(),
    ):
        period = WEEK if day >= WEEK.start else AdvertisingPeriod(start=day, end=day)
        await AsyncAdvertisingRepository(self.db).save(
            AdvertisingSnapshot(
                store_slug=store,
                period=period,
                source=source,
                includes_cpc=includes_cpc,
                synced_at=at,
                finalized=finalized,
                facts=extra_facts
                + (
                    (
                        AdvertisingFact(
                            day=day,
                            kind={
                                AdvertisingSource.ALL_PRODUCTS: "cpo_all",
                                AdvertisingSource.SELECTED: "cpo_selected",
                            }.get(source, "cpc"),
                            amount=amount,
                            raw_type="SKU",
                            article=article,
                            allocation="direct",
                        ),
                    )
                    if amount
                    else ()
                ),
            )
        )

    async def price(self, seller, storefront, card, *, at=OBSERVED):
        observation = PriceObservation(
            product_id=2233,
            offer_id=ARTICLE,
            changes=tuple(
                PriceChange(
                    field=field,
                    value=PriceValue(
                        amount=amount,
                        currency="RUB",
                        received_at=at,
                        state="available" if amount is not None else "conflict",
                    ),
                )
                for field, amount in (
                    (OzonPriceField.SELLER, seller),
                    (OzonPriceField.BLACK, storefront),
                    (OzonPriceField.GREEN, card),
                )
            ),
        )
        await AsyncPricesRepository(self.db).save(STORE, (observation,))

    async def close_prices(self):
        await AsyncPricesRepository(self.db).close_days(STORE, RUN.replace(hour=0))

    async def margin(
        self,
        *,
        store=STORE,
        article=ARTICLE,
        at=OBSERVED,
        record_day=None,
        price=1000,
        seller_price_day=None,
        buyout=80,
        commission=300,
        storage=0,
        corrections=(),
    ):
        saved = OzonMarginSnapshot(
            store_slug=store,
            article=article,
            day=at.date(),
            observed_at=at,
            seller_price_day=seller_price_day,
            buyout_percent=buyout,
            inputs=OzonMarginInputs(
                seller_price=price,
                purchase=400,
                fulfillment=0,
                commission_amount=commission,
                logistics_amount=0,
                storage_amount=storage,
                acquiring_amount=0,
                team_amount=0,
                vat_amount=0,
                usn_amount=0,
            ),
        )
        await self.insert(
            table_for(OzonMarginDailyRecord),
            store_slug=store,
            article=article,
            day=(record_day or saved.day).isoformat(),
            observed_at=at.isoformat(),
            payload=saved.model_dump_json(),
        )
        if corrections:
            journal = OzonCalendarJournal(original=saved, source=saved, revision=2, overrides=corrections)
            await self.insert(
                records_table(),
                marketplace="OZON",
                store_slug=store,
                article=article,
                day=saved.day.isoformat(),
                revision=2,
                updated_at=RUN.isoformat(),
                payload_json=journal.model_dump_json(),
            )

    async def full_price(self, *, store, article, product_id, seller, storefront=40, card=36):
        def price(amount):
            return PriceValue(amount=amount, state="available", received_at=OBSERVED)

        await self.daily_price(
            store=store,
            article=article,
            product_id=product_id,
            values=PriceValues(
                seller_price=price(seller), black_price=price(storefront), green_price=price(card)
            ),
        )

    async def daily_price(self, *, store, article, product_id, seller=None, values=None):
        data = values or PriceValues(
            seller_price=PriceValue(amount=seller, state="available", received_at=OBSERVED)
        )
        payload = data.model_dump_json()
        await self.insert(
            table_for(OzonPriceDailyRecord),
            store_slug=store,
            offer_id=article,
            product_id=product_id,
            day=DAY.isoformat(),
            first_payload=payload,
            last_payload=payload,
            complete=int(data.complete),
            closed_at=RUN.isoformat(),
        )


class OzonProcurementRepositoryTests(ProcurementDatabaseCase):
    async def confirmed_history(self, article=ARTICLE, product_id="2233"):
        async with self.batch():
            await self.daily_price(store=STORE, article=article, product_id=product_id, seller=500)
            await self.margin(article=article)

    # Тест-кейс: положительный остаток только на ФФ.
    # allureid: e0b86020-eae0-4cf3-a474-ba79a64b8a35
    async def test_fulfillment_stock(self):
        """Тест-кейс: на ФФ одна единица, остальной активности нет.
        Ожидается совпадение выгрузки со списком «Все» с одной позицией.
        """
        # Given
        await self.confirmed_history()
        await self.product(stock=1)
        catalog = await OzonEconomicsRepository(self.db).catalog(
            STORES_OZON, stock_view=OzonStockView.ALL, today=RUN.date()
        )
        # When
        items = await self.repository().load(STORES_OZON, DAY)
        # Then
        self.assertEqual(tuple(item.product for item in items), catalog.products)
        self.assertEqual([item.product.article for item in items], [ARTICLE])

    # Тест-кейс: отменённый заказ на нижней границе окна.
    # allureid: 4890ee3e-e74a-463a-b1c9-1d538c8e47ab
    async def test_cancelled_order_on_first_day(self):
        """Тест-кейс: 25 ноября отменён единственный заказ.
        Ожидается включение товара без остатков по первому из 21 дня.
        """
        # Given
        await self.confirmed_history()
        await self.product()
        await self.orders(date(2026, 11, 25), cancelled=1)
        # When
        items = await self.repository().load(STORES_OZON, DAY)
        # Then
        self.assertEqual([(i.product.article, i.product.stock_paused) for i in items], [(ARTICLE, True)])

    # Тест-кейс: рекламный расход в первый день недели.
    # allureid: eb24d7e3-2528-4811-9440-666fca47a345
    async def test_advertising_on_first_day(self):
        """Тест-кейс: единственные 10 рублей потрачены 9 декабря.
        Ожидается включение товара без остатков и заказов.
        """
        # Given
        await self.confirmed_history()
        await self.product()
        await self.advertising(date(2026, 12, 9), 10)
        # When
        items = await self.repository().load(STORES_OZON, DAY)
        # Then
        self.assertEqual([item.product.article for item in items], [ARTICLE])

    # Тест-кейс: в пути есть поставка, заказ и реклама вне окон.
    # allureid: 703c3ac0-13a4-4e5d-922d-a748d82d12a4
    async def test_inactive_with_inbound(self):
        """Тест-кейс: 24 ноября был заказ, 8 декабря реклама, сейчас товар в пути.
        Ожидается только контрольная строка с положительным остатком.
        """
        # Given
        await self.confirmed_history("control", "2234")
        await self.product()
        await self.product(article="control", stock=1)
        await self.orders(date(2026, 11, 24))
        await self.advertising(date(2026, 12, 8), 10)
        inbound = InboundSupply(
            key="1",
            supply_id="1",
            status="IN_TRANSIT",
            status_label="",
            stage="transit",
            items=(InboundItem(article=ARTICLE, quantity=10),),
        )
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                table_for(InboundSupplySnapshotRecord)
                .insert()
                .values(
                    marketplace="OZON",
                    store_slug=STORE,
                    status="ok",
                    last_success=RUN.isoformat(),
                    payload_json=f"[{inbound.model_dump_json()}]",
                )
            )
        # When
        items = await self.repository().load(STORES_OZON, DAY)
        # Then
        self.assertEqual([item.product.article for item in items], ["control"])

    # Тест-кейс: карточка новее подтверждения остатков.
    # allureid: e9eb8d06-9681-4350-8fa5-b6e3541470ca
    async def test_stock_not_confirmed(self):
        """Тест-кейс: у обновлённой карточки остатки неизвестны.
        Ожидается сохранение позиции при нулевых заказах и рекламе.
        """
        # Given
        await self.confirmed_history()
        await self.product(confirmed=False)
        # When
        items = await self.repository().load(STORES_OZON, DAY)
        # Then
        self.assertEqual([(i.product.article, i.product.stock_paused) for i in items], [(ARTICLE, False)])

    # Тест-кейс: служебная карточка с остатками.
    # allureid: b7077e5d-0785-4a14-ac2e-cfdc7f0b400c
    async def test_service_excluded(self):
        """Тест-кейс: у служебного товара есть десять единиц.
        Ожидается отсутствие служебной позиции в результате.
        """
        # Given
        await self.confirmed_history("control", "2234")
        await self.product(service=True, stock=10)
        await self.product(article="control", stock=1)
        # When
        items = await self.repository().load(STORES_OZON, DAY)
        # Then
        self.assertEqual([item.product.article for item in items], ["control"])

    # Тест-кейс: история приостановленной карточки.
    # allureid: 9b8a47d6-b219-47fa-a24c-bc72bf1724e2
    async def test_paused_with_history(self):
        """Тест-кейс: у приостановленного товара осталась цена, дневного снимка маржи нет.
        Ожидается частичная публикация с ценой и прочерками в H–K.
        """
        # Given
        await self.product()
        await self.orders(date(2026, 12, 14))
        await self.product(article="control", stock=1)
        await self.confirmed_history("control", "2234")
        await self.price(550, 500, 480)
        await self.close_prices()
        # When
        row, control = await self.rows()
        flow = await self.schedule()
        await flow.step()
        # Then
        await flow.assert_partial(2, "missing_economics")
        self.assertEqual(flow.google.snapshot().rows[1][7:11], ["—"] * 4)
        self.assertEqual((control.offer_id, control.seller, control.buyout), ("control", 500, 80))
        self.assertEqual((row.offer_id, row.seller), (ARTICLE, 550))
        self.assertEqual((row.margin, row.roi, row.margin_percent), (None, None, None))

    # Тест-кейс: последние цены отчётного дня и скидка СПП.
    # allureid: ecee6296-0eac-43df-9ba9-6fcdeda1b45b
    async def test_last_prices_of_previous_day(self):
        """Тест-кейс: до и после последнего вчерашнего наблюдения цены отличались.
        Ожидается набор 60, 40, 36 со скидкой 33,3333 процента.
        """
        # Given
        await self.product(stock=1)
        await self.margin()
        await self.price(55, 39, 32, at=OBSERVED - timedelta(hours=1))
        await self.price(60, 40, 36)
        await self.close_prices()
        await self.price(90, 80, 70, at=RUN)
        # When
        [row] = await self.rows()
        # Then
        self.assertEqual((row.seller, row.storefront, row.card, row.coinvest), (60, 40, 36, 33.3333))

    # Тест-кейс: конфликт на витрине и новая цена сегодня.
    # allureid: 5dc8f34b-bb7a-4416-955c-3706bf162ee2
    async def test_storefront_conflict(self):
        """Тест-кейс: витринная цена за вчера конфликтует.
        Ожидается пропуск витрины и СПП при сохранённых ценах продавца и карты.
        """
        # Given
        await self.product(stock=1)
        await self.margin()
        await self.price(500, None, 380)
        await self.close_prices()
        await self.price(500, 410, 380, at=RUN)
        # When
        flow = await self.schedule()
        await flow.step()
        # Then
        await flow.assert_partial(1, "conflict", "F")
        row = flow.google.snapshot().rows[1]
        self.assertEqual((row[4], row[5], row[6], row[11]), (500, "—", 380, "—"))

    # Тест-кейс: прибыль за штуку по заказам двух схем.
    # allureid: ae487bb2-c34d-4e97-b5e5-23dd0a0eb30e
    async def test_daily_unit_economics(self):
        """Тест-кейс: пять заказов с одной отменой, выкуп 80 процентов и 200 рублей рекламы.
        Ожидается четыре выкупа и маржа 250 рублей на штуку при дневной прибыли 1 000 рублей.
        """
        # Given
        await self.product(stock=1)
        await self.orders(fbo=3, fbs=2, cancelled=1)
        await self.daily_price(store=STORE, article=ARTICLE, product_id="2233", seller=1000)
        await self.advertising(amount=200)
        await self.margin()
        # When
        [item] = await self.repository().load(STORES_OZON, DAY)
        # Then
        day = item.economics
        self.assertEqual((day.day, day.expected_buyouts, day.inputs.advertising_amount), (DAY, 4, 50))
        self.assertEqual((day.buyout_percent, day.margin, day.roi, day.margin_percent), (80, 250, 62.5, 25))
        self.assertEqual(day.profit, 1000)

    # Тест-кейс: ручная корректировка выкупа и расчётной цены за вчера.
    # allureid: 7f143173-3901-40bd-bdce-9fac19fd055d
    async def test_calendar_corrections(self):
        """Тест-кейс: исправленная цена расчёта 800 отличается от последнего наблюдения 850.
        Ожидается выкуп 60 процентов, маржа 80 рублей и маржинальность 10 процентов.
        """
        # Given
        await self.product(stock=1)
        await self.price(850, 700, 600)
        await self.close_prices()
        await self.orders(fbo=5)
        await self.margin(
            price=850,
            buyout=75,
            commission=320,
            corrections=(
                OzonCalendarOverride(field="buyout_percent", value=60),
                OzonCalendarOverride(field="seller_price", value=800),
            ),
        )
        await self.margin(at=RUN, buyout=90)
        # When
        [row] = await self.rows()
        # Then
        self.assertEqual((row.seller, row.buyout, row.margin, row.margin_percent), (850, 60, 80, 10))

    # Тест-кейс: сверка расхода после первой публикации.
    # allureid: e5e0bab7-e864-45c2-9fd2-6e8467992024
    async def test_advertising_finalization(self):
        """Тест-кейс: первый отчёт CPC предварительный, при сверке расход меняется.
        Ожидается частичный выпуск с выкупом и СПП, затем дополнение только I–K.
        """
        # Given
        async with self.batch():
            await self.product(store="tris", stock=1)
            await self.orders(store="tris", fbo=5)
            await self.margin(store="tris")
            await self.full_price(
                store="tris", article=ARTICLE, product_id="2233", seller=1000, storefront=800, card=750
            )
        await self.advertising(store="tris", amount=100, finalized=False, at=OBSERVED)
        flow = await self.schedule()
        # When
        with patch("app.ozon.tokens.has_performance_credentials", return_value=False):
            next_due = await flow.step()
        # Then
        self.assertEqual((await flow.state()).status, "partial")
        await flow.assert_partial(1, "tris", "CPC", "preliminary")
        self.assertEqual(next_due, flow.now + timedelta(minutes=1))
        row = flow.google.snapshot().rows[1]
        self.assertEqual(row[4:12], [1000, 800, 750, 80, "—", "—", "—", 20])
        flow.now += timedelta(minutes=1)
        await self.advertising(store="tris", amount=200, at=flow.now)
        await flow.step()
        await flow.assert_published(1, swaps=2)
        self.assertEqual(flow.google.snapshot().rows[1][:12], row[:8] + [250, 62.5, 25, 20])

    # Тест-кейс: источники поменялись во время сборки.
    # allureid: 99c16494-69a3-4f97-b671-ca382881f950
    async def test_revision_change(self):
        """Тест-кейс: чтение началось на одной ревизии и закончилось на другой.
        Ожидается отказ от смешанного результата, затем выдача обновлённой версии.
        """
        # Given
        await self.product(stock=1)
        await self.daily_price(store=STORE, article=ARTICLE, product_id="2233", seller=1000)
        await self.margin()
        before = ReportRevision((), None)
        after = ReportRevision((), None, stores=((STORE, "2"),))
        versions = iter((before, after, after, after))

        async def change():
            version = next(versions)
            if self.revision.await_count == 2:
                await self.product(article="new", stock=1)
            return version

        self.revision.side_effect = change
        flow = await self.schedule()
        # When
        await flow.step()
        # Then
        self.assertEqual(self.revision.await_count, 4)
        self.assertEqual([row.status for row in await flow.history()], ["success", "partial"])
        await flow.assert_partial(2)
        self.assertCountEqual([row[3] for row in flow.google.snapshot().rows[1:] if row[0]], [ARTICLE, "new"])


class ProcurementSourceChecks(ProcurementDatabaseCase):
    async def with_controls(self):
        from tests.integrations.test_ozon_procurement_sheet import ACCOUNTS

        self.controls = set()
        async with self.batch():
            for store, account, price, buyout in ACCOUNTS:
                if store != "tris":
                    await self.product(store=store, article="A-1", product_id="7001", stock=1)
                    await self.full_price(store=store, article="A-1", product_id="7001", seller=price)
                    await self.margin(store=store, article="A-1", buyout=buyout)
                    self.controls.add((account, "A-1", price, buyout))
        return await self.schedule()

    async def check_rows(self, flow, count, *reasons):
        if count:
            await flow.assert_partial(count + 6, "tris", *reasons)
        else:
            self.assertEqual((await flow.state()).status, "success")
            self.assertEqual(flow.google.swaps, 1)
        rows = [r for r in flow.google.snapshot().rows[1:] if r[0]]
        self.assertEqual(
            {(r[0], r[3], r[4], r[7]) for r in rows if r[0] != "ТРИС"},
            self.controls,
        )
        tris = [r for r in rows if r[0] == "ТРИС"]
        self.assertEqual(len(tris), count)
        return tris

    async def check_tris_catalog(self, *articles, paused=False):
        catalog = await OzonEconomicsRepository(self.db).catalog(
            STORES_OZON, stock_view=OzonStockView.ALL, today=RUN.date()
        )
        self.assertCountEqual(
            [(p.article, p.stock_paused) for p in catalog.products if p.store_slug == "tris"],
            [(article, paused) for article in articles],
        )

    async def paused(self, *articles):
        for index, article in enumerate(articles):
            await self.product(store="tris", article=article, product_id=str(7001 + index))
            await self.orders(date(2026, 12, 14), store="tris", article=article)
        await self.check_tris_catalog(*articles, paused=True)

    # Тест-кейс: все показатели пусты при наличии снимков.
    # allureid: 35308d79-77db-40c4-b3db-b4800521c54d
    async def test_empty_fields_with_saved_snapshots(self):
        """Тест-кейс: у двух товаров TOYKA за Y есть только неполные снимки без выкупа.
        Ожидается частичная публикация обоих товаров с прочерками в E–L.
        """
        # Given
        flow = await self.schedule()
        for article, product_id in (("A-1", "7001"), ("B-1", "7002")):
            await self.product(store="toyka", article=article, product_id=product_id, stock=1)
            await self.margin(store="toyka", article=article, buyout=None, commission=None)
        self.assertEqual([r[4:12] for r in await self.rows()], [(None,) * 8] * 2)
        # When
        await flow.step()
        # Then
        await flow.assert_partial(2, "missing_prices", "toyka")
        for r in flow.google.snapshot().rows[1:3]:
            self.assertEqual(r[4:12], ["—"] * 8)
        self.assertNotIn("missing_economics", (await flow.state()).error)

    # Тест-кейс: непригодные наблюдения цен.
    # allureid: afd63306-2da1-4079-adaf-3cb2e0538493
    async def test_unusable_prices(self):
        """Тест-кейс: E без суммы, F с конфликтом, G без времени.
        Ожидается различение причин при сохранённом H.
        """
        # Given
        flow = await self.with_controls()
        await self.product(store="tris", article="A-1", product_id="7001", stock=1)
        await self.margin(store="tris", article="A-1")
        await self.daily_price(
            store="tris",
            article="A-1",
            product_id="7001",
            values=PriceValues(
                seller_price=PriceValue(state="available", received_at=OBSERVED),
                black_price=PriceValue(amount=410, state="conflict", received_at=OBSERVED),
                green_price=PriceValue(amount=380, state="available"),
            ),
        )
        # When
        await flow.step()
        # Then
        [row] = await self.check_rows(flow, 1, "conflict", "missing_amount", "missing_time")
        self.assertEqual(row[4:12], ["—"] * 3 + [80] + ["—"] * 4)

    # Тест-кейс: время наблюдений вне московских суток.
    # allureid: 33c08632-aa14-47d8-8241-e3d8209c3b8c
    async def test_observations_outside_moscow_day(self):
        """Тест-кейс: E за секунду до Y, F на границе следующих суток, есть сегодняшняя цена.
        Ожидается временная E предыдущего дня и пропуски F/G.
        """
        # Given
        flow = await self.with_controls()
        await self.product(store="tris", article="A-1", product_id="7001", stock=1)
        await self.margin(store="tris", article="A-1")
        await self.daily_price(
            store="tris",
            article="A-1",
            product_id="7001",
            values=PriceValues(
                seller_price=PriceValue(
                    amount=500, state="available", received_at=datetime(2026, 12, 14, 20, 59, 59, tzinfo=UTC)
                ),
                black_price=PriceValue(
                    amount=400, state="available", received_at=datetime(2026, 12, 15, 21, tzinfo=UTC)
                ),
            ),
        )
        change = PriceChange(
            field=OzonPriceField.SELLER, value=PriceValue(amount=999, state="available", received_at=RUN)
        )
        await AsyncPricesRepository(self.db).save(
            "tris", (PriceObservation(product_id=7001, offer_id="A-1", changes=(change,)),)
        )
        # When
        await flow.step()
        # Then
        [row] = await self.check_rows(flow, 1, "wrong_day", "carried")
        self.assertEqual(row[4:12], [500, "—", "—", 80] + ["—"] * 4)

    # Тест-кейс: неполное совпадение ключей истории цен.
    # allureid: 45fb2202-992e-47de-b449-95cd08b45ee4
    async def test_price_needs_full_key(self):
        """Тест-кейс: артикул совпал с одной ценой, product_id с другой.
        Ожидается сохранение строк без подстановки чужих цен.
        """
        # Given
        flow = await self.with_controls()
        for article, product_id in (("A-1", "7001"), ("B-1", "7002")):
            await self.product(store="tris", article=article, product_id=product_id, stock=1)
            await self.margin(store="tris", article=article)
        await self.daily_price(store="tris", article="A-1", product_id="7999", seller=500)
        await self.daily_price(store="tris", article="OLD", product_id="7002", seller=500)
        # When
        await flow.step()
        # Then
        for row in await self.check_rows(flow, 2, "missing_prices"):
            self.assertEqual(row[4:12], ["—"] * 3 + [80] + ["—"] * 4)

    # Тест-кейс: данные служебного и неактивного товара.
    # allureid: ad5b969e-945f-4fed-9ab7-9bf59b3d0b87
    async def test_unselected_history_does_not_count(self):
        """Тест-кейс: история есть только у двух исключённых из «Все» товаров.
        Ожидается одна строка ТРИС с обоими отсутствующими источниками.
        """
        # Given
        flow = await self.with_controls()
        await self.product(store="tris", article="A-1", product_id="7001", stock=1)
        for article, product_id in (("SERVICE", "7002"), ("INACTIVE", "7003")):
            await self.product(
                store="tris", article=article, product_id=product_id, service=article == "SERVICE"
            )
            await self.daily_price(store="tris", article=article, product_id=product_id, seller=500)
            await self.margin(store="tris", article=article)
        await self.check_tris_catalog("A-1")
        # When
        await flow.step()
        # Then
        [row] = await self.check_rows(flow, 1, "missing_prices", "missing_economics")
        self.assertEqual(row[3:12], ["A-1"] + ["—"] * 8)

    # Тест-кейс: сохранённые снимки за пределами ключа и дня.
    # allureid: 15a60918-9e7f-470d-8872-60a61a6a79cd
    async def test_calculated_loss_without_snapshot(self):
        """Тест-кейс: за Y есть дневной убыток от рекламы, снимки относятся к чужой паре или дате.
        Ожидается частичная запись цены без выкупа и показателей прибыли.
        """
        # Given
        flow = await self.with_controls()
        await self.product(store="tris", article="A-1", product_id="7001", stock=1)
        await self.daily_price(store="tris", article="A-1", product_id="7001", seller=500)
        await self.margin(store="tris", article="A-1", at=OBSERVED - timedelta(days=1))
        await self.margin(store="tris", article="A-1", at=RUN)
        await self.margin(store="tris", article="A-1", at=RUN, record_day=DAY)
        await self.margin(store="tris", article="B-1")
        await self.advertising(store="tris", article="A-1", amount=150)
        items = await self.repository().load(STORES_OZON, DAY)
        [item] = [i for i in items if i.product.store_slug == "tris"]
        self.assertEqual((item.economics.orders, item.economics.profit), (0, -150))
        self.assertIsNone(item.economics.buyout_percent)
        # When
        await flow.step()
        # Then
        [row] = await self.check_rows(flow, 1, "missing_economics")
        self.assertEqual(row[4:12], [500] + ["—"] * 7)

    # Тест-кейс: разные подтверждения от двух товаров в выборке из ста.
    # allureid: 577781e4-a4d2-4967-9e37-e0c31a8ce3d3
    async def test_split_sources_among_hundred_products(self):
        """Тест-кейс: у A-1 только цена F в начале Y, у B-1 только скорректированный снимок.
        Ожидается публикация всех ста строк ТРИС с двумя непустыми показателями.
        """
        # Given
        flow = await self.with_controls()
        articles = ["A-1", "B-1", *(f"C-{i}" for i in range(98))]
        async with self.batch():
            for i, article in enumerate(articles):
                await self.product(store="tris", article=article, product_id=str(7001 + i), stock=1)
            await self.daily_price(
                store="tris",
                article="A-1",
                product_id="7001",
                values=PriceValues(
                    black_price=PriceValue(
                        amount=400, state="available", received_at=datetime(2026, 12, 14, 21, tzinfo=UTC)
                    )
                ),
            )
            await self.margin(
                store="tris",
                article="B-1",
                buyout=75,
                corrections=(OzonCalendarOverride(field="buyout_percent", value=60),),
            )
        # When
        await flow.step()
        # Then
        rows = await self.check_rows(flow, 100)
        self.assertCountEqual([row[3] for row in rows], articles)
        for row in rows:
            expected = ["—"] * 8
            if row[3] == "A-1":
                expected[1] = 400
            elif row[3] == "B-1":
                expected[3] = 60
            self.assertEqual(row[4:12], expected, row[3])

    # Тест-кейс: подтверждённые нули цены и выкупа.
    # allureid: c7a197aa-acc6-4e70-a565-f27c12370e26
    async def test_zero_seller_and_buyout(self):
        """Тест-кейс: только E и H известны и оба равны нулю.
        Ожидается публикация с числовыми нулями и без СПП.
        """
        # Given
        flow = await self.with_controls()
        await self.product(store="tris", article="A-1", product_id="7001", stock=1)
        await self.daily_price(store="tris", article="A-1", product_id="7001", seller=0)
        await self.margin(store="tris", article="A-1", buyout=0)
        # When
        await flow.step()
        # Then
        [row] = await self.check_rows(flow, 1)
        self.assertEqual(row[4:12], [0, "—", "—", 0, "—", "—", "—", "—"])
        for amount in (row[4], row[7]):
            self.assertIn(type(amount), (int, float))

    # Тест-кейс: цена карты в последнюю секунду дня.
    # allureid: 5cd89e52-023b-452c-a213-88311d411c90
    async def test_card_price_and_incomplete_snapshot(self):
        """Тест-кейс: за Y есть только G и снимок без выкупа и полных затрат.
        Ожидается публикация с единственным показателем G.
        """
        # Given
        flow = await self.with_controls()
        await self.product(store="tris", article="A-1", product_id="7001", stock=1)
        await self.daily_price(
            store="tris",
            article="A-1",
            product_id="7001",
            values=PriceValues(
                green_price=PriceValue(
                    amount=380, state="available", received_at=datetime(2026, 12, 15, 20, 59, 59, tzinfo=UTC)
                )
            ),
        )
        await self.margin(store="tris", article="A-1", buyout=None, commission=None)
        # When
        await flow.step()
        # Then
        [row] = await self.check_rows(flow, 1)
        self.assertEqual(row[4:12], ["—", "—", 380, "—", "—", "—", "—", "—"])

    # Тест-кейс: кабинет за пределами выборки.
    # allureid: 395bcf5d-f488-458c-bfe3-8309b91fa6bf
    async def test_empty_store_ignored(self):
        """Тест-кейс: в ТРИС только служебная и неактивная карточки.
        Ожидается публикация шести других кабинетов.
        """
        # Given
        flow = await self.with_controls()
        await self.product(store="tris", article="SERVICE", product_id="7001", service=True, stock=1)
        await self.product(store="tris", article="INACTIVE", product_id="7002")
        await self.check_tris_catalog()
        # When
        await flow.step()
        # Then
        await self.check_rows(flow, 0)

    # Тест-кейс: приостановленная карточка в полном кабинете.
    # allureid: 782828c9-4540-493a-b853-d8049cc630b6
    async def test_paused_without_history_in_complete_store(self):
        """Тест-кейс: P-1 приостановлен и без истории, A-1 подтверждает оба источника.
        Ожидается публикация двух строк без переноса данных между товарами.
        """
        # Given
        flow = await self.with_controls()
        await self.paused("P-1")
        await self.product(store="tris", article="A-1", product_id="7002", stock=1)
        await self.daily_price(store="tris", article="A-1", product_id="7002", seller=500)
        await self.margin(store="tris", article="A-1")
        # When
        await flow.step()
        # Then
        active, paused = await self.check_rows(flow, 2)
        self.assertEqual(active, ["ТРИС", 4455, 7002, "A-1", 500, "—", "—", 80] + ["—"] * 5)
        self.assertEqual(paused, ["ТРИС", 4455, 7001, "P-1"] + ["—"] * 9)

    # Тест-кейс: приостановлен весь кабинет, цены отсутствуют.
    # allureid: 9aadcfbf-f698-444e-b286-39df6f46968f
    async def test_only_paused_missing_prices(self):
        """Тест-кейс: два товара ТРИС отобраны по заказам и есть только один снимок.
        Ожидается публикация двух строк ТРИС с выкупом только у первой.
        """
        # Given
        flow = await self.with_controls()
        await self.paused("A-1", "B-1")
        await self.margin(store="tris", article="A-1")
        # When
        await flow.step()
        # Then
        first, second = await self.check_rows(flow, 2, "missing_prices", "missing_economics")
        self.assertEqual(first[4:12], ["—"] * 3 + [80] + ["—"] * 4)
        self.assertEqual(second[4:12], ["—"] * 8)

    # Тест-кейс: приостановлен весь кабинет, снимки отсутствуют.
    # allureid: bfdf65fb-4208-4a14-ad37-330ab2882763
    async def test_only_paused_missing_margin(self):
        """Тест-кейс: у единственной приостановленной карточки есть только E.
        Ожидается частичная запись только E за Y.
        """
        # Given
        flow = await self.with_controls()
        await self.paused("A-1")
        await self.daily_price(store="tris", article="A-1", product_id="7001", seller=550)
        # When
        await flow.step()
        # Then
        [row] = await self.check_rows(flow, 1, "missing_prices", "missing_economics")
        self.assertEqual(row[4:12], [550] + ["—"] * 7)

    # Тест-кейс: приостановленные товары подтверждают разные источники.
    # allureid: 6d08f1d1-0145-4eea-a906-62e2ba353089
    async def test_only_paused_split_sources(self):
        """Тест-кейс: у одной приостановленной карточки E, у второй снимок.
        Ожидается публикация обеих строк с сохранением пропусков.
        """
        # Given
        flow = await self.with_controls()
        await self.paused("A-1", "B-1")
        await self.daily_price(store="tris", article="A-1", product_id="7001", seller=550)
        await self.margin(store="tris", article="B-1")
        # When
        await flow.step()
        # Then
        first, second = await self.check_rows(flow, 2)
        self.assertEqual(first[3:12], ["A-1", 550, "—", "—", "—", "—", "—", "—", "—"])
        self.assertEqual(second[3:12], ["B-1", "—", "—", "—", 80, "—", "—", "—", "—"])

    # Тест-кейс: обязательная реклама кабинета без отобранных товаров.
    # allureid: 53852057-be68-4a6d-a6e9-0c9816cf1dbd
    async def test_pending_ads_for_empty_store(self):
        """Тест-кейс: в ТРИС нет строк и предварительный CPC за Y.
        Ожидается успех без повтора с отдельной диагностикой пустого кабинета.
        """
        # Given
        flow = await self.with_controls()
        await self.product(store="tris", article="SERVICE", service=True)
        await self.advertising(store="tris", finalized=False, at=OBSERVED)
        # When
        due = await flow.step()
        # Then
        self.assertEqual(due, flow.now + timedelta(days=1))
        await self.check_rows(flow, 0)
        state = await flow.state()
        self.assertIn("tris", state.error)
        self.assertIn("CPC", state.error)
        self.assertNotIn("missing_prices", state.error)
        self.assertNotIn("missing_economics", state.error)
        flow.now += timedelta(minutes=1)
        await self.advertising(store="tris", at=flow.now)
        await flow.step()
        self.assertEqual(len(await flow.history()), 2)
        self.assertEqual(flow.google.swaps, 1)

    # Тест-кейс: число чтений не растёт вместе с объёмом.
    # allureid: 1937bb61-603e-4689-a69b-a05ced28da32
    async def test_source_checks_use_batch_reads(self):
        """Тест-кейс: 1, 7 и 350 карточек с ценами и скорректированным выкупом у первых.
        Ожидается одинаковое число пакетных чтений цен, хранения, заказов, выкупа и рекламы.
        """
        # Given
        from app.infrastructure.async_job_repository import RUNS, SCHEDULES, STATES
        from tests.infrastructure.ozon_storage_fixture import StorageFixture

        reads = Counter()
        baseline = None

        def count_reads(conn, cursor, statement, params, context, many):
            if not statement.lower().startswith(("select", "with")):
                return
            for table in (
                "ozon_prices_daily",
                "ozon_margin_daily",
                "economics_daily",
                "ozon_procurement_prices",
                "ozon_procurement_daily",
                "ozon_buyout_daily",
                "ozon_procurement_recovery",
                "ozon_storage_daily",
                "ozon_storage_runs",
                "marketplace_stock_daily_history",
                "ozon_order_days",
                "sales_order_lines",
                "ozon_advertising_source_windows",
                "ozon_cabinet_settings",
            ):
                if table in statement:
                    reads[table] += 1

        engine = self.db.engine.sync_engine
        event.listen(engine, "before_cursor_execute", count_reads)
        self.addCleanup(event.remove, engine, "before_cursor_execute", count_reads)
        expected = {}
        for stores, size in (((STORE,), 1), (STORES_OZON, 1), (STORES_OZON, 50)):
            with self.subTest(stores=len(stores), products=size):
                if expected:
                    async with self.db.transaction(write=True) as db:
                        for table in (RUNS, STATES, SCHEDULES):
                            await db.execute(table.delete())
                flow = await self.schedule()
                for store in stores:
                    if (dict(constants.OZON_PROCUREMENT.accounts)[store], "A-0") in expected:
                        continue
                    fixture = StorageFixture(self.db, store, "A-0")
                    await fixture.coverage(DAY - timedelta(days=29), DAY - timedelta(days=22))
                    await fixture.report(DAY - timedelta(days=1), free=True)
                    await self.orders(store=store, article="A-0", fbo=0, fbs=1, amount=1000)
                    await self.buyout_snapshot(store, "A-0")
                    await self.advertising(WEEK.start, 80, store=store, article="A-0")
                async with self.batch():
                    for store in stores:
                        account = dict(constants.OZON_PROCUREMENT.accounts)[store]
                        for index in range(size):
                            article = f"A-{index}"
                            key = (account, article)
                            if key in expected:
                                continue
                            product_id = str(7001 + index)
                            await self.product(store=store, article=article, product_id=product_id, stock=1)
                            await self.full_price(
                                store=store, article=article, product_id=product_id, seller=500 + index
                            )
                            await self.margin(
                                store=store,
                                article=article,
                                buyout=75,
                                seller_price_day=DAY,
                                storage=0 if index else None,
                                corrections=(OzonCalendarOverride(field="buyout_percent", value=60),)
                                if not index
                                else (),
                            )
                            expected[key] = (500 + index, 75 if index else 60)
                # When
                reads.clear()
                await flow.step()
                # Then
                if baseline is None:
                    baseline = reads.copy()
                    self.assertTrue(reads["ozon_advertising_source_windows"])
                    self.assertTrue(reads["sales_order_lines"])
                    self.assertTrue(reads["ozon_storage_daily"])
                self.assertEqual(reads, baseline)
                await flow.assert_published(len(stores) * size)
                rows = flow.google.snapshot().rows[1:]
                self.assertEqual({(r[0], r[3]): (r[4], r[7]) for r in rows if r[0]}, expected)
                self.assertEqual(
                    [r[8:11] + r[12:] for r in rows if r[3] == "A-0"],
                    [[300, 75, 30, 10]] * len(stores),
                )

    # Тест-кейс: неполное покрытие заказов не подтверждает ноль.
    # allureid: 4b01ebd4-ccac-49fb-9ece-52a9293a6833
    async def test_unconfirmed_fbs(self):
        """Тест-кейс: есть расход, FBO закрыт, FBS за Y не подтверждён.
        Ожидается подтверждение нуля по I–K и дополнение M без замены A–L.
        """
        # Given
        await self.product(stock=1)
        await self.margin()
        await self.full_price(store=STORE, article=ARTICLE, product_id="2233", seller=60)
        await self.advertising(amount=150)
        await self.orders(WEEK.start, amount=1250)
        await self.cabinet_defaults(STORE, 80)
        c = ozon_order_days.c
        missing_fbs = (c.store_slug == STORE) & (c.day == DAY.isoformat()) & (c.scheme == "fbs")
        async with self.db.transaction(write=True) as db:
            fbs = (await db.execute(select(ozon_order_days).where(missing_fbs))).mappings().one()
            await db.execute(ozon_order_days.delete().where(missing_fbs))
        flow = await self.schedule()
        # When
        await flow.step()
        # Then
        self.assertEqual((await flow.state()).status, "partial")
        await flow.assert_partial(
            1, "products=1", f"orders_incomplete {DAY} {STORE} I,J,K", f"orders_incomplete {DAY} {STORE} M"
        )
        issued = flow.google.snapshot().rows
        self.assertEqual(issued[1][4:], [60, 40, 36, 80, "—", "—", "—", 33.3333, "—"])
        await self.insert(ozon_order_days, **fbs)
        flow.now += timedelta(minutes=1)
        await flow.step()
        await flow.assert_published(1, swaps=2)
        self.assertEqual(flow.google.snapshot().rows[1], issued[1][:12] + [15])


CPC = AdvertisingSource.CPC
SELECTED = AdvertisingSource.SELECTED
ALL_PRODUCTS = AdvertisingSource.ALL_PRODUCTS
TRIS = "tris"
TOYKA = "toyka"
CAMPAIGN_ABSENT = "Кампания не найдена"
CLOSING = RUN - timedelta(minutes=25)
LATER = RUN - timedelta(minutes=15)
INTRADAY = OBSERVED + timedelta(minutes=35)
PERIOD = AdvertisingPeriod(start=DAY, end=DAY)
CONTROL_ARTICLE = "A-1"
WINDOWS = table_for(OzonAdvertisingSourceRecord)


class ProcurementAdvertisingTests(ProcurementDatabaseCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        async with self.batch():
            for store in STORES_OZON:
                await self.product(store=store, article=CONTROL_ARTICLE, stock=1, product_id="7001")
                await self.margin(store=store, article=CONTROL_ARTICLE)
                await self.orders(store=store, article=CONTROL_ARTICLE, fbo=5, amount=1000)
                await self.buyout_snapshot(store, CONTROL_ARTICLE)
                await self.full_price(
                    store=store,
                    article=CONTROL_ARTICLE,
                    product_id="7001",
                    seller=1000,
                    storefront=800,
                    card=750,
                )

    async def clear(self, store, source):
        async with self.db.transaction(write=True) as db:
            await db.execute(
                WINDOWS.delete().where(WINDOWS.c.store_slug == store, WINDOWS.c.source == source)
            )

    async def source_error(self, store, source, error, at):
        await self.clear(store, source)
        await AsyncAdvertisingRepository(self.db).fail(
            AdvertisingSourceStatus(
                store_slug=store, source=source, period=PERIOD, state="error", attempted_at=at, error=error
            )
        )

    async def daily(self, *, at=CLOSING, error=AdvertisingError.HISTORICAL_CAMPAIGN_ABSENT):
        self.sidecar = Path(self.enterContext(TemporaryDirectory())) / "daily.sqlite"
        async with open_article_repository(self.sidecar) as daily:
            await daily.record(TOYKA, ALL_PRODUCTS, DAY, at, error=error)

    async def load_report(self, store, source, response, *, at=CLOSING):
        intraday = at.date() == DAY
        target = AdvertisingImport(period=PERIOD, source=source)
        resources = SimpleNamespace(
            database=self.db,
            advertising=AsyncAdvertisingRepository(self.db),
            catalog=SimpleNamespace(get_ozon_articles=AsyncMock(return_value=SimpleNamespace(by_sku={}))),
            http=None,
            ozon_limits=None,
        )
        client = AsyncMock()
        method = client.selected_orders if source == SELECTED else client.all_product_orders
        if isinstance(response, str):
            error = response_error(httpx.Response(404, json={"error": response}))
            method.side_effect = PerformanceApiFailure(error, 404)
        elif callable(response):
            method.side_effect = response
        else:
            method.return_value = response
        with (
            patch.object(breakdown, "datetime") as clock,
            patch.object(breakdown, "settings", SimpleNamespace(ozon_advertising_articles_today_only=False)),
            patch.object(
                breakdown, "OZON_ADVERTISING", replace(constants.OZON_ADVERTISING, intraday_sources=(source,))
            ),
            patch.object(breakdown, "import_plan", return_value=() if intraday else (target,)),
            patch.object(breakdown, "AsyncPerformanceClient", return_value=client),
            patch.object(breakdown.tokens, "has_credentials", return_value=False),
            patch.object(
                breakdown.tokens, "get_performance_credentials", side_effect=lambda name: (name, "test")
            ),
            patch.object(breakdown, "performance_identity"),
            patch.object(breakdown, "logger"),
        ):
            clock.now.side_effect = lambda tz: at.astimezone(tz)
            ok = await breakdown.sync_store(store, resources, None, intraday=intraday)
        method.assert_awaited_once_with(PERIOD)
        reports = await AsyncAdvertisingRepository(self.db).load((store,), PERIOD)
        return ok, next(item for item in reports if item.source == source)

    async def issue(self, *, pending=(), absent=(), spent=()):
        if absent:
            await self.close_previous(TOYKA, ALL_PRODUCTS)
        flow = await self.schedule()
        due = await flow.step()
        waiting = set(pending) | set(absent)
        status = "partial" if waiting else "success"
        state = await flow.state()
        self.assertEqual(state.status, status, state.error)
        self.assertEqual((await flow.history())[-1].status, status)
        self.assertEqual(flow.google.swaps, 1)
        self.assertEqual(flow.google.marker["status"], status)
        if waiting:
            self.assertEqual(due, flow.now + timedelta(seconds=60))
            self.assertEqual(state.last_success_at, flow.previous_success)
            self.assertIn(f"products={len(waiting)}", state.error)
            self.assertIn(DAY.isoformat(), state.error)
            self.assertNotIn(CONTROL_ARTICLE, state.error)
            self.assertNotIn("1000", state.error)
        else:
            self.assertEqual(due, flow.now + timedelta(days=1))
        self.assert_accounts(flow, pending=waiting, spent=spent)
        if absent:
            self.assertIn(f"advertising_pending {DAY} toyka M count=1", state.error)
            self.assertNotIn(f"advertising_pending {DAY} toyka I,J,K", state.error)
        return flow

    async def close_previous(self, store, source):
        await AsyncAdvertisingRepository(self.db).save(
            AdvertisingSnapshot(
                store_slug=store,
                source=source,
                period=AdvertisingPeriod(start=WEEK.start, end=DAY - timedelta(days=1)),
                synced_at=OBSERVED,
                finalized=True,
                includes_cpc=False,
            )
        )

    def assert_accounts(self, flow, *, pending=(), spent=()):
        rows = flow.google.read_rows("'ОзонRBM'")[1:]
        self.assertEqual(len(rows), 7)
        by_account = {row[0]: row for row in rows}
        for store, account in constants.OZON_PROCUREMENT.accounts:
            metrics = ["—"] * 3 if store in pending else [250, 62.5, 25] if store in spent else [300, 75, 30]
            drr = "—" if store in pending else 5 if store in spent else 0
            self.assertEqual(
                by_account[account],
                [account, 4455, 7001, CONTROL_ARTICLE, 1000, 800, 750, 80, *metrics, 20, drr],
            )

    async def assert_reason(self, flow, store, source, reason):
        summary = (await flow.state()).error
        self.assertTrue(
            any(store in item and source.name in item and reason in item for item in summary.split("; ")),
            summary,
        )

    # Тест-кейс: При потере ключей сохранены четыре ошибки без снимков.
    # allureid: 27125358-1934-49dd-ad69-f03eaa93c106
    async def test_errors_without_credentials(self):
        """Тест-кейс: При потере ключей сохранены четыре ошибки без снимков.
        Ожидается сводка всех четырёх источников и частичная публикация двух товаров.
        """
        # Given
        for source in (CPC, SELECTED, ALL_PRODUCTS):
            await self.source_error(TRIS, source, "performance_authentication_failed:401", CLOSING)
        await self.source_error("gogol", SELECTED, "performance_permission_denied:403", CLOSING)
        # When
        with patch("app.ozon.tokens.has_performance_credentials", return_value=False):
            flow = await self.issue(pending=(TRIS, "gogol"))
        # Then
        for source in (CPC, SELECTED, ALL_PRODUCTS):
            await self.assert_reason(flow, TRIS, source, "error")
        await self.assert_reason(flow, "gogol", SELECTED, "error")

    # Тест-кейс: После закрытия всех источников ключи недоступны.
    # allureid: 692533fb-0671-4df7-85e5-2a48ad8a8611
    async def test_credentials_lost_after_closing(self):
        """Тест-кейс: После закрытия всех источников ключи недоступны.
        Ожидается учёт подтверждённых расходов по всем семи магазинам.
        """
        # Given
        for store in STORES_OZON:
            await self.advertising(store=store, article=CONTROL_ARTICLE, amount=200)
        # When
        with patch("app.ozon.tokens.has_performance_credentials", return_value=False):
            flow = await self.issue(spent=STORES_OZON)
        # Then
        await flow.assert_published(7)

    # Тест-кейс: Старый объединённый CPC без признаков версии, показов и кликов.
    # allureid: efb17682-9031-4cb4-a51e-92c7cca8bc47
    async def test_legacy_campaigns(self):
        """Тест-кейс: Старый объединённый CPC без признаков версии, показов и кликов.
        Ожидается подтверждение расхода без отдельного CPC.
        """
        # Given
        await self.clear(TRIS, CPC)
        await self.clear(TRIS, AdvertisingSource.CAMPAIGNS)
        legacy = dict(
            store_slug=TRIS,
            source="campaigns",
            period=WEEK.model_dump(mode="json"),
            state="ready",
            attempted_at=CLOSING.isoformat(),
            snapshot=dict(
                store_slug=TRIS,
                source="campaigns",
                period=WEEK.model_dump(mode="json"),
                synced_at=CLOSING.isoformat(),
                facts=[
                    dict(
                        day=DAY.isoformat(),
                        kind="cpc",
                        amount=200,
                        raw_type="SKU",
                        article=CONTROL_ARTICLE,
                        allocation="direct",
                    )
                ],
            ),
        )
        await self.insert(
            WINDOWS,
            store_slug=TRIS,
            source="campaigns",
            period_from=WEEK.start.isoformat(),
            period_to=DAY.isoformat(),
            payload=json.dumps(legacy),
        )
        # When
        flow = await self.issue(spent=(TRIS,))
        # Then
        await flow.assert_published(7)

    # Тест-кейс: У campaigns нет включённого CPC, отдельного отчёта тоже нет.
    # allureid: 3a0fe6be-e56a-41c7-af40-89612ec6b756
    async def test_separate_cpc_required(self):
        """Тест-кейс: У campaigns нет включённого CPC, отдельного отчёта тоже нет.
        Ожидается прочерк в I–K только у ТРИС до поступления CPC.
        """
        # Given
        await self.clear(TRIS, CPC)
        # When
        flow = await self.issue(pending=(TRIS,))
        # Then
        await self.assert_reason(flow, TRIS, CPC, "not_attempted")

    # Тест-кейс: Расходы в объединённом и отдельном отчёте различны.
    # allureid: 56b3c4ea-afd9-4b91-9b87-5aef9793ddb2
    async def test_choose_latest_cpc(self):
        """Тест-кейс: Расходы в объединённом и отдельном отчёте различны.
        Ожидается учёт только более свежего расхода CPC.
        """
        # Given
        await self.advertising(
            store=TRIS,
            article=CONTROL_ARTICLE,
            source=AdvertisingSource.CAMPAIGNS,
            includes_cpc=True,
            amount=100,
            at=CLOSING - timedelta(minutes=3),
        )
        await self.advertising(store=TRIS, article=CONTROL_ARTICLE, amount=200, at=LATER)
        # When
        flow = await self.issue(spent=(TRIS,))
        # Then
        await flow.assert_published(7)

    # Тест-кейс: Выгрузка снабжения при полной марже.
    # allureid: 95b265ef-ce36-4064-8d49-8a4486a1538b
    async def test_strict_cpc_with_known_margin(self):
        """Тест-кейс: Выгрузка снабжения при полной марже.
        Ожидается частичная выгрузка I–K и M при известной прибыли.
        """
        # Given
        statuses = reports(DAY, TRIS)
        for status in statuses:
            if status.source != AdvertisingSource.CAMPAIGNS:
                facts = tuple(
                    f.model_copy(update={"article": CONTROL_ARTICLE}) if f.article else f
                    for f in status.snapshot.facts
                )
                await self.advertising(store=TRIS, source=status.source, extra_facts=facts)
        # When
        day = result(day=DAY, store=TRIS, statuses=statuses)
        flow = await self.issue(pending=(TRIS,))
        # Then
        await self.assert_reason(flow, TRIS, CPC, "unallocated")
        self.assertIn("advertising_pending", (await flow.state()).error)
        self.assertEqual(day.profit, Decimal("4547.12"))
        self.assertFalse(day.missing or day.issues)

    # Тест-кейс: Товар на паузе.
    # allureid: f0887f9e-8533-415d-a74c-6138e74b5407
    async def test_paused_without_own_spend(self):
        """Тест-кейс: Товар на паузе.
        Ожидается сохранение паузы до подтверждения полной неактивности.
        """
        # Given
        await self.product(store=TRIS, article="Z", stock=0, sku="333")
        await self.advertising(
            store=TRIS,
            extra_facts=(
                AdvertisingFact(day=DAY, kind="cpc", amount="59.94", raw_type="SKU", advertised_sku="9001"),
            ),
        )
        repo = OzonEconomicsRepository(self.db)
        # When
        working = await repo.catalog((TRIS,), stock_view=OzonStockView.WORKING, today=RUN.date())
        all_items = await repo.catalog((TRIS,), stock_view=OzonStockView.ALL, today=RUN.date())
        await self.advertising(store=TRIS, at=RUN + timedelta(seconds=1))
        empty = await repo.catalog((TRIS,), stock_view=OzonStockView.ALL, today=RUN.date())
        # Then
        self.assertEqual([p.article for p in working.products], [CONTROL_ARTICLE])
        self.assertEqual([p.article for p in all_items.products if p.stock_paused], ["Z"])
        self.assertEqual([p.article for p in empty.products], [CONTROL_ARTICLE])

    # Тест-кейс: В итоговом CPC расход привязан к товару только частично.
    # allureid: 0d980953-7eb4-41b6-8c04-fbd792af6da3
    async def test_unallocated_cpc(self):
        """Тест-кейс: В итоговом CPC расход привязан к товару только частично.
        Ожидается частичная выгрузка с прочерками до завершения распределения.
        """
        # Given
        unallocated = AdvertisingFact(
            day=DAY, kind="cpc", raw_type="SKU", article=None, advertised_sku="8877", amount=10
        )
        await self.advertising(store=TRIS, article=CONTROL_ARTICLE, amount=200, extra_facts=(unallocated,))
        # When
        flow = await self.issue(pending=(TRIS,))
        # Then
        await self.assert_reason(flow, TRIS, CPC, "unallocated")

    # Тест-кейс: Итоговый отчёт ALL_PRODUCTS вернул пустой объект.
    # allureid: aa6714bf-e49c-41e9-8c40-d72bb307f04a
    async def test_confirmed_zero(self):
        """Тест-кейс: Итоговый отчёт ALL_PRODUCTS вернул пустой объект.
        Ожидается подтверждение нулевого расхода ТРИС.
        """
        # Given
        await self.clear(TRIS, ALL_PRODUCTS)
        await self.close_previous(TRIS, ALL_PRODUCTS)
        empty = AllProductsOrdersReport.model_validate({})
        # When
        ok, status = await self.load_report(TRIS, ALL_PRODUCTS, empty)
        flow = await self.issue()
        # Then
        self.assertTrue(ok)
        self.assertEqual(status.state, "ready")
        self.assertTrue(status.snapshot.finalized)
        self.assertEqual(status.snapshot.facts, ())
        await flow.assert_published(7)

    # Тест-кейс: В дневной истории TOYKA подтверждено отсутствие кампании за Y.
    # allureid: 3a4f5b19-adce-4d56-aa4d-28eaf0291c41
    async def test_sidecar_absence(self):
        """Тест-кейс: В дневной истории TOYKA подтверждено отсутствие кампании за Y.
        Ожидается пропуск I–K без повтора по ним и ожидание недельного расхода по M.
        """
        # Given
        await self.clear(TOYKA, ALL_PRODUCTS)
        await self.daily()
        # When
        flow = await self.issue(absent=(TOYKA,))
        # Then
        await self.assert_reason(flow, TOYKA, ALL_PRODUCTS, "historical_campaign_absent")

    # Тест-кейс: В дневной истории есть только внутридневное отсутствие кампании.
    # allureid: bc0f38b5-61cc-4105-8d6b-5c445ada01fe
    async def test_sidecar_intraday(self):
        """Тест-кейс: В дневной истории есть только внутридневное отсутствие кампании.
        Ожидается повторная проверка закрытия отчётной даты.
        """
        # Given
        await self.clear(TOYKA, ALL_PRODUCTS)
        await self.daily(at=INTRADAY, error=AdvertisingError.CAMPAIGN_NOT_FOUND)
        # When
        flow = await self.issue(pending=(TOYKA,))
        # Then
        await self.assert_reason(flow, TOYKA, ALL_PRODUCTS, "unconfirmed")

    # Тест-кейс: Загрузчик при закрытии получил 404 «Кампания не найдена».
    # allureid: cdbb36e6-0571-47f2-a446-6e5fe4edcd99
    async def test_main_absence(self):
        """Тест-кейс: Загрузчик при закрытии получил 404 «Кампания не найдена».
        Ожидается сохранение подтверждения отсутствия кампании и ожидание только M после перезапуска.
        """
        # Given
        await self.clear(TOYKA, ALL_PRODUCTS)
        # When
        ok, _ = await self.load_report(TOYKA, ALL_PRODUCTS, CAMPAIGN_ABSENT)
        await self.db.close()
        [status] = await AsyncAdvertisingRepository(self.db).load((TOYKA,), PERIOD)
        # Then
        self.assertTrue(ok)
        self.assertEqual((status.state, status.error, status.snapshot), ("missing", None, None))
        self.assertTrue(status.historical_campaign_absent)
        flow = await self.issue(absent=(TOYKA,))
        await self.assert_reason(flow, TOYKA, ALL_PRODUCTS, "historical_campaign_absent")

    # Тест-кейс: Ответ ALL_PRODUCTS задерживается после записи начального состояния.
    # allureid: a31ec22d-535f-4306-9ec8-a92307d3aa15
    async def test_request_in_progress(self):
        """Тест-кейс: Ответ ALL_PRODUCTS задерживается после записи начального состояния.
        Ожидается частичная выдача до получения ответа от TOYKA.
        """
        # Given
        await self.clear(TOYKA, ALL_PRODUCTS)
        waiting = asyncio.Event()
        finish = asyncio.Event()

        async def delayed(period):
            waiting.set()
            await finish.wait()
            return AllProductsOrdersReport.model_validate({})

        # When
        async with asyncio.TaskGroup() as group:
            group.create_task(self.load_report(TOYKA, ALL_PRODUCTS, delayed, at=RUN - timedelta(minutes=1)))
            try:
                await asyncio.wait_for(waiting.wait(), timeout=10)
                flow = await self.issue(pending=(TOYKA,))
            finally:
                finish.set()
        # Then
        await self.assert_reason(flow, TOYKA, ALL_PRODUCTS, "unconfirmed")

    # Тест-кейс: В старом JSON статус missing без доказательства ответа.
    # allureid: 3e52703c-f4a0-4188-8e0f-14e31672d8f0
    async def test_legacy_missing(self):
        """Тест-кейс: В старом JSON статус missing без доказательства ответа.
        Ожидается повторная проверка TOYKA.
        """
        # Given
        await self.clear(TOYKA, ALL_PRODUCTS)
        legacy = dict(
            store_slug=TOYKA,
            source="all_products",
            period=PERIOD.model_dump(mode="json"),
            state="missing",
            attempted_at=CLOSING.isoformat(),
            error=None,
            snapshot=None,
        )
        await self.insert(
            WINDOWS,
            store_slug=TOYKA,
            source=ALL_PRODUCTS,
            period_from=DAY.isoformat(),
            period_to=DAY.isoformat(),
            payload=json.dumps(legacy),
        )
        # When
        flow = await self.issue(pending=(TOYKA,))
        # Then
        await self.assert_reason(flow, TOYKA, ALL_PRODUCTS, "unconfirmed")

    # Тест-кейс: В основной истории есть ошибка новее дневного подтверждения.
    # allureid: 3d466f18-1014-457f-a4b8-7531da7d37a8
    async def test_newer_failure(self):
        """Тест-кейс: В основной истории есть ошибка новее дневного подтверждения.
        Ожидается повторная проверка из-за ошибки TOYKA.
        """
        # Given
        await self.daily()
        await self.source_error(TOYKA, ALL_PRODUCTS, "performance_permission_denied:403", LATER)
        # When
        flow = await self.issue(pending=(TOYKA,))
        # Then
        await self.assert_reason(flow, TOYKA, ALL_PRODUCTS, "error")

    # Тест-кейс: В дневной истории есть подтверждение новее ошибки доступа.
    # allureid: 012ff954-bf1b-4fa4-8263-d6540656641e
    async def test_newer_absence(self):
        """Тест-кейс: В дневной истории есть подтверждение новее ошибки доступа.
        Ожидается неприменимость дневного расхода при ожидании недельного ДРР.
        """
        # Given
        await self.source_error(TOYKA, ALL_PRODUCTS, "performance_permission_denied:403", CLOSING)
        await self.daily(at=LATER)
        # When
        flow = await self.issue(absent=(TOYKA,))
        # Then
        await self.assert_reason(flow, TOYKA, ALL_PRODUCTS, "historical_campaign_absent")

    # Тест-кейс: После принятого снимка за Y подтверждено отсутствие кампании.
    # allureid: ef1575bd-3011-45f5-a351-d745429c831a
    async def test_stale_after_absence(self):
        """Тест-кейс: После принятого снимка за Y подтверждено отсутствие кампании.
        Ожидается повтор из-за устаревшего снимка.
        """
        # Given
        await self.advertising(
            store=TOYKA, source=ALL_PRODUCTS, article=CONTROL_ARTICLE, amount=200, at=CLOSING
        )
        # When
        await self.load_report(TOYKA, ALL_PRODUCTS, CAMPAIGN_ABSENT, at=LATER)
        flow = await self.issue(pending=(TOYKA,))
        # Then
        await self.assert_reason(flow, TOYKA, ALL_PRODUCTS, "stale")
        reports = await AsyncAdvertisingRepository(self.db).overlapping((TOYKA,), PERIOD)
        [day] = [d for d in source_days(PERIOD, reports) if d.source == ALL_PRODUCTS]
        self.assertTrue(day.stale)
        self.assertEqual(day.snapshot.facts[0].amount, 200)

    # Тест-кейс: У ТРИС тот же 404, что разрешён для TOYKA.
    # allureid: 34a150de-7621-44ca-a14c-877a04be3bc3
    async def test_wrong_store(self):
        """Тест-кейс: У ТРИС тот же 404, что разрешён для TOYKA.
        Ожидается ошибка и ожидание ALL_PRODUCTS у ТРИС.
        """
        # Given
        await self.clear(TRIS, ALL_PRODUCTS)
        # When
        ok, status = await self.load_report(TRIS, ALL_PRODUCTS, CAMPAIGN_ABSENT)
        flow = await self.issue(pending=(TRIS,))
        # Then
        self.assertFalse(ok)
        self.assertEqual(status.state, "error")
        await self.assert_reason(flow, TRIS, ALL_PRODUCTS, "error")

    # Тест-кейс: Для TOYKA получены два 404 от ALL_PRODUCTS и SELECTED.
    # allureid: 131b8a5e-894b-44bf-9afb-afc1a0fe67a0
    async def test_wrong_source(self):
        """Тест-кейс: Для TOYKA получены два 404 от ALL_PRODUCTS и SELECTED.
        Ожидается повтор из-за ошибки SELECTED.
        """
        # Given
        await self.clear(TOYKA, ALL_PRODUCTS)
        await self.clear(TOYKA, SELECTED)
        await self.load_report(TOYKA, ALL_PRODUCTS, CAMPAIGN_ABSENT)
        # When
        ok, status = await self.load_report(TOYKA, SELECTED, CAMPAIGN_ABSENT)
        flow = await self.issue(pending=(TOYKA,))
        # Then
        self.assertFalse(ok)
        self.assertEqual(status.state, "error")
        await self.assert_reason(flow, TOYKA, SELECTED, "error")
        await self.assert_reason(flow, TOYKA, ALL_PRODUCTS, "historical_campaign_absent")

    # Тест-кейс: Отчёт не найден, HTTP 404 по TOYKA.
    # allureid: f58dcc5e-aaa5-4d3a-a91b-238c5f342de0
    async def test_wrong_error(self):
        """Тест-кейс: Отчёт не найден, HTTP 404 по TOYKA.
        Ожидается сохранение ошибки и повтор проверки.
        """
        # Given
        await self.clear(TOYKA, ALL_PRODUCTS)
        # When
        ok, status = await self.load_report(TOYKA, ALL_PRODUCTS, "Отчёт не найден")
        flow = await self.issue(pending=(TOYKA,))
        # Then
        self.assertFalse(ok)
        self.assertIn("404", status.error)
        await self.assert_reason(flow, TOYKA, ALL_PRODUCTS, "error")

    # Тест-кейс: Ответ об отсутствии кампании пришёл до закрытия суток.
    # allureid: 4258cc37-0584-460f-8c55-52551e623ea1
    async def test_intraday_main(self):
        """Тест-кейс: Ответ об отсутствии кампании пришёл до закрытия суток.
        Ожидается повтор до подтверждения за завершённые сутки.
        """
        # Given
        await self.clear(TOYKA, ALL_PRODUCTS)
        # When
        ok, status = await self.load_report(TOYKA, ALL_PRODUCTS, CAMPAIGN_ABSENT, at=INTRADAY)
        flow = await self.issue(pending=(TOYKA,))
        # Then
        self.assertTrue(ok)
        self.assertEqual(status.refresh_slot, "2026-12-15T23:30:00+03:00")
        await self.assert_reason(flow, TOYKA, ALL_PRODUCTS, "unconfirmed")

    # Тест-кейс: При закрытии SELECTED в overExpenses остались 10 рублей.
    # allureid: 36dae671-5ac6-416b-a352-079edf9becd1
    async def test_unallocated_cpo(self):
        """Тест-кейс: При закрытии SELECTED в overExpenses остались 10 рублей.
        Ожидается повтор из-за неполного распределения CPO.
        """
        # Given
        await self.clear(TRIS, SELECTED)
        report = SelectedOrdersReport.model_validate({"rows": [], "overExpenses": 10})
        # When
        ok, status = await self.load_report(TRIS, SELECTED, report)
        flow = await self.issue(pending=(TRIS,))
        # Then
        self.assertTrue(ok)
        self.assertTrue(status.snapshot.finalized)
        await self.assert_reason(flow, TRIS, SELECTED, "unallocated")


def no_attempt(store, source):
    # Тест-кейс: нет попытки по одному из 21 обязательных источников.
    async def test(self):
        """Тест-кейс: у одного магазина нет попытки по одному источнику.
        Ожидается частичная запись и дополнение I–K и M после финального отчёта.
        """
        # Given
        await self.clear(store, source)
        # When
        flow = await self.issue(pending=(store,))
        # Then
        await self.assert_reason(flow, store, source, "not_attempted")
        await self.advertising(
            store=store, source=source, article=CONTROL_ARTICLE, amount=200, at=RUN + timedelta(minutes=1)
        )
        flow.now += timedelta(minutes=1)
        await flow.step()
        await flow.assert_published(7, swaps=2)
        self.assert_accounts(flow, spent=(store,))

    return test


ADVERTISING_CASES = (
    # allureid: fcb8cdd0-976c-4a5a-802b-5b93f6c167fd
    ("trusthome", CPC),
    # allureid: d0ad1387-6974-4108-8f9e-82471581d150
    ("trusthome", SELECTED),
    # allureid: 9ab7e32b-bcf4-4a70-a195-c36f1d1b0125
    ("trusthome", ALL_PRODUCTS),
    # allureid: 8c021797-62b6-4329-bd43-6915d3f7ba14
    ("rockkiddo", CPC),
    # allureid: aba94c54-4305-4390-98d6-bf397dc6c211
    ("rockkiddo", SELECTED),
    # allureid: 70831da8-a46b-4146-b081-b126e5410f1b
    ("rockkiddo", ALL_PRODUCTS),
    # allureid: 42873948-e04f-4916-b81b-4225e81760c7
    ("rimili", CPC),
    # allureid: b360d446-1971-4289-a208-4736c2dae78f
    ("rimili", SELECTED),
    # allureid: 28d79d15-d39c-4efb-8f8d-a3f09c042a07
    ("rimili", ALL_PRODUCTS),
    # allureid: 79e07441-694f-4511-98ba-a9a40628f296
    ("tris", CPC),
    # allureid: 9678bdce-de5e-460c-9a4e-4d92269a5c3c
    ("tris", SELECTED),
    # allureid: c0a5182c-dff9-4edd-97ab-44875e2e44e5
    ("tris", ALL_PRODUCTS),
    # allureid: 52d96874-c051-4798-b21d-a75326a9b2ef
    ("gogol", CPC),
    # allureid: c35f5e38-61bb-47d5-ac31-5c6e5a451b82
    ("gogol", SELECTED),
    # allureid: 74b4cbcb-759f-4c6e-9a69-e0bccd8fee73
    ("gogol", ALL_PRODUCTS),
    # allureid: 0b58b951-acd7-4dfd-9322-71f35c262efd
    ("sokoloff", CPC),
    # allureid: 45dd3cab-7b88-44b3-96a4-de6790488508
    ("sokoloff", SELECTED),
    # allureid: 17f3fa01-acce-453b-861a-626e660502e9
    ("sokoloff", ALL_PRODUCTS),
    # allureid: ae9d2a8b-d710-4621-bca0-7f56827810dd
    ("toyka", CPC),
    # allureid: f137d7ae-4220-47bd-baa0-70ab04b5a231
    ("toyka", SELECTED),
    # allureid: 57f19fd8-3572-4dab-a9eb-abe8c780d2df
    ("toyka", ALL_PRODUCTS),
)
for slug, ad_source in ADVERTISING_CASES:
    setattr(
        ProcurementAdvertisingTests, f"test_missing_{slug}_{ad_source.value}", no_attempt(slug, ad_source)
    )


class WeeklyDrrCase(ProcurementDatabaseCase):
    store = TRIS
    article = "0005"
    daily = [1000, 800, 750, 50, 300, 75, 30, 20]

    async def asyncSetUp(self):
        from tests.integrations import test_ozon_procurement_sheet as sheets

        asyncio.get_running_loop().set_debug(False)
        run = datetime(2026, 12, 28, 5, tzinfo=TIME.moscow_timezone)
        day = run.date() - timedelta(days=1)
        self.enterContext(
            patch.multiple(
                sys.modules[__name__],
                RUN=run,
                DAY=day,
                OBSERVED=run - timedelta(hours=6),
                WEEK=AdvertisingPeriod(start=day - timedelta(days=6), end=day),
            )
        )
        self.enterContext(patch.multiple(sheets, YESTERDAY=day, PREVIOUS=day - timedelta(days=1)))
        await super().asyncSetUp()
        self.flow = sheets.ScheduledSheet(self, self.db, self.repository())
        self.flow.now = run - timedelta(days=1)
        self.flow.previous_success = self.flow.now.astimezone(UTC).isoformat()
        await self.flow.setup()
        for module in ("ozon_procurement_repository", "ozon_economics_repository"):
            clock = self.enterContext(patch(f"app.infrastructure.{module}.datetime", wraps=datetime))
            clock.now.side_effect = lambda zone: self.flow.now.astimezone(zone)
        self.site = OzonEconomicsRepository(self.db)
        self.addAsyncCleanup(self.site.inbound.close)
        async with self.db.transaction(write=True) as db:
            await db.run_sync(
                OrmBase.metadata.create_all,
                tables=[
                    OrmBase.metadata.tables["unit_economics_1c_product_settings"],
                    OrmBase.metadata.tables["ozon_product_reputation"],
                ],
            )

    async def seed(self, *, fbo=1, fbs=0, amount=1000, buyout=50, seller=1000, storefront=800, **snapshot):
        async with self.batch():
            await self.product(store=self.store, article=self.article, product_id="2233", sku="7001", stock=1)
            await self.full_price(
                store=self.store,
                article=self.article,
                product_id="2233",
                seller=seller,
                storefront=storefront,
                card=750,
            )
            await self.margin(
                store=self.store, article=self.article, buyout=buyout, at=OBSERVED, seller_price_day=DAY
            )
            await self.orders(DAY, store=self.store, article=self.article, fbo=fbo, fbs=fbs, amount=amount)
            await self.buyout_snapshot(self.store, self.article, **snapshot)

    async def card(self):
        query = OzonProductsQuery(stores=(self.store,), article=self.article, period_from=DAY, period_to=DAY)
        [card] = (await self.site.products(query, DAY, True, today=RUN.date())).products
        self.assertEqual(card.calculator.advertising_week.period, WEEK)
        return card.calculator

    async def ad(self, age, amount, source=CPC, *, extra=(), at=None):
        await self.advertising(
            DAY - timedelta(days=age),
            amount,
            store=self.store,
            article=self.article,
            source=source,
            at=at or RUN,
            extra_facts=extra,
        )

    @staticmethod
    def expense(age, kind, amount, article):
        return AdvertisingFact(
            day=DAY - timedelta(days=age),
            raw_type="SKU",
            kind=kind,
            amount=amount,
            article=article,
            allocation="direct" if article else "unallocated",
        )

    def assert_row(self, drr, daily=None):
        [header, row] = self.flow.google.read_rows("'ОзонRBM'")
        self.assertEqual(header[12:], ["ДРР"])
        self.assertEqual(row[:4], [dict(constants.OZON_PROCUREMENT.accounts)[self.store], 7001, 2233, "0005"])
        self.assertEqual(row[4:12], daily if daily is not None else self.daily)
        self.assertEqual(row[12], drr)
        if drr != "—":
            self.assertIn(type(row[12]), (int, float))

    async def assert_waiting(self, reason, daily=None):
        await self.flow.assert_partial(1, "products=1", f"{reason} {DAY} {self.store} M count=1")
        self.assert_row("—", daily)
        self.assertEqual((await self.flow.state()).error.count("count="), 1)


class WeeklyDrrTests(WeeklyDrrCase):
    # Тест-кейс: CPC в начале недели, три вида CPO и баннер в конце.
    # allureid: b99b43a9-1310-4533-ac64-b597b488a0a8
    async def test_weekly_total(self):
        """Тест-кейс: CPC в начале недели, три вида CPO и баннер в конце.
        Ожидается общий ДРР 12,345%, в M число 12,35 при дневном H = 50%.
        """
        # Given
        await self.seed(fbo=0, fbs=1)
        await self.cabinet_defaults(self.store, 90)
        await self.orders(WEEK.start, store=self.store, article=self.article, amount=1500)
        await self.ad(6, 100)
        await self.ad(1, 50, SELECTED, extra=(self.expense(1, "cpo_combo", 20, self.article),))
        await self.ad(1, 25, ALL_PRODUCTS)
        await self.ad(
            1, 0, AdvertisingSource.CAMPAIGNS, extra=(self.expense(1, "banner", "51.90", self.article),)
        )
        # When
        card = await self.card()
        await self.flow.step()
        # Then
        self.assertEqual((card.turnover, card.buyout_percent), (2500, 80))
        self.assertEqual(card.advertising_week.spend, Decimal("246.90"))
        self.assertEqual(card.total_drr, Decimal("12.345"))
        self.assert_row(12.35)
        await self.flow.assert_published(1)

    # Тест-кейс: Пауза, подтверждённый ноль заказов за Y и оборот ранее.
    # allureid: a46e843d-bd36-400b-92af-aeea71dcd782
    async def test_paused(self):
        """Тест-кейс: Пауза, подтверждённый ноль заказов за Y и оборот ранее.
        Ожидается число 12,5 в M, ожидание только дневных цен и L.
        """
        # Given
        await self.product(store=TRIS, article=self.article, product_id="2233", sku="7001")
        await self.orders(DAY - timedelta(days=4), store=TRIS, article=self.article, amount=1000)
        await self.buyout_snapshot(TRIS, self.article)
        await self.buyout_snapshot(TRIS, self.article, day=DAY, received=7, cancelled=3)
        await self.ad(4, 100)
        query = OzonProductsQuery(stores=(TRIS,), period_from=WEEK.start, period_to=DAY)
        cabinet = (await OzonCabinetRepository(self.db).parameters((TRIS,), RUN.date(), RUN))[TRIS]
        reports = await AsyncAdvertisingRepository(self.db).overlapping((TRIS,), WEEK)
        reference = calculator(
            RUN.date(),
            await AsyncTurnoverRepository(self.db).load(query, today=RUN.date()),
            source_days(WEEK, reports),
            store=TRIS,
            article=self.article,
            buyout=cabinet.for_product(self.article, None, OzonProductGoals()).buyout,
            credentials_present=True,
        )
        # When
        catalog = await self.site.catalog(STORES_OZON, stock_view=OzonStockView.ALL, today=RUN.date())
        await self.flow.step()
        # Then
        self.assertEqual([(p.article, p.stock_paused) for p in catalog.products], [("0005", True)])
        self.assertEqual(reference.total_drr, Decimal("12.5"))
        await self.flow.assert_partial(1, "products=1", "missing_prices")
        self.assert_row(12.5, ["—", "—", "—", 70, "—", "—", "—", "—"])
        self.assertNotRegex((await self.flow.state()).error, r"tris [IJKM]")

    # Тест-кейс: Подтверждённое отсутствие расходов за все семь дней.
    # allureid: daf58c61-57c1-4286-b7ff-e6d136dea683
    async def test_zero_spend(self):
        """Тест-кейс: Подтверждённое отсутствие расходов за все семь дней.
        Ожидается числовой ноль без повтора.
        """
        # Given
        await self.seed(fbo=0, fbs=1)
        # When
        card = await self.card()
        due = await self.flow.step()
        # Then
        self.assertEqual((card.turnover, card.advertising_week.spend, card.total_drr), (1000, 0, 0))
        self.assert_row(0)
        await self.flow.assert_published(1)
        self.assertEqual(due, RUN + timedelta(days=1))

    # Тест-кейс: У товара есть CPC, но нет ни одного заказа недели.
    # allureid: 8f744f99-2ec9-4088-8ff1-47a12794cb61
    async def test_zero_turnover(self):
        """Тест-кейс: У товара есть CPC, но нет ни одного заказа недели.
        Ожидается прочерк без ожидания по M и I–K.
        """
        # Given
        await self.seed(fbo=0)
        await self.ad(5, 100)
        # When
        card = await self.card()
        due = await self.flow.step()
        # Then
        self.assertEqual((card.turnover, card.advertising_week.spend, card.total_drr), (0, 100, None))
        self.assert_row("—", [1000, 800, 750, 50, "—", "—", "—", 20])
        await self.flow.assert_published(1)
        self.assertEqual(due, RUN + timedelta(days=1))

    # Тест-кейс: Возвращена единственная полученная штука, подстановки нет.
    # allureid: 1211aaf4-4810-49d3-9d7d-b56659124176
    async def test_zero_buyout(self):
        """Тест-кейс: Возвращена единственная полученная штука, подстановки нет.
        Ожидается прочерк M при нулевом выкупе D, показатели за Y сохраняются.
        """
        # Given
        await self.seed(received=1, cancelled=0, returned=1)
        await self.ad(5, 100)
        # When
        card = await self.card()
        await self.flow.step()
        # Then
        self.assertEqual((card.turnover, card.buyout_percent, card.total_drr), (1000, 0, None))
        self.assertFalse(card.buyout.default_applied)
        self.assert_row("—")
        await self.flow.assert_published(1)

    # Тест-кейс: Завершённых исходов нет, кабинет задаёт выкуп 75%.
    # allureid: 7776313c-aa8d-4c63-b2d2-68ba61e4c97a
    async def test_cabinet_default(self):
        """Тест-кейс: Завершённых исходов нет, кабинет задаёт выкуп 75%.
        Ожидается общий ДРР 10% по выкупу кабинета, дневной H остаётся 50%.
        """
        # Given
        await self.seed(fbs=1, received=0, cancelled=0)
        await self.cabinet_defaults(TRIS, 75)
        await self.ad(4, 150)
        # When
        card = await self.card()
        await self.flow.step()
        # Then
        self.assertTrue(card.buyout.default_applied)
        self.assertIsNone(card.buyout.actual_percent)
        self.assertEqual((card.turnover, card.buyout_percent, card.total_drr), (2000, 75, 10))
        self.assert_row(10)
        await self.flow.assert_published(1)

    # Тест-кейс: Вместо 30 суток есть лишь 14, подстановка не задана.
    # allureid: 4938b5db-a377-496d-bf61-7f3fcf95711b
    async def test_obsolete_buyout(self):
        """Тест-кейс: Вместо 30 суток есть лишь 14, подстановка не задана.
        Ожидается ожидание выкупа только по M без использования H.
        """
        # Given
        await self.seed(fbo=0, fbs=1, days=14)
        await self.ad(3, 80)
        # When
        card = await self.card()
        due = await self.flow.step()
        # Then
        self.assertEqual((card.turnover, card.buyout_percent, card.total_drr), (1000, None, None))
        await self.assert_waiting("missing_buyout")
        self.assertEqual(due, RUN + timedelta(seconds=60))

    # Тест-кейс: Ранняя, поздняя и неизвестная стадии отмен.
    # allureid: e4fe4570-9008-4bd1-b8a4-b2fa2fd32e5a
    async def test_cancellation_stages(self):
        """Тест-кейс: Ранняя, поздняя и неизвестная стадии отмен.
        Ожидается учёт 300 ₽ поздней отмены и полный ДРР по подтверждённым исходам.
        """
        # Given
        await self.seed(unknown=1)
        await self.cabinet_defaults(TRIS, 90)
        day = DAY - timedelta(days=2)
        for amount, after in ((200, False), (300, True), (100, None)):
            await self.insert(
                table_for(SalesOrderLineRecord),
                store_slug=TRIS,
                marketplace="OZON",
                article=self.article,
                order_key=str(amount),
                line_key="line",
                scheme="fbo" if after is None else "fbs",
                ordered_at=f"{day}T12:00:00+03:00",
                synced_at=RUN.isoformat(),
                quantity=1,
                cancelled_quantity=1,
                order_amount=amount,
                cancelled_amount=amount,
                raw_json=json.dumps({"cancellation": {"cancelled_after_ship": after}}),
            )
        await self.ad(2, 104)
        # When
        card = await self.card()
        await self.flow.step()
        # Then
        self.assertEqual(card.buyout.unknown_cancelled, 1)
        self.assertFalse(card.buyout.default_applied)
        self.assertFalse(card.advertising_week.complete)
        self.assertEqual((card.turnover, card.buyout_percent, card.total_drr), (1300, 80, 10))
        self.assert_row(10)
        await self.flow.assert_published(1)

    # Тест-кейс: Стадия и сумма отмены неизвестны в агрегате за Y−2.
    # allureid: a1599d52-ec65-4451-83b2-4a760f5e36db
    async def test_missing_cancellation_amount(self):
        """Тест-кейс: Стадия и сумма отмены неизвестны в агрегате за Y−2.
        Ожидается отсутствие ТО и M, остальные показатели дневной строки неизменны.
        """
        # Given
        await self.seed(fbo=0, fbs=1, unknown=1)
        day = DAY - timedelta(days=2)
        await self.orders(day, store=TRIS, article=self.article, cancelled=1, amount=300)
        await self.ad(2, 80)
        read_source = AsyncTurnoverRepository.read

        async def missing_amount(repository, query, **kwargs):
            source = await read_source(repository, query, **kwargs)
            return replace(
                source,
                amounts=tuple(
                    row.model_copy(update={"unknown_cancelled_amount": None}) if row.day == day else row
                    for row in source.amounts
                ),
            )

        # When
        with patch.object(AsyncTurnoverRepository, "read", missing_amount):
            card = await self.card()
            await self.flow.step()
        # Then
        self.assertEqual((card.turnover, card.buyout_percent, card.total_drr), (None, 80, None))
        await self.assert_waiting("orders_incomplete")

    # Тест-кейс: Не закрыт FBS за первый день недели.
    # allureid: 3c1096b9-e75f-44df-b775-b5d593d6bca5
    async def test_incomplete_orders(self):
        """Тест-кейс: Не закрыт FBS за первый день недели.
        Ожидается ожидание заказов только по M при полном расчёте дня Y.
        """
        # Given
        await self.seed(fbo=2, partial=True)
        await self.cabinet_defaults(TRIS, 80)
        await self.ad(5, 160)
        c = ozon_order_days.c
        async with self.db.transaction(write=True) as db:
            await db.execute(
                ozon_order_days.delete().where(
                    c.store_slug == TRIS, c.day == WEEK.start.isoformat(), c.scheme == "fbs"
                )
            )
        control = build_table(DAY, await self.repository().load(STORES_OZON, DAY))
        failed = OzonOrderDayState(
            store_slug=TRIS,
            scheme="fbs",
            day=WEEK.start,
            listed=False,
            finalized=False,
            ok=False,
            attempted_at=RUN,
        )
        await self.insert(
            ozon_order_days,
            store_slug=TRIS,
            day=WEEK.start.isoformat(),
            scheme="fbs",
            payload=failed.model_dump_json(),
        )
        await self.insert(
            table_for(SalesSyncStateRecord),
            store_slug=TRIS,
            marketplace="OZON",
            ok=0,
            last_attempt_at=RUN.isoformat(),
            error="sync failed",
        )
        # When
        card = await self.card()
        await self.flow.step()
        # Then
        self.assertEqual((card.turnover, card.buyout_percent, card.total_drr), (None, 80, None))
        self.assertEqual(card.advertising_week.missing_dates, (WEEK.start,))
        self.assertEqual(card.advertising_week.spend, 160)
        self.assertEqual(list(control.rows[0][4:12]), self.daily)
        await self.assert_waiting("orders_incomplete")
        self.assertEqual((await self.flow.state()).error, control.summary)

        async with self.db.transaction(write=True) as db:
            failed_today = failed.model_copy(update={"day": DAY, "listed": True, "finalized": True})
            await db.execute(
                ozon_order_days.update()
                .where(c.store_slug == TRIS, c.day == DAY.isoformat(), c.scheme == "fbs")
                .values(payload=failed_today.model_dump_json())
            )
        sync = table_for(SalesSyncStateRecord)
        for ok in (0, 1):
            with self.subTest(store_ok=ok):
                async with self.db.transaction(write=True) as db:
                    await db.execute(
                        sync.update()
                        .where(sync.c.store_slug == TRIS, sync.c.marketplace == "OZON")
                        .values(ok=ok, error=None if ok else "sync failed")
                    )
                incomplete = build_table(DAY, await self.repository().load(STORES_OZON, DAY))
                self.assertEqual(incomplete.rows[0][8:11], (None, None, None))
                self.assertIn(f"orders_incomplete {DAY} {TRIS} I,J,K count=1", incomplete.summary)

    # Тест-кейс: Устранено отсутствие привязки CPC за Y−1.
    # allureid: 9e2b7148-1733-4f9d-8c04-c08e985beb3c
    async def test_supplement_cpc(self):
        """Тест-кейс: Устранено отсутствие привязки CPC за Y−1.
        Ожидается дополнение только M и переход к полному выпуску за тот же Y.
        """
        # Given
        await self.seed(fbo=2)
        await self.ad(3, 120, SELECTED)
        await self.ad(1, 0, extra=(self.expense(1, "cpc", 40, None),))
        # When
        first = await self.card()
        due = await self.flow.step()
        previous_row = self.flow.google.snapshot().rows[1]
        # Then
        self.assertIsNone(first.total_drr)
        self.assertEqual(due, RUN + timedelta(seconds=60))
        await self.assert_waiting("advertising_pending")
        self.flow.now = due
        await self.ad(1, 40, at=due)
        self.assertEqual((await self.card()).total_drr, 10)
        self.assertEqual(await self.flow.step(), RUN + timedelta(days=1))
        await self.flow.assert_published(1, swaps=2)
        self.assertEqual(self.flow.google.snapshot().rows[1], previous_row[:12] + [10])
        self.assertEqual([row.status for row in await self.flow.history()], ["success", "partial", "success"])

    # Тест-кейс: Баннеры товара, чужой и без привязки при неподдерживаемом VK.
    # allureid: 3b2b39c6-9ca9-4351-865d-6a5005fbd5e3
    async def test_banner(self):
        """Тест-кейс: Баннеры товара, чужой и без привязки при неподдерживаемом VK.
        Ожидается учёт 16 ₽ баннера своего товара и ДРР 12%.
        """
        # Given
        await self.seed()
        await self.ad(3, 60)
        await self.ad(3, 20, SELECTED)
        await AsyncAdvertisingRepository(self.db).save(
            AdvertisingSnapshot(
                store_slug=TRIS,
                source=AdvertisingSource.CAMPAIGNS,
                period=WEEK,
                synced_at=RUN,
                includes_cpc=False,
                finalized=True,
                unavailable_kinds=("vk",),
                facts=tuple(
                    self.expense(3, "banner", amount, key)
                    for amount, key in ((16, self.article), (30, None), (40, "other"))
                ),
            )
        )
        # When
        card = await self.card()
        await self.flow.step()
        # Then
        self.assertTrue(card.advertising_week.other_incomplete)
        self.assertEqual((card.other_spend, card.advertising_week.spend, card.total_drr), (16, 96, 12))
        self.assert_row(12)
        await self.flow.assert_published(1)

    # Тест-кейс: Расход больше ожидаемого оборота.
    # allureid: 2cf47bbc-f762-4061-8a51-6a5fb855eed6
    async def test_above_100(self):
        """Тест-кейс: Расход больше ожидаемого оборота.
        Ожидается число 120 в M при расчётной цене Y, отличной от суммы заказа.
        """
        # Given
        await self.seed(fbo=0, fbs=1, amount=200, received=1)
        await self.ad(4, 120)
        # When
        card = await self.card()
        await self.flow.step()
        # Then
        self.assertEqual((card.turnover, card.buyout_percent, card.total_drr), (200, 50, 120))
        self.assert_row(120)
        await self.flow.assert_published(1)

    # Тест-кейс: У TOYKA за Y−1 подтверждено отсутствие кампании без принятого отчёта.
    # allureid: e30d3b5a-af52-4d8e-a864-31cf5de43526
    async def test_toyka_yesterday(self):
        """Тест-кейс: У TOYKA за Y−1 подтверждено отсутствие кампании без принятого отчёта.
        Ожидается ожидание CPO_ALL только по M при полной экономике Y.
        """
        # Given
        self.store = TOYKA
        await self.seed()
        await self.ad(3, 80)
        missing = DAY - timedelta(days=1)
        async with self.db.transaction(write=True) as db:
            await db.execute(
                WINDOWS.delete().where(WINDOWS.c.store_slug == TOYKA, WINDOWS.c.source == ALL_PRODUCTS)
            )
        repo = AsyncAdvertisingRepository(self.db)
        for period in (
            AdvertisingPeriod(start=WEEK.start, end=missing - timedelta(days=1)),
            AdvertisingPeriod(start=DAY, end=DAY),
        ):
            await repo.save(
                AdvertisingSnapshot(
                    store_slug=TOYKA, source=ALL_PRODUCTS, period=period, synced_at=RUN, finalized=True
                )
            )
        await repo.fail(
            AdvertisingSourceStatus(
                store_slug=TOYKA,
                source=ALL_PRODUCTS,
                period=AdvertisingPeriod(start=missing, end=missing),
                state="missing",
                historical_campaign_absent=True,
                attempted_at=RUN - timedelta(days=1),
            )
        )
        # When
        card = await self.card()
        await self.flow.step()
        # Then
        self.assertEqual(card.turnover, 1000)
        self.assertIsNone(card.order_spend)
        self.assertIsNone(card.total_drr)
        await self.assert_waiting("advertising_pending")

    # Тест-кейс: В недельном окне ошибка обновления после принятого CPC.
    # allureid: 12fa1f31-a54d-4a59-9206-4f8d79fa4780
    async def test_stale_weekly_cpc(self):
        """Тест-кейс: В недельном окне ошибка обновления после принятого CPC.
        Ожидается ожидание M без переноса ошибки на день Y.
        """
        # Given
        await self.seed(buyout=80)
        age = 4
        day = DAY - timedelta(days=age)
        await self.ad(age, 80)
        self.assertEqual((await self.card()).total_drr, 10)
        await AsyncAdvertisingRepository(self.db).fail(
            AdvertisingSourceStatus(
                store_slug=TRIS,
                source=CPC,
                period=AdvertisingPeriod(start=day, end=day),
                state="error",
                attempted_at=RUN + timedelta(seconds=1),
                error="update_failed",
            )
        )
        # When
        card = await self.card()
        await self.flow.step()
        # Then
        self.assertIsNone(card.total_drr)
        self.assertIn(day, card.advertising_week.partial_dates)
        await self.assert_waiting("advertising_pending", [1000, 800, 750, 80, 300, 75, 30, 20])

    # Тест-кейс: Смена недельной рекламы при чтении, затем новое подтверждение цены.
    # allureid: 087ca35b-314e-4b4c-8840-7725e128b86d
    async def test_week_changed(self):
        """Тест-кейс: Смена недельной рекламы при чтении, затем новое подтверждение цены.
        Ожидается единственная публикация второй согласованной пары F и M.
        """
        # Given
        await self.seed(seller=500, storefront=400)
        await self.ad(3, 80)
        self.assertEqual((await self.card()).total_drr, 10)
        revision = OzonListRevisionReader(self.db, None)
        versions = []

        async def change_before_check():
            if len(versions) == 1:
                await self.ad(3, 120, at=RUN + timedelta(seconds=1))
            elif len(versions) == 2:
                async with self.db.transaction(write=True) as db:
                    await db.execute(table_for(OzonPriceDailyRecord).delete())
                await self.full_price(
                    store=TRIS, article=self.article, product_id="2233", seller=500, storefront=450, card=750
                )
            versions.append(await revision())
            return versions[-1]

        self.revision.side_effect = change_before_check
        # When
        due = await self.flow.step()
        # Then
        self.assertEqual(len(versions), 4)
        self.assertNotEqual(versions[0], versions[1])
        self.assertEqual(versions[2], versions[3])
        self.assertEqual((await self.card()).total_drr, 15)
        self.assert_row(15, [500, 450, 750, 50, 300, 75, 30, 10])
        self.assertEqual([row.status for row in await self.flow.history()], ["success", "success"])
        self.assertIn("rereads=1", (await self.flow.state()).error)
        self.assertEqual(self.flow.google.swaps, 1)
        self.assertEqual(due, RUN + timedelta(days=1))

    # Тест-кейс: Сбой чтения рекламы до начала дня Y.
    # allureid: 3a9c32a7-0b0f-4ed9-9e5a-13f749678762
    async def test_week_unavailable(self):
        """Тест-кейс: Сбой чтения рекламы до начала дня Y.
        Ожидается технический отказ без раскрытия данных и изменения прошлой публикации.
        """
        # Given
        await self.seed()
        read = AsyncAdvertisingRepository.overlapping
        previous = self.flow.google.publications.versions.copy()

        async def fail_week(repo, stores, period, **options):
            if period.start < DAY:
                raise OSError("sensitive 11950.52 test-secret")
            return await read(repo, stores, period, **options)

        # When
        with patch.object(AsyncAdvertisingRepository, "overlapping", fail_week):
            due = await self.flow.step()
        # Then
        await self.flow.assert_blocked(f"source_unavailable {DAY} OSError")
        self.assertEqual(self.flow.google.publications.versions, previous)
        self.assertEqual([row.status for row in await self.flow.history()], ["success", "error"])
        self.assertEqual(due, RUN + timedelta(seconds=60))

    # Тест-кейс: Семь кабинетов, паузы на границе активности и смена каталога между попытками.
    # allureid: 764beaf2-8d96-4b20-b094-affc38201cbc
    async def test_first_publication_catalog(self):
        """Тест-кейс: Семь кабинетов, паузы на границе активности и смена каталога между попытками.
        Ожидается ровно девять пар из «Все», неизменный повтор и новый отбор на следующий день.
        """
        # Given
        from app.config import settings
        from app.dto.identity import User
        from tests.infrastructure.ozon_storage_fixture import StorageFixture
        from tests.web.ozon_stock_fixture import stock_app

        accounts = {label: store for store, label in constants.OZON_PROCUREMENT.accounts}
        expected = []
        async with self.batch():
            for index, (store, _) in enumerate(constants.OZON_PROCUREMENT.accounts, 1):
                await self.product(
                    store=store, article="0005", stock=1, sku=str(7000 + index), product_id=str(2000 + index)
                )
                expected.append((store, "0005", 7000 + index, 2000 + index))
            for index, key in enumerate(("P", "Q", "R"), 8):
                await self.product(
                    store=TRIS, article=key, sku=str(7000 + index), product_id=str(2000 + index)
                )
                if key != "R":
                    expected.append((TRIS, key, 7000 + index, 2000 + index))
            await self.product(store=TRIS, article="S", stock=1, service=True)
            await self.orders(date(2026, 12, 7), store=TRIS, article="P", cancelled=1)
            await self.orders(date(2026, 12, 6), store=TRIS, article="R")
        await self.advertising(date(2026, 12, 20), 1, store=TRIS, article="R", at=RUN)
        await self.advertising(WEEK.start, 1, store=TRIS, article="Q", at=RUN)

        config = settings.model_copy(
            update={"economics_preview_enabled": True, "ozon_advertising_daily_path": None}
        )
        self.enterContext(patch("app.access.economics_preview.settings", config))
        self.enterContext(patch("app.web.routers.ozon_economics.settings", config))
        user = User(id=1, full_name="Fixture", login="fixture", created_at=RUN)
        app = stock_app(config, SimpleNamespace(user_for_token=lambda token: user))
        app.state.async_resources = SimpleNamespace(database=self.db)
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
            cookies={"paketa_session": "fixture"},
            headers={"Accept-Encoding": "identity"},
        )
        self.addAsyncCleanup(client.aclose)

        async def website():
            response = await client.get("/api/unit-economics-1c/ozon/catalog?stock=all")
            self.assertEqual(response.status_code, 200)
            return sorted(
                (p["store_slug"], p["article"], int(p["mp_sku"]), int(p["mp_product_id"]))
                for p in response.json()["products"]
            )

        def published():
            return [(accounts[r[0]], r[3], r[1], r[2]) for r in self.flow.google.read_rows("'ОзонRBM'")[1:]]

        full = await self.site.catalog(
            STORES_OZON, stock_view=OzonStockView.ALL, today=RUN.date(), omit_inactive=False
        )
        self.assertCountEqual([p.article for p in full.products], ["0005"] * 7 + ["P", "Q", "R"])
        first = await website()
        prepared = await self.repository().load(STORES_OZON, DAY)
        # When
        await self.flow.step()
        # Then
        self.assertEqual(first, sorted(expected))
        self.assertEqual(
            sorted(
                (p.product.store_slug, p.product.article, int(p.product.mp_sku), int(p.product.mp_product_id))
                for p in prepared
            ),
            first,
        )
        self.assertEqual(published(), first)
        await self.flow.assert_partial(9, "missing_prices")
        async with self.db.transaction(write=True) as db:
            stock = table_for(StockItemRecord)
            await db.execute(stock.delete().where(stock.c.store_slug == TRIS, stock.c.article == "P"))
        await self.product(store=TRIS, article="5", stock=1, sku="7011", product_id="2011")
        self.flow.now += timedelta(minutes=1)
        await self.flow.step()
        self.assertEqual(published(), first)
        self.flow.now += timedelta(days=1, minutes=-1)
        await StorageFixture(self.db, TRIS).coverage(RUN.date(), RUN.date())
        for source in AdvertisingSource:
            await AsyncAdvertisingRepository(self.db).save(
                AdvertisingSnapshot(
                    store_slug=TRIS,
                    source=source,
                    period=AdvertisingPeriod(start=DAY, end=RUN.date()),
                    includes_cpc=False,
                    finalized=True,
                    synced_at=self.flow.now,
                    facts=(self.expense(0, "cpc", 1, "Q"),) if source == CPC else (),
                )
            )
        expected.remove((TRIS, "P", 7008, 2008))
        expected.append((TRIS, "5", 7011, 2011))
        self.assertEqual(await website(), sorted(expected))
        await self.flow.step()
        self.assertEqual(published(), sorted(expected))


class ChangesDuringRead(ProcurementDatabaseCase):
    async def export_changed(self, change):
        await self.product(stock=1)
        await self.full_price(store=STORE, article=ARTICLE, product_id="2233", seller=1000)
        flow = await self.schedule()

        async def change_on_read():
            if self.revision.await_count == 2:
                await change()
            return ReportRevision((), None, stores=((STORE, str(min(2, self.revision.await_count))),))

        self.revision.side_effect = change_on_read
        await flow.step()
        self.assertEqual(self.revision.await_count, 4)
        self.assertEqual(flow.google.swaps, 1)
        self.assertEqual((await flow.state()).status, "success")
        return flow.google.snapshot().rows[1]

    # Тест-кейс: Изменение заказов
    # allureid: c9b90e97-b50d-4a73-9352-22a70854e464
    async def test_orders(self):
        """Тест-кейс: Изменение заказов.
        Ожидается следующий результат. Сохранён контроль заказов, в выпуске применимы I–K
        """
        # Given
        await self.margin()
        await self.advertising(amount=200)
        # When
        row = await self.export_changed(lambda: self.orders(fbo=3, fbs=2, cancelled=1))
        # Then
        self.assertEqual(row[7:11], [80, 250, 62.5, 25])

    # Тест-кейс: Изменение дневной рекламы
    # allureid: a084c2cb-dfe2-4213-8b67-512f82873101
    async def test_cpc(self):
        """Тест-кейс: Изменение дневной рекламы.
        Ожидается следующий результат. Повтор использует правильный источник дня
        """
        # Given
        from app.ozon.advertising_article_days import ArticleAmounts, ArticleDay, DayContext

        await self.margin()
        await self.orders(fbo=5)
        await self.advertising(amount=0, finalized=False, at=OBSERVED)
        self.sidecar = Path(self.enterContext(TemporaryDirectory())) / "daily.sqlite"

        async def close_cpc():
            async with open_article_repository(self.sidecar) as daily:
                await daily.record(
                    STORE,
                    AdvertisingSource.CPC,
                    DAY,
                    RUN + timedelta(minutes=1),
                    data=ArticleDay(
                        day=DAY,
                        articles={ARTICLE: ArticleAmounts(spend_kopecks=20000)},
                        source_rows=1,
                        context=DayContext(
                            period=PERIOD,
                            traffic_collected=False,
                            campaign_id=None,
                            finalized=True,
                            corrections=(),
                        ),
                    ),
                )

        # When
        row = await self.export_changed(close_cpc)
        # Then
        self.assertEqual(row[7:11], [80, 250, 62.5, 25])

    # Тест-кейс: Изменение правки
    # allureid: 9ec6a0df-adac-47ab-bf64-5c62f835d32a
    async def test_correction(self):
        """Тест-кейс: Изменение правки.
        Ожидается следующий результат. На стабильной ревизии H = 0, I–K неприменимы
        """
        # Given
        await self.margin(buyout=75, corrections=(OzonCalendarOverride(field="buyout_percent", value=75),))
        await self.orders(fbo=5)

        async def correct():
            table = records_table()
            async with self.db.transaction(write=True) as conn:
                old = OzonCalendarJournal.model_validate_json(await conn.scalar(select(table.c.payload_json)))
                new = old.model_copy(
                    update={
                        "overrides": (OzonCalendarOverride(field="buyout_percent", value=0),),
                        "revision": 3,
                    }
                )
                await conn.execute(table.update().values(payload_json=new.model_dump_json(), revision=3))

        # When
        row = await self.export_changed(correct)
        # Then
        self.assertEqual(row[7:11], [0, "—", "—", "—"])
