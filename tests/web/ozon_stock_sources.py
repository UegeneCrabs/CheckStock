import asyncio
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app.core.constants import INBOUND_SCHEDULE, Marketplace, OrderScheme
from app.dto.inbound_supplies import InboundItem, InboundSupply
from app.dto.orders import OrderPeriod, OrderSaveBatch, OzonOrderDayState, SalesOrderLine
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.database import Database
from app.infrastructure.economics_coverage_orm import ozon_order_days
from app.infrastructure.inbound_repository import AsyncSqlAlchemyInboundRepository
from app.infrastructure.orm import (
    FulfillmentRecord,
    FulfillmentStockRecord,
    MarketplaceStockRecord,
    MarketplaceWarehouseStockRecord,
    SalesOrderLineRecord,
    StockItemRecord,
    SyncHealthRecord,
)
from app.infrastructure.ozon_list_revision import ListRevision, OzonListRevisionReader
from app.repositories.stock_snapshot import replace_snapshot


@dataclass(frozen=True, slots=True, kw_only=True)
class Balances:
    schemes: tuple[tuple[str, int], ...] = (("fbs", 6), ("rfbs", 2), ("fbo", 10))
    locations: tuple[tuple[str, int], ...] = (("Север", 1), ("Юг", 2))
    newer_card: bool = False


PRIMARY = Balances()
SECONDARY = Balances(schemes=(("fbs", 4), ("fbo", 6)), locations=(("Запад", 2),))


def set_fbo(db: Database, now: datetime, quantity: int) -> None:
    schemes = (("fbs", 6), ("rfbs", 2), ("fbo", quantity))
    with patch("app.repositories.stock_snapshot.get_connection", db.connect):
        replace_snapshot(
            "trusthome",
            "OZON",
            {scheme: {"X": qty} for scheme, qty in schemes},
            {scheme: [("X", scheme, None, qty)] for scheme, qty in schemes},
            now.isoformat(),
        )


def _delivery(article: str, remaining: int) -> InboundSupply:
    return InboundSupply(
        key="incoming",
        supply_id="incoming",
        status="ACCEPTANCE_AT_STORAGE_WAREHOUSE",
        status_label="На приёмке",
        stage="acceptance",
        items=(InboundItem(article=article, quantity=remaining + 2, accepted_quantity=2),),
    )


async def _snapshot(
    db: AsyncDatabase, store: str, now: datetime, supplies: tuple[InboundSupply, ...]
) -> None:
    repository = AsyncSqlAlchemyInboundRepository(db)
    target = (store, Marketplace.OZON)
    token = uuid4().hex
    if not await repository.claim(target, token, now, recover=False):
        raise AssertionError("Не получен токен обновления поставок")
    if not await repository.finish(target, token, now, supplies=supplies):
        raise AssertionError("Снимок поставок не опубликован")


class StockRevisionReader(OzonListRevisionReader):
    def __init__(self, database: AsyncDatabase, marker: Path | None) -> None:
        super().__init__(database, marker)
        self._between_probes = asyncio.Lock()

    async def __call__(self) -> ListRevision:
        async with self._between_probes:
            # При остановке опроса aiosqlite должен завершить открытие и закрытие соединения.
            read = asyncio.create_task(super().__call__())
            try:
                return await asyncio.shield(read)
            except asyncio.CancelledError:
                await read
                raise

    async def set_inbound(self, now: datetime, remaining: int) -> None:
        # Статус running тоже меняет ревизию. По сценарию оба коммита проходят между опросами.
        async with self._between_probes:
            await _snapshot(self.database, "trusthome", now, (_delivery("X", remaining),))


def _order(
    store: str,
    article: str,
    day: date,
    quantity: int,
    *,
    cancelled: int = 0,
    price: int = 100,
    clock: str = "00:00",
) -> SalesOrderLine:
    stamp = f"{day}T{clock}:00+03:00"
    key = f"{article}-{day}"
    return SalesOrderLine(
        store_slug=store,
        order_key=key,
        line_key=f"{key}-1",
        external_order_id=key,
        scheme=OrderScheme.FBO,
        status="cancelled" if quantity == cancelled else "awaiting_deliver",
        substatus="",
        article=article,
        barcode="",
        name=article,
        ordered_at=stamp,
        source_updated_at=stamp,
        cancelled_at=stamp if cancelled else None,
        sold_at=None,
        quantity=quantity,
        cancelled_quantity=cancelled,
        sold_quantity=0,
        order_amount=quantity * price,
        cancelled_amount=cancelled * price,
        sale_amount=0,
        currency="RUB",
        raw_json="{}",
    )


async def save_today(
    db: AsyncDatabase, day: date, now: datetime, *, quantity: int = 8, cancelled: int = 0
) -> None:
    await AsyncOrdersRepository(db).save(
        OrderSaveBatch(
            store_slug="trusthome",
            period=OrderPeriod(start=day, end=day + timedelta(days=1)),
            attempted_at=now,
            incremental=True,
            report_status=False,
            lines=(_order("trusthome", "X", day, quantity, cancelled=cancelled),),
        )
    )


async def set_orders(db: AsyncDatabase, day: date, now: datetime, quantity: int) -> None:
    await save_today(db, day, now, quantity=quantity - 42)


def _order_days(store: str, day: date, now: datetime, missing: bool) -> tuple[OzonOrderDayState, ...]:
    return tuple(
        OzonOrderDayState(
            store_slug=store,
            scheme=scheme,
            day=day - timedelta(days=offset),
            listed=True,
            ok=True,
            finalized=offset > 0,
            attempted_at=now,
        )
        for offset in range(21)
        for scheme in (OrderScheme.FBO, OrderScheme.FBS)
        if not (missing and offset == 8 and scheme == OrderScheme.FBS)
    )


async def seed(
    db: AsyncDatabase,
    day: date,
    now: datetime,
    store: str = "trusthome",
    *,
    article: str = "X",
    balances: Balances = PRIMARY,
    missing: bool = False,
    stale: bool = False,
    split_turnover: bool = False,
    extra_products: bool = False,
    boundaries: bool = False,
    cancelled: bool = False,
    ambiguous: bool = False,
) -> None:
    second = store == "tris"
    if second:
        balances = SECONDARY
    if ambiguous:
        article = "X / 1"
    catalog = [article]
    if ambiguous:
        catalog.append("X / 2")
    if extra_products:
        catalog.extend(("Z", "U"))

    yesterday = day - timedelta(days=1)
    if boundaries:
        orders = [
            _order(store, article, day - timedelta(days=21), 9, clock="23:59"),
            _order(store, article, day - timedelta(days=20), 40),
            _order(store, article, day, 2),
        ]
    elif split_turnover:
        orders = [
            _order(store, article, day - timedelta(days=2), 21),
            _order(store, article, day - timedelta(days=10), 21, price=50),
        ]
    elif second:
        orders = [_order(store, article, yesterday, 63)]
    else:
        orders = [_order(store, article, yesterday, 3 if cancelled else 45, cancelled=3)]
    if extra_products:
        orders.append(_order(store, "Z", yesterday, 1))

    stamp = now.isoformat()
    checked = (now - timedelta(seconds=1)).isoformat() if extra_products or balances.newer_card else stamp
    identity = dict(store_slug=store, marketplace="OZON")
    async with db.transaction(write=True) as conn:
        for index, name in enumerate(catalog, start=2001 if second else 1001):
            await conn.execute(
                table_for(StockItemRecord)
                .insert()
                .values(
                    **identity,
                    article=name,
                    name=f"Товар {name}",
                    barcode=str(index),
                    mp_sku=str(index),
                    mp_product_id=str(index),
                    mp_updated_at=stamp if name == "U" or balances.newer_card else checked,
                )
            )
        await conn.execute(
            table_for(SyncHealthRecord)
            .insert()
            .values(
                **identity,
                scope="stocks",
                ok=1,
                checked_at=checked,
            )
        )
        for scheme, quantity in balances.schemes:
            row = dict(**identity, article=article, scheme=scheme, quantity=quantity, updated_at=checked)
            await conn.execute(table_for(MarketplaceStockRecord).insert().values(**row))
            await conn.execute(
                table_for(MarketplaceWarehouseStockRecord).insert().values(**row, warehouse=scheme)
            )
        if ambiguous:
            await conn.execute(
                table_for(MarketplaceStockRecord)
                .insert()
                .values(
                    **identity,
                    article="X / 2",
                    scheme="fbo",
                    quantity=1,
                    updated_at=checked,
                )
            )
        for location, quantity in balances.locations:
            await conn.execute(table_for(FulfillmentRecord).insert().values(name=location))
            await conn.execute(
                table_for(FulfillmentStockRecord)
                .insert()
                .values(
                    **identity,
                    article=article,
                    fulfillment=location,
                    quantity=quantity,
                    updated_at=stamp,
                )
            )
        await conn.execute(
            table_for(SalesOrderLineRecord).insert(),
            [dict(line.model_dump(mode="json"), synced_at=stamp) for line in orders],
        )
        evidence = [
            dict(
                store_slug=store,
                scheme=state.scheme.value,
                day=state.day.isoformat(),
                payload=state.model_dump_json(),
            )
            for state in _order_days(store, day, now, missing)
        ]
        await conn.execute(ozon_order_days.insert(), evidence)

    supplies: tuple[InboundSupply, ...] = (_delivery(article, 1 if second else 7),)
    if cancelled:
        supplies = ()
    if ambiguous:
        supplies = (
            InboundSupply(
                key="planned",
                supply_id="planned",
                status="READY_TO_SUPPLY",
                status_label="Запланировано",
                stage="planned",
                items=(InboundItem(article=article, quantity=7),),
            ),
            InboundSupply(
                key="ambiguous",
                supply_id="ambiguous",
                status="IN_TRANSIT",
                status_label="В пути",
                stage="transit",
                items=(InboundItem(article="X", quantity=5),),
            ),
        )
    age = INBOUND_SCHEDULE.stale_after_seconds if stale else INBOUND_SCHEDULE.claim_cooldown_seconds
    await _snapshot(db, store, now - timedelta(seconds=age + 1), supplies)
