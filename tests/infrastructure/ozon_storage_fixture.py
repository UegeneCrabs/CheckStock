from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from app.core.constants import TIME, AdvertisingSource
from app.dto.orders import OzonOrderDayState
from app.dto.ozon_advertising import AdvertisingFact, AdvertisingPeriod, AdvertisingSnapshot
from app.dto.ozon_cabinet import OzonFboCostBasis
from app.dto.ozon_margin import OzonMarginInputs, OzonMarginSnapshot
from app.dto.ozon_storage import StorageEvidence, StoragePeriod, StorageReport, StorageRow
from app.infrastructure.async_advertising_repository import AsyncAdvertisingRepository
from app.infrastructure.async_database import table_for
from app.infrastructure.async_storage_repository import AsyncStorageRepository
from app.infrastructure.economics_coverage_orm import ozon_order_days
from app.infrastructure.orm import (
    FulfillmentStockRecord,
    MarketplaceStockDailyHistoryRecord,
    SalesOrderLineRecord,
    StockItemRecord,
)
from app.infrastructure.ozon_margin_orm import OzonMarginDailyRecord
from app.ozon.storage_normalizer import normalize


def stamp(day, clock="12:00"):
    return datetime.fromisoformat(f"{day}T{clock}:00").replace(tzinfo=TIME.moscow_timezone)


class StorageFixture:
    def __init__(self, db, store="trusthome", article="X"):
        self.db = db
        self.store = store
        self.article = article

    async def product(self):
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                table_for(FulfillmentStockRecord)
                .insert()
                .values(
                    store_slug=self.store,
                    marketplace="OZON",
                    article=self.article,
                    fulfillment="ff",
                    quantity=5,
                )
            )
            return await conn.scalar(
                table_for(StockItemRecord)
                .insert()
                .values(
                    store_slug=self.store,
                    marketplace="OZON",
                    article=self.article,
                    name=self.article,
                    mp_product_id="124" if self.article == "Y" else "123",
                    mp_sku="102" if self.article == "Y" else "101",
                    barcode=self.article,
                )
                .returning(StockItemRecord.id)
            )

    async def stock(self, day):
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                table_for(MarketplaceStockDailyHistoryRecord)
                .insert()
                .values(
                    store_slug=self.store,
                    marketplace="OZON",
                    article=self.article,
                    scheme="fbs",
                    day=day.isoformat(),
                    quantity=1,
                    captured_at=stamp(day).isoformat(),
                )
            )

    async def order(self, day, scheme="fbs", quantity=4, *, cancelled=0, sold=0, clock="12:00"):
        at = stamp(day, clock).isoformat()
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                table_for(SalesOrderLineRecord)
                .insert()
                .values(
                    store_slug=self.store,
                    marketplace="OZON",
                    article=self.article,
                    order_key=uuid4().hex,
                    line_key="101",
                    scheme=scheme,
                    ordered_at=at,
                    synced_at=at,
                    quantity=quantity,
                    order_amount=1000 * quantity,
                    sold_quantity=sold,
                    sold_at=at if sold else None,
                    cancelled_quantity=cancelled,
                    cancelled_amount=1000 * cancelled,
                    raw_json='{"cancellation":{"cancelled_after_ship":false,"cancel_reason_id":1}}',
                )
            )

    async def coverage(self, start, end, *, today=None, missing=(), failed=(), opened=()):
        records = []
        for offset in range((end - start).days + 1):
            day = start + timedelta(days=offset)
            for scheme in ("fbo", "fbs"):
                if (day, scheme) in missing:
                    continue
                state = OzonOrderDayState(
                    store_slug=self.store,
                    day=day,
                    scheme=scheme,
                    listed=True,
                    ok=(day, scheme) not in failed,
                    finalized=day != today and (day, scheme) not in opened,
                    attempted_at=stamp(day, "00:12" if day == today else "23:59"),
                )
                records.append(
                    dict(
                        store_slug=self.store,
                        day=day.isoformat(),
                        scheme=scheme,
                        payload=state.model_dump_json(),
                    )
                )
        async with self.db.transaction(write=True) as conn:
            await conn.execute(ozon_order_days.insert(), records)

    async def report(
        self,
        day,
        *,
        charges=(),
        partial=False,
        omit=False,
        own_orders=0,
        unknown=False,
        empty=False,
        restore=False,
        free=False,
        later=False,
    ):
        period = StoragePeriod.for_day(day)
        zero = OzonFboCostBasis(ordered=0, cancelled=0, buyout_percent=50)
        bases = {
            self.article: OzonFboCostBasis(
                ordered=own_orders, cancelled=own_orders if later else 0, buyout_percent=50
            ),
            "B": None
            if restore
            else OzonFboCostBasis(ordered=4, cancelled=4 if empty else 0 if later else 1, buyout_percent=50),
            "C": OzonFboCostBasis(
                ordered=2, cancelled=2 if empty else 0, buyout_percent=None if unknown else 50
            ),
            "E": zero,
        }

        def row(article, expense, offset=0):
            return StorageRow(
                day=period.start + timedelta(days=offset), sku=article, article=article, expenses=expense
            )

        rows = [row("B", 0, i) for i in range(29 if partial else 30)]
        if not free:
            rows.extend([row("B", 60)] if later else [row("B", "20.004"), row("C", 8), row("E", "2.864")])
        rows.extend(row(self.article, charge, i) for i, charge in enumerate(charges))
        evidence = StorageEvidence(
            period=period, report=StorageReport(rows=tuple(rows), sha256="test"), sales=(), articles=()
        )
        report = normalize(
            self.store, evidence, ("B", "C", "E") if omit else tuple(bases), stamp(day, "00:01"), bases.get
        )
        await AsyncStorageRepository(self.db).commit(report)
        return report

    async def snapshot(self, day, *, storage=None, buyout=50, profit=None, percent=None, issues=(), **inputs):
        values = dict(
            seller_price=1000,
            purchase=400,
            fulfillment=50,
            commission_amount=100,
            logistics_amount=100,
            storage_amount=storage,
            acquiring_amount=0,
            team_amount=0,
            vat_amount=0,
            usn_amount=0,
        )
        snapshot = OzonMarginSnapshot(
            store_slug=self.store,
            article=self.article,
            day=day,
            observed_at=stamp(day),
            inputs=OzonMarginInputs(**(values | inputs)),
            buyout_percent=buyout,
            daily_profit_rub=profit,
            daily_margin_percent=percent,
            issues=issues,
        )
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                table_for(OzonMarginDailyRecord)
                .insert()
                .values(
                    store_slug=self.store,
                    article=self.article,
                    day=day.isoformat(),
                    observed_at=snapshot.observed_at.isoformat(),
                    payload=snapshot.model_dump_json(),
                )
            )
        return snapshot

    async def advertising(self, day, amount="40", *, missing=None, articles=()):
        for source in AdvertisingSource:
            if source == missing or (missing == "cpo" and source == AdvertisingSource.SELECTED):
                continue
            facts = tuple(
                AdvertisingFact(
                    day=day,
                    kind="cpc",
                    amount=Decimal(amount),
                    raw_type="cpc",
                    article=article,
                    allocation="direct",
                )
                for article in articles or (self.article,)
            )
            await AsyncAdvertisingRepository(self.db).save(
                AdvertisingSnapshot(
                    store_slug=self.store,
                    source=source,
                    period=AdvertisingPeriod(start=day, end=day),
                    facts=facts if source == AdvertisingSource.CPC else (),
                    synced_at=stamp(day),
                    includes_cpc=False,
                    traffic_collected=True,
                )
            )
