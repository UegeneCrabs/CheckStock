from datetime import timedelta

from app.core.constants import OZON_CABINET, AdvertisingSource, OzonBuyoutState
from app.dto.orders import OzonOrderDayState
from app.dto.ozon_advertising import AdvertisingFact, AdvertisingPeriod, AdvertisingSnapshot
from app.dto.ozon_cabinet import OzonBuyoutProduct, OzonBuyoutSnapshot, OzonCabinetValues
from app.dto.ozon_commissions import FboCommissionValue
from app.dto.ozon_logistics import (
    LogisticsCohorts,
    LogisticsPeriod,
    LogisticsSnapshot,
    LogisticsStoreSnapshot,
)
from app.dto.ozon_prices import PriceValues
from app.dto.ozon_storage import StoragePeriod, StorageSnapshot, StorageStoreSnapshot
from app.infrastructure.async_advertising_repository import AsyncAdvertisingRepository
from app.infrastructure.async_database import table_for
from app.infrastructure.async_logistics_repository import AsyncLogisticsRepository
from app.infrastructure.async_storage_repository import AsyncStorageRepository
from app.infrastructure.economics_coverage_orm import ozon_order_days
from app.infrastructure.orm import (
    FulfillmentStockRecord,
    SalesOrderLineRecord,
    StockItemRecord,
    UnitEconomics1CSourceValueRecord,
)
from app.infrastructure.ozon_cabinet_orm import OzonCabinetRecord
from app.infrastructure.ozon_cabinet_repository import OzonCabinetRepository
from app.infrastructure.ozon_commissions_orm import OzonFboCommissionCurrentRecord
from app.infrastructure.ozon_prices_orm import OzonPriceCurrentRecord


async def seed(database, today, now):
    period = AdvertisingPeriod(start=today - timedelta(days=7), end=today - timedelta(days=1))
    stamp = now.isoformat()
    for store, purchase, buyout in (("trusthome", 200, 80), ("tris", 1200, 60)):
        identity = dict(store_slug=store, article="one", marketplace="OZON")
        source = dict(store_slug=store, offer_id="one", product_id="123")
        prices = PriceValues.model_validate(
            {
                key: dict(amount=price, state="available", received_at=now)
                for key, price in (("seller_price", 1000), ("black_price", 900), ("green_price", 800))
            }
        )
        cabinet = OzonCabinetValues.model_validate(
            dict(
                goals=dict(target_drr_percent=5, target_roi_percent=25),
                buyout=dict(default_percent=buyout),
                expenses=dict(acquiring_percent=1, vat_percent=5, usn_percent=2, unallocated_percent=3),
            )
        )
        async with database.transaction(write=True) as conn:
            item = await conn.scalar(
                table_for(StockItemRecord)
                .insert()
                .values(**identity, name="Товар", barcode="123", mp_product_id="123")
                .returning(StockItemRecord.id)
            )
            await conn.execute(
                table_for(UnitEconomics1CSourceValueRecord)
                .insert()
                .values(
                    stock_item_id=item,
                    purchase_price=purchase,
                    fulfillment_cost=10,
                    team_commission_percent=2,
                    source_sheet_id=1,
                    source_sheet_title="fixture",
                    source_row=1,
                    synced_at=stamp,
                )
            )
            await conn.execute(
                table_for(OzonPriceCurrentRecord).insert().values(**source, payload=prices.model_dump_json())
            )
            await conn.execute(
                table_for(OzonFboCommissionCurrentRecord)
                .insert()
                .values(
                    **source,
                    payload=FboCommissionValue(
                        percent=15, state="available", received_at=now
                    ).model_dump_json(),
                )
            )
            await conn.execute(
                table_for(OzonCabinetRecord)
                .insert()
                .values(
                    store_slug=store,
                    revision=1,
                    payload=cabinet.model_dump_json(),
                    updated_at=stamp,
                    updated_by="fixture",
                )
            )
            await conn.execute(
                table_for(SalesOrderLineRecord)
                .insert()
                .values(
                    **identity,
                    order_key="order",
                    line_key="line",
                    scheme="fbo",
                    ordered_at=period.end.isoformat() + "T12:00:00+03:00",
                    synced_at=stamp,
                    quantity=10,
                    order_amount=10000,
                )
            )
            for offset in range(7):
                day = period.start + timedelta(days=offset)
                for scheme in ("fbo", "fbs"):
                    state = OzonOrderDayState(
                        store_slug=store,
                        scheme=scheme,
                        day=day,
                        listed=True,
                        finalized=True,
                        ok=True,
                        attempted_at=now,
                    )
                    await conn.execute(
                        ozon_order_days.insert().values(
                            store_slug=store,
                            day=day.isoformat(),
                            scheme=scheme,
                            payload=state.model_dump_json(),
                        )
                    )
        for source_kind, kind, amount in (
            (AdvertisingSource.CPC, "cpc", 80),
            (AdvertisingSource.SELECTED, "cpo_selected", 40),
            (AdvertisingSource.ALL_PRODUCTS, "cpo_all", 20),
            (AdvertisingSource.CAMPAIGNS, "other", 4),
        ):
            fact = AdvertisingFact(
                day=period.end, kind=kind, amount=amount, raw_type=kind, article="one", allocation="direct"
            )
            await AsyncAdvertisingRepository(database).save(
                AdvertisingSnapshot(
                    store_slug=store,
                    period=period,
                    source=source_kind,
                    facts=(fact,),
                    synced_at=now,
                    traffic_collected=True,
                    includes_cpc=False,
                )
            )
        logistics_period = LogisticsPeriod.for_day(today)
        await OzonCabinetRepository(database).save_buyout(
            OzonBuyoutSnapshot(
                formula_version=OZON_CABINET.buyout_formula_version,
                store_slug=store,
                day=today,
                period_from=logistics_period.start,
                period_to=logistics_period.end,
                observed_at=now,
                state=OzonBuyoutState.AVAILABLE,
                products=(
                    OzonBuyoutProduct(
                        article="one", fbo_ordered=10, fbo_cancelled=0, received=0, cancelled=0, percent=None
                    ),
                ),
            )
        )
        log = LogisticsSnapshot(
            store_slug=store,
            article="one",
            period=logistics_period,
            observed_at=now,
            state="available",
            inputs={},
            actual_per_unit=50,
            modeled_per_unit=51,
            total_expenses=500,
            cohorts=LogisticsCohorts(
                completed_expenses=500,
                completed_units=10,
                retained_units=10,
                early_expenses=0,
                early_units=0,
                early_cancelled_units=0,
                pending_delivery_expenses=0,
                quantities_known=True,
            ),
            ordered_units=10,
            paid_units=10,
            forward_units=10,
            reverse_units=0,
            handling_units=0,
            received_units=10,
            returned_units=0,
            retained_units=10,
            confirmed_units=10,
            cancelled_units=0,
            pending_paid_units=0,
            unpaid_units=0,
            charges=(),
        )
        await AsyncLogisticsRepository(database).commit(
            LogisticsStoreSnapshot(
                store_slug=store, period=logistics_period, observed_at=now, products=(log,)
            )
        )
        storage_period = StoragePeriod.for_day(today)
        storage = StorageSnapshot(
            store_slug=store,
            article="one",
            period=storage_period,
            observed_at=now,
            state="available",
            expenses=3 * (10 * buyout // 100),
            sold_units=10,
            returned_units=0,
            retained_units=10,
            per_unit=3,
            days=(),
            report_sha256="fixture",
            report_days=(),
        )
        await AsyncStorageRepository(database).commit(
            StorageStoreSnapshot(
                store_slug=store, period=storage_period, observed_at=now, products=(storage,)
            )
        )
    async with database.transaction(write=True) as conn:
        for article in ("partial", "inactive"):
            await conn.execute(
                table_for(StockItemRecord)
                .insert()
                .values(
                    store_slug="trusthome", article=article, marketplace="OZON", name=article, barcode=article
                )
            )
        await conn.execute(
            table_for(FulfillmentStockRecord)
            .insert()
            .values(
                store_slug="trusthome", article="partial", marketplace="OZON", fulfillment="FF", quantity=1
            )
        )
