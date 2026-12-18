from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.constants import (
    OZON_PRICES,
    OZON_PROCUREMENT,
    TIME,
    OzonCommissionState,
    OzonPriceField,
    OzonPriceState,
    ProcurementPriceIssue,
)
from app.dto.ozon_commissions import FboCommissionObservation, FboCommissionValue
from app.dto.ozon_prices import PriceObservation, PriceValue
from app.infrastructure.async_database import AsyncDatabase, table_for, upsert
from app.infrastructure.ozon_commissions_orm import OzonFboCommissionDailyRecord
from app.infrastructure.ozon_prices_orm import OzonPriceDailyRecord
from app.infrastructure.ozon_procurement_orm import OzonProcurementPriceRecord
from app.infrastructure.ozon_product_scope import product_key_filters

PRICES = table_for(OzonProcurementPriceRecord)


class _Card(NamedTuple):
    store_slug: str
    product_id: str
    offer_id: str


class _Key(NamedTuple):
    card: _Card
    day: str
    field: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcurementPrice:
    value: PriceValue | None = None
    issue: ProcurementPriceIssue | None = None

    @property
    def day(self) -> date | None:
        if self.value is None or self.value.received_at is None:
            return None
        return self.value.received_at.astimezone(TIME.moscow_timezone).date()

    @property
    def amount(self) -> Decimal | None:
        return self.value.amount if self.value else None


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcurementPrices:
    store_slug: str
    product_id: str
    offer_id: str
    seller: ProcurementPrice
    storefront: ProcurementPrice
    card: ProcurementPrice
    commission: FboCommissionValue | None


@dataclass(slots=True, kw_only=True)
class _History:
    price: PriceValue | None = None
    conflict_at: datetime | None = None
    ambiguous: bool = False
    issue: ProcurementPriceIssue | None = None

    def block(self, at: datetime, *, ambiguous: bool = False) -> None:
        if self.conflict_at is None or self.conflict_at < at:
            self.conflict_at = at
            self.ambiguous = ambiguous
        elif self.conflict_at == at and ambiguous:
            self.ambiguous = True

    def add(self, value: PriceValue, *, ambiguous: bool = False) -> None:
        at = value.received_at
        if at is None:
            if value.amount is not None or value.state == OzonPriceState.CONFLICT:
                self.issue = ProcurementPriceIssue.TIME
            return
        if ambiguous or value.state == OzonPriceState.CONFLICT:
            self.block(at, ambiguous=ambiguous)
            return
        if value.amount is None or value.state != OzonPriceState.AVAILABLE:
            self.issue = ProcurementPriceIssue.AMOUNT
            return
        earlier = self.price
        if earlier is None or earlier.received_at is None or at > earlier.received_at:
            self.price = value
        elif at == earlier.received_at and (
            value.amount != earlier.amount
            or (value.currency and earlier.currency and value.currency != earlier.currency)
        ):
            self.block(at)

    def result(self) -> ProcurementPrice:
        if self.conflict_at and (
            not self.price or not self.price.received_at or self.conflict_at >= self.price.received_at
        ):
            return ProcurementPrice(
                issue=ProcurementPriceIssue.AMBIGUOUS if self.ambiguous else ProcurementPriceIssue.CONFLICT
            )
        return ProcurementPrice(value=self.price, issue=self.issue if self.price is None else None)


@dataclass(slots=True, kw_only=True)
class _HistoryByCard:
    fields: dict[OzonPriceField, _History] = field(
        default_factory=lambda: {
            key: _History() for key in (OzonPriceField.SELLER, *OZON_PRICES.website_fields)
        }
    )
    commission: FboCommissionValue | None = None

    def add_commission(self, value: FboCommissionValue, day: date) -> None:
        at = value.received_at
        if (
            at is not None
            and at.astimezone(TIME.moscow_timezone).date() == day
            and value.percent is not None
            and value.state == OzonCommissionState.AVAILABLE
            and (
                self.commission is None
                or self.commission.received_at is None
                or at < self.commission.received_at
            )
        ):
            self.commission = value

    def result(self, key: _Card) -> ProcurementPrices:
        return ProcurementPrices(
            store_slug=key.store_slug,
            product_id=key.product_id,
            offer_id=key.offer_id,
            seller=self.fields[OzonPriceField.SELLER].result(),
            storefront=self.fields[OzonPriceField.BLACK].result(),
            card=self.fields[OzonPriceField.GREEN].result(),
            commission=self.commission,
        )


async def procurement_prices(
    database: AsyncDatabase, stores: tuple[str, ...], day: date
) -> tuple[ProcurementPrices, ...]:
    from app.infrastructure.async_prices_repository import stored_price_values

    days = (day - timedelta(days=1), day)
    bounds = tuple(d.isoformat() for d in days)
    legacy = table_for(OzonPriceDailyRecord)
    commissions = table_for(OzonFboCommissionDailyRecord)
    async with database.transaction() as connection:
        snapshots = await connection.execute(
            select(legacy).where(legacy.c.store_slug.in_(stores), legacy.c.day.in_(bounds))
        )
        observations = await connection.execute(
            select(PRICES).where(PRICES.c.store_slug.in_(stores), PRICES.c.day.in_(bounds))
        )
        rates = await connection.execute(
            select(commissions).where(
                commissions.c.store_slug.in_(stores), commissions.c.day == day.isoformat()
            )
        )
    cards: dict[_Card, _HistoryByCard] = {}
    offers: dict[tuple[str, str, str], set[str]] = {}
    for row in observations:
        offers.setdefault((row.store_slug, row.product_id, row.day), set()).add(row.offer_id)
        history = cards.setdefault(_Card(row.store_slug, row.product_id, row.offer_id), _HistoryByCard())
        if row.field == OZON_PROCUREMENT.commission_field:
            if row.payload and row.day == day.isoformat():
                history.add_commission(FboCommissionValue.model_validate_json(row.payload), day)
            continue
        prices = history.fields[OzonPriceField(row.field)]
        if row.payload:
            price = PriceValue.model_validate_json(row.payload)
            if (
                price.received_at is not None
                and price.received_at.astimezone(TIME.moscow_timezone).date().isoformat() == row.day
            ):
                prices.add(price)
            else:
                prices.issue = ProcurementPriceIssue.DATE
        if row.conflict_at:
            stamp = datetime.fromisoformat(row.conflict_at)
            if stamp.tzinfo is None or stamp.astimezone(TIME.moscow_timezone).date().isoformat() != row.day:
                raise ValueError("Invalid Ozon price conflict timestamp")
            prices.block(stamp, ambiguous=bool(row.ambiguous))
    for row in snapshots:
        if offers.get((row.store_slug, row.product_id, row.day), set()) - {row.offer_id}:
            continue
        history = cards.setdefault(_Card(row.store_slug, row.product_id, row.offer_id), _HistoryByCard())
        for payload in (row.first_payload, row.last_payload):
            values = stored_price_values(payload)
            for key, prices in history.fields.items():
                value = values.value(key)
                if (
                    value.received_at
                    and value.received_at.astimezone(TIME.moscow_timezone).date() not in days
                ):
                    prices.issue = ProcurementPriceIssue.DATE
                else:
                    prices.add(value)
    for row in rates:
        if offers.get((row.store_slug, row.product_id, row.day), set()) - {row.offer_id}:
            continue
        history = cards.setdefault(_Card(row.store_slug, row.product_id, row.offer_id), _HistoryByCard())
        for payload in (row.first_payload, row.last_payload):
            history.add_commission(FboCommissionValue.model_validate_json(payload), day)
    return tuple(history.result(key) for key, history in cards.items())


async def save_procurement_prices(
    connection: AsyncConnection,
    store: str,
    observations: tuple[PriceObservation, ...],
    commissions: tuple[FboCommissionObservation, ...],
    ambiguous: frozenset[int],
) -> None:
    fields: dict[_Key, list[PriceValue]] = {}
    rates: dict[_Key, FboCommissionValue] = {}
    for item in observations:
        card = _Card(store, str(item.product_id), item.offer_id)
        for change in item.changes:
            value = change.value
            if change.field == OzonPriceField.BASE or value.state not in (
                OzonPriceState.CONFLICT,
                OzonPriceState.AVAILABLE,
            ):
                continue
            if value.received_at is None:
                raise ValueError("Price observations require acquisition time")
            day = value.received_at.astimezone(TIME.moscow_timezone).date().isoformat()
            fields.setdefault(_Key(card, day, change.field), []).append(value)
    for commission in commissions:
        rate = commission.value
        if rate.state == OzonCommissionState.AVAILABLE and rate.percent is not None and rate.received_at:
            day = rate.received_at.astimezone(TIME.moscow_timezone).date().isoformat()
            card = _Card(store, str(commission.product_id), commission.offer_id)
            rates.setdefault(_Key(card, day, OZON_PROCUREMENT.commission_field), rate)
    keys = fields.keys() | rates.keys()
    if not keys:
        return
    products = frozenset((store, key.card.product_id) for key in keys)
    statement = select(PRICES).where(PRICES.c.day.in_({key.day for key in keys})).with_for_update()
    saved = {}
    for predicate in product_key_filters(PRICES.c.store_slug, PRICES.c.product_id, products):
        for row in await connection.execute(statement.where(*predicate)):
            saved[_Key(_Card(row.store_slug, row.product_id, row.offer_id), row.day, row.field)] = row
    updates: list[dict[str, object]] = []
    for key in sorted(keys):
        existing = saved.get(key)
        if existing and existing.closed_at is not None:
            raise ValueError("A closed Ozon procurement price day cannot be changed")
        payload: str | None
        if key in rates:
            if existing and existing.payload:
                continue
            payload = rates[key].model_dump_json()
            conflict_at = None
            ambiguous_pair = False
        else:
            history = _History()
            if existing:
                if existing.payload:
                    history.add(PriceValue.model_validate_json(existing.payload))
                if existing.conflict_at:
                    history.block(
                        datetime.fromisoformat(existing.conflict_at), ambiguous=bool(existing.ambiguous)
                    )
            for value in fields[key]:
                history.add(
                    value,
                    ambiguous=key.field in OZON_PRICES.website_fields
                    and int(key.card.product_id) in ambiguous,
                )
            payload = history.price.model_dump_json() if history.price else None
            conflict_at = history.conflict_at.isoformat() if history.conflict_at else None
            ambiguous_pair = history.ambiguous
            if existing and (existing.payload, existing.conflict_at, existing.ambiguous) == (
                payload,
                conflict_at,
                ambiguous_pair,
            ):
                continue
        updates.append(
            {
                "store_slug": store,
                "day": key.day,
                "product_id": key.card.product_id,
                "offer_id": key.card.offer_id,
                "field": key.field,
                "payload": payload,
                "conflict_at": conflict_at,
                "ambiguous": int(ambiguous_pair),
            }
        )
    if updates:
        await connection.execute(
            upsert(connection, PRICES, updates[0], tuple(PRICES.primary_key.columns.keys())), updates
        )
