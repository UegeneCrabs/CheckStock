from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import func, select, tuple_

from app.core.constants import (
    OZON_CABINET,
    OZON_MARGIN,
    Marketplace,
    OzonBuyoutState,
    OzonCalendarField,
    OzonCommissionState,
    ProcurementEvidenceSource,
)
from app.core.constants import ProcurementEconomicsReason as Reason
from app.core.stores import StoreSlug
from app.dto.ozon_cabinet import (
    OzonBuyoutProduct,
    OzonBuyoutSnapshot,
    OzonEffectiveBuyout,
    OzonEffectiveParameters,
    OzonFboCostBasis,
)
from app.dto.ozon_calendar import OzonCalendarJournal
from app.dto.ozon_economics import OzonCatalogProduct
from app.dto.ozon_logistics import LogisticsData, LogisticsSnapshot
from app.dto.ozon_margin import OzonMarginInputs, OzonMarginSnapshot
from app.dto.ozon_prices import PriceValue, PriceValues
from app.dto.ozon_procurement import ProcurementEvidence
from app.dto.ozon_storage import StorageData, StorageSnapshot
from app.economics import ozon_calendar, ozon_commissions, ozon_margin
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.ozon_cabinet_orm import OzonBuyoutDailyRecord
from app.infrastructure.ozon_calendar_repository import records_table
from app.infrastructure.ozon_logistics_orm import OzonLogisticsDailyRecord, OzonLogisticsRunRecord
from app.infrastructure.ozon_margin_repository import OzonMarginRepository
from app.infrastructure.ozon_procurement_daily import BuyoutObservation, MarginObservation, observed_day
from app.infrastructure.ozon_procurement_orm import ProcurementDailyRecord
from app.infrastructure.ozon_storage_costs_repository import OzonStorageCostsRepository
from app.infrastructure.ozon_storage_orm import OzonStorageDailyRecord, OzonStorageRunRecord
from app.ozon.cabinet_normalizer import BuyoutParameters, confirmed_buyout
from app.ozon.margin_normalizer import money

if TYPE_CHECKING:
    from app.infrastructure.ozon_procurement_prices import ProcurementPrices


type Key = tuple[str, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcurementEconomics:
    origins: tuple[str, ...] = ()
    store_slug: str
    article: str
    snapshot: OzonMarginSnapshot | None
    buyout: Decimal | None
    reason: Reason | None


@dataclass(frozen=True, slots=True, kw_only=True)
class _Buyout:
    percent: Decimal | None = None
    reason: Reason | None = None
    product: OzonBuyoutProduct | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class _Inputs:
    margin: MarginObservation | None = None
    buyout: BuyoutObservation | None = None
    volume: Decimal | None = None
    volume_at: datetime | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class _History:
    daily: Mapping[tuple[Key, date], _Inputs]
    journals: Mapping[Key, OzonCalendarJournal]
    buyout: Mapping[tuple[str, date], OzonBuyoutSnapshot]
    articles: Mapping[tuple[str, date, str], OzonBuyoutProduct]
    storage: Mapping[Key, StorageSnapshot]
    logistics: Mapping[Key, LogisticsSnapshot]


async def _history(
    database: AsyncDatabase, stores: tuple[str, ...], day: date, products: tuple[OzonCatalogProduct, ...]
) -> _History:
    cards = {(p.store_slug, p.article): p.mp_product_id for p in products}
    daily = table_for(ProcurementDailyRecord).c
    calendar = records_table().c
    buyouts = table_for(OzonBuyoutDailyRecord).c
    charges = table_for(OzonStorageDailyRecord).c
    runs = table_for(OzonStorageRunRecord).c
    logistics = table_for(OzonLogisticsDailyRecord).c
    completed = table_for(OzonLogisticsRunRecord).c
    iso = day.isoformat()
    latest = (
        select(runs.store_slug, func.max(runs.day).label("day"))
        .where(runs.store_slug.in_(stores), runs.day <= iso, runs.completed_at.is_not(None))
        .group_by(runs.store_slug)
        .subquery()
    )
    async with database.transaction() as conn:
        journals = {}
        for row in await conn.execute(
            select(calendar.store_slug, calendar.article, calendar.payload_json).where(
                calendar.store_slug.in_(stores), calendar.day == iso, calendar.marketplace == Marketplace.OZON
            )
        ):
            journal = OzonCalendarJournal.model_validate_json(row.payload_json)
            if all(
                (s.store_slug, s.article, s.day, s.version)
                == (row.store_slug, row.article, day, OZON_MARGIN.version)
                and observed_day(s.observed_at) == day
                for s in (journal.original, journal.source)
            ):
                journals[row.store_slug, row.article] = journal

        storage = {}
        for row in await conn.execute(
            select(charges.store_slug, charges.article, charges.day, charges.payload).join(
                latest, (latest.c.store_slug == charges.store_slug) & (latest.c.day == charges.day)
            )
        ):
            item = StorageSnapshot.model_validate_json(row.payload)
            measured = observed_day(item.observed_at)
            if (
                (item.store_slug, item.article, item.period.day.isoformat())
                == (row.store_slug, row.article, row.day)
                and measured
                and measured <= day
            ):
                storage[row.store_slug, row.article] = item

        freight = {}
        for row in await conn.execute(
            select(logistics.store_slug, logistics.article, logistics.payload)
            .join(
                table_for(OzonLogisticsRunRecord),
                (completed.day == logistics.day) & (completed.store_slug == logistics.store_slug),
            )
            .where(
                logistics.store_slug.in_(stores), logistics.day == iso, completed.completed_at.is_not(None)
            )
        ):
            delivery = LogisticsSnapshot.model_validate_json(row.payload)
            if (delivery.store_slug, delivery.article, delivery.period.day) == (
                row.store_slug,
                row.article,
                day,
            ) and observed_day(delivery.observed_at) == day:
                freight[row.store_slug, row.article] = delivery

        dates = {(store, iso) for store in stores}
        dates.update((s.store_slug, s.period.day.isoformat()) for s in storage.values())
        observations = {}
        for row in await conn.execute(
            select(table_for(ProcurementDailyRecord)).where(
                tuple_(daily.store_slug, daily.day).in_(tuple(dates))
            )
        ):
            key = row.store_slug, row.article
            observed = date.fromisoformat(row.day)
            if observed != day and (key not in storage or storage[key].period.day != observed):
                continue
            if key not in cards or cards[key] != row.product_id:
                continue
            margin = MarginObservation.model_validate_json(row.margin_payload) if row.margin_payload else None
            if margin and (
                observed_day(margin.observed_at) != observed
                or (margin.source.store_slug, margin.source.article) != key
                or margin.source.mp_product_id != row.product_id
            ):
                margin = None
            basis = BuyoutObservation.model_validate_json(row.buyout_payload) if row.buyout_payload else None
            if basis and ((basis.store_slug, basis.article) != key or not basis.matches(observed)):
                basis = None
            observations[key, observed] = _Inputs(
                margin=margin,
                buyout=basis,
                volume=Decimal(row.volume_l) if row.volume_l else None,
                volume_at=datetime.fromisoformat(row.volume_observed_at) if row.volume_observed_at else None,
            )

        snapshots = {}
        articles = {}
        for row in await conn.execute(
            select(buyouts.store_slug, buyouts.day, buyouts.payload).where(
                tuple_(buyouts.store_slug, buyouts.day).in_(tuple(dates))
            )
        ):
            cohort = OzonBuyoutSnapshot.model_validate_json(row.payload)
            if (cohort.store_slug, cohort.day.isoformat()) != (row.store_slug, row.day) or observed_day(
                cohort.observed_at
            ) != cohort.day:
                continue
            snapshots[row.store_slug, cohort.day] = cohort
            for product in cohort.products:
                articles[row.store_slug, cohort.day, product.article] = product
    return _History(
        daily=observations,
        journals=journals,
        buyout=snapshots,
        articles=articles,
        storage=storage,
        logistics=freight,
    )


def _buyout(history: _History, key: Key, day: date) -> _Buyout:
    inputs = history.daily.get((key, day), _Inputs())
    store, article = key
    cohort = history.buyout.get((store, day))
    product = history.articles.get((store, day, article))
    saved = inputs.buyout
    if cohort is None:
        return _Buyout(reason=Reason.MISSING)
    if cohort.formula_version != OZON_CABINET.buyout_formula_version:
        return _Buyout(reason=Reason.FORMULA)
    default = (
        saved.default_percent
        if saved and saved.observed_at == cohort.observed_at
        else inputs.margin.default_percent
        if inputs.margin
        else None
    )
    rule = BuyoutParameters.from_snapshot(cohort, cohort.observed_at, default)
    if not rule.matches:
        return _Buyout(reason=Reason.WINDOW)
    if cohort.error or cohort.state != OzonBuyoutState.AVAILABLE or cohort.missing_dates:
        if saved and saved.confirmed(day) and saved.applied.percent is not None:
            return _Buyout(
                percent=Decimal(str(saved.applied.percent)),
                product=saved.product,
                reason=Reason.UNKNOWN_CANCELLATION if saved.applied.unknown_cancelled else None,
            )
        if (
            cohort.state == OzonBuyoutState.PARTIAL
            and saved
            and saved.observed_at == cohort.observed_at
            and saved.applied.state == OzonBuyoutState.PARTIAL
            and saved.applied.default_applied
            and saved.applied.percent == default
            and default
            and not saved.applied.unknown_cancelled
        ):
            return _Buyout(percent=Decimal(str(default)))
        return _Buyout(reason=Reason.COVERAGE)
    if product is None and (inputs.margin is None or default is None):
        return _Buyout(reason=Reason.MISSING)
    if product:
        if (
            min(product.received, product.cancelled, product.returned, product.unknown_cancelled) < 0
            or product.returned > product.received
        ):
            return _Buyout(reason=Reason.CONFLICT)
        outcomes = product.received + product.cancelled
        if not outcomes:
            product = product.model_copy(update={"percent": None})
        elif not product.unknown_cancelled:
            actual = confirmed_buyout(product.received, product.cancelled, product.returned)
            if product.percent is not None and product.percent != actual:
                return _Buyout(reason=Reason.CONFLICT)
            product = product.model_copy(update={"percent": actual})
    applied = rule.resolve(product)
    reason = (
        Reason.UNKNOWN_CANCELLATION
        if applied.unknown_cancelled
        else Reason.NO_SETTING
        if applied.percent is None
        else None
    )
    return _Buyout(
        percent=Decimal(str(applied.percent)) if applied.percent is not None else None,
        reason=reason,
        product=product,
    )


def _daily_margin(
    data: MarginObservation, price: ProcurementPrices | None, day: date, buyout: Decimal | None
) -> OzonMarginSnapshot:
    values = PriceValues()
    commission = None
    if price:
        values = PriceValues(
            seller_price=price.seller.value
            if price.seller.day == day and price.seller.value
            else PriceValue(),
            black_price=price.storefront.value
            if price.storefront.day == day and price.storefront.value
            else PriceValue(),
            green_price=price.card.value if price.card.day == day and price.card.value else PriceValue(),
        )
        if (
            price.commission
            and observed_day(price.commission.received_at) == day
            and price.commission.state == OzonCommissionState.AVAILABLE
        ):
            commission = price.commission
    return ozon_margin.snapshot(
        data.source,
        values,
        ozon_commissions.snapshot(commission, values.seller_price, data.observed_at),
        LogisticsData(),
        StorageData(),
        OzonEffectiveParameters(
            target_drr_percent=0,
            target_roi_percent=0,
            expenses=data.expenses,
            buyout=OzonEffectiveBuyout(percent=float(buyout) if buyout is not None else None),
        ),
        data.observed_at,
    )


def _without_unconfirmed_price(
    snapshot: OzonMarginSnapshot, price: ProcurementPrices | None
) -> OzonMarginSnapshot:
    seller = snapshot.inputs.seller_price
    received = snapshot.seller_price_day
    if received is None and price is not None and price.seller.amount == seller:
        received = price.seller.day
    if seller is None or received == snapshot.day:
        return snapshot
    changes: dict[str, None] = {
        OzonCalendarField.SELLER_PRICE: None,
        OzonCalendarField.COMMISSION: None,
        OzonCalendarField.TEAM: None,
        OzonCalendarField.UNALLOCATED: None,
    }
    issues = snapshot.issues
    if OZON_MARGIN.logistics_estimated in issues:
        changes[OzonCalendarField.LOGISTICS] = None
        issues = tuple(issue for issue in issues if issue != OZON_MARGIN.logistics_estimated)
    inputs = snapshot.inputs.model_copy(update=changes)
    return snapshot.model_copy(update={"inputs": inputs, "seller_price_day": None, "issues": issues})


def _merge(
    base: OzonMarginSnapshot, other: OzonMarginSnapshot, *, recalculated: bool = False
) -> OzonMarginSnapshot:
    inputs = base.inputs
    original = other.inputs
    seller_price_day = base.seller_price_day
    changes = {}
    if (
        inputs.seller_price is None
        and original.seller_price is not None
        and inputs.commission_amount is None
        and inputs.team_amount is None
    ):
        inputs = inputs.model_copy(update={"seller_price": original.seller_price})
        seller_price_day = other.seller_price_day
    independent: tuple[OzonCalendarField, ...] = (
        OzonCalendarField.PURCHASE,
        OzonCalendarField.FULFILLMENT,
        OzonCalendarField.STORAGE,
    )
    if recalculated and original.seller_price is None:
        independent += (OzonCalendarField.ACQUIRING, OzonCalendarField.VAT, OzonCalendarField.USN)
    same_price = inputs.seller_price is not None and inputs.seller_price == original.seller_price
    for field in OZON_MARGIN.expense_fields:
        amount = getattr(original, field)
        if getattr(inputs, field) is not None or amount is None:
            continue
        if field in independent or (
            same_price
            and (field != OzonCalendarField.LOGISTICS or base.buyout_percent == other.buyout_percent)
        ):
            changes[field] = amount
    return base.model_copy(
        update={"inputs": inputs.model_copy(update=changes), "seller_price_day": seller_price_day}
    )


def _restore(
    snapshot: OzonMarginSnapshot | None, evidence: list[ProcurementEvidence], buyout: Decimal | None
) -> OzonMarginSnapshot | None:
    fields = {entry.field: entry for entry in evidence if entry.field in OzonMarginInputs.model_fields}
    if not fields:
        return snapshot
    if snapshot is None:
        first = next(iter(fields.values()))
        snapshot = OzonMarginSnapshot(
            store_slug=first.store_slug,
            article=first.article,
            day=first.day,
            observed_at=first.received_at,
            inputs=OzonMarginInputs(unallocated_amount=None),
            buyout_percent=buyout,
        )
    changes = {}
    seller = fields.get(OzonCalendarField.SELLER_PRICE)
    for field, entry in fields.items():
        if getattr(snapshot.inputs, field) is not None:
            continue
        if field not in (
            OzonCalendarField.PURCHASE,
            OzonCalendarField.FULFILLMENT,
            OzonCalendarField.STORAGE,
            OzonCalendarField.SELLER_PRICE,
        ):
            if (
                not seller
                or seller.source != entry.source
                or (
                    snapshot.inputs.seller_price is not None and snapshot.inputs.seller_price != seller.amount
                )
            ):
                continue
        changes[field] = entry.amount
    return snapshot.model_copy(update={"inputs": snapshot.inputs.model_copy(update=changes)})


def _storage(history: _History, key: Key, report: StorageSnapshot) -> StorageSnapshot:
    if report.cost_basis and report.cost_basis.buyout_percent is not None:
        return report.with_cost_basis(report.cost_basis)
    window = report.period.day
    proof = _buyout(history, key, window)
    item = proof.product
    if (
        not item
        or item.fbo_ordered is None
        or item.fbo_cancelled is None
        or item.fbo_ordered < item.fbo_cancelled
        or item.fbo_cancelled < 0
    ):
        return report.with_cost_basis(report.cost_basis)
    basis = OzonFboCostBasis(
        ordered=item.fbo_ordered,
        cancelled=item.fbo_cancelled,
        buyout_percent=float(proof.percent) if proof.percent is not None else None,
    )
    return report.with_cost_basis(basis)


def _assemble(
    history: _History,
    product: OzonCatalogProduct,
    day: date,
    snapshot: OzonMarginSnapshot | None,
    price: ProcurementPrices | None,
    evidence: list[ProcurementEvidence],
) -> ProcurementEconomics:
    key = product.store_slug, product.article
    origins = ["ozon_margin_daily"] if snapshot else []
    journal = history.journals.get(key)
    daily = history.daily.get((key, day), _Inputs())
    proof = _buyout(history, key, day)
    reason = proof.reason
    if journal:
        origins.append("economics_daily")
        snapshot = snapshot or journal.source
    if snapshot:
        snapshot = _without_unconfirmed_price(snapshot, price)
    if daily.margin:
        origins.append("ozon_procurement_daily")
        staged = _daily_margin(daily.margin, price, day, proof.percent)
        snapshot = _merge(snapshot, staged, recalculated=True) if snapshot else staged
    if journal and snapshot:
        original = _without_unconfirmed_price(journal.original, price)
        if original.inputs.seller_price != snapshot.inputs.seller_price and any(
            getattr(snapshot.inputs, k) is None and getattr(original.inputs, k) is not None
            for k in OZON_MARGIN.expense_fields
        ):
            reason = Reason.CONFLICT
        if not daily.margin or original.observed_at != daily.margin.observed_at:
            snapshot = _merge(snapshot, original)
        snapshot = ozon_calendar.effective(journal.model_copy(update={"source": snapshot}))
    buyout: Decimal | None
    if snapshot and snapshot.buyout_percent is not None:
        buyout = snapshot.buyout_percent
        if reason != Reason.CONFLICT:
            reason = None
    else:
        buyout = proof.percent
        if buyout is not None:
            origins.append("ozon_buyout_daily")
        if buyout is None:
            buyout = next(
                (
                    e.amount
                    for e in evidence
                    if e.field == OzonCalendarField.BUYOUT and 0 <= e.amount <= OZON_CABINET.percent_factor
                ),
                None,
            )
            if buyout is not None:
                reason = None
    snapshot = _restore(snapshot, evidence, buyout)
    if snapshot:
        inputs = snapshot.inputs
        if inputs.storage_amount is None and (report := history.storage.get(key)):
            storage = _storage(history, key, report)
            if storage.per_unit is not None:
                inputs = inputs.model_copy(update={"storage_amount": storage.per_unit})
            elif reason is None:
                basis = storage.cost_basis
                if basis is None:
                    reason = Reason.STORAGE_ORDER
                elif basis.expected_units == 0:
                    reason = Reason.STORAGE_ZERO
                else:
                    reason = Reason.STORAGE_BUYOUT
        if inputs.logistics_amount is None and (freight := history.logistics.get(key)):
            actual = freight.with_buyout_percent(
                float(buyout) if buyout is not None else None
            ).actual_per_unit
            inputs = inputs.model_copy(update={"logistics_amount": money(actual)})
        snapshot = snapshot.model_copy(update={"inputs": inputs, "buyout_percent": buyout})
    return ProcurementEconomics(
        origins=tuple(origins),
        store_slug=product.store_slug,
        article=product.article,
        snapshot=snapshot,
        buyout=buyout,
        reason=reason,
    )


async def procurement_economics(
    database: AsyncDatabase,
    stores: tuple[StoreSlug, ...],
    day: date,
    products: tuple[OzonCatalogProduct, ...],
    *,
    prices: tuple[ProcurementPrices, ...] = (),
    recovered: tuple[ProcurementEvidence, ...] = (),
) -> tuple[ProcurementEconomics, ...]:
    if not products:
        return ()
    history = await _history(database, stores, day, products)
    repository = OzonMarginRepository(database)
    observations = await repository.read_history(stores, day, day)
    margins = {
        (item.store_slug, item.article): item
        for item in observations
        if item.day == day and observed_day(item.observed_at) == day
    }
    cards: dict[tuple[str, str, str | None], ProcurementPrices] = {
        (p.store_slug, p.offer_id, p.product_id): p for p in prices
    }
    archive: dict[tuple[str, str, str | None], list[ProcurementEvidence]] = defaultdict(list)
    for entry in recovered:
        if (
            entry.day == day
            and (
                observed_day(entry.received_at) == day
                or (
                    entry.source == ProcurementEvidenceSource.CORRECTION
                    and entry.field in (OzonCalendarField.PURCHASE, OzonCalendarField.FULFILLMENT)
                    and entry.received_at.tzinfo is not None
                )
            )
            and entry.amount.is_finite()
            and entry.source in tuple(ProcurementEvidenceSource)
        ):
            archive[entry.store_slug, entry.article, entry.product_id].append(entry)
    values = []
    measures = {}
    for product in products:
        key = product.store_slug, product.article
        card = product.store_slug, product.article, product.mp_product_id
        item = _assemble(history, product, day, margins.get(key), cards.get(card), archive[card])
        values.append(item)
        data = history.daily.get((key, day))
        if data and data.volume and data.volume > 0 and observed_day(data.volume_at) == day:
            measures[key] = data.volume
    missing_storage = frozenset(
        (item.store_slug, item.article)
        for item in values
        if item.snapshot and item.snapshot.inputs.storage_amount is None
    )
    storage = None
    if missing_storage:
        storage = await OzonStorageCostsRepository(database).load(
            stores, day, day, today=day + timedelta(days=1), articles=missing_storage
        )
    estimates = iter(
        await repository.with_logistics_estimates(
            tuple(i.snapshot for i in values if i.snapshot), day, measured=measures
        )
    )
    results = []
    for item in values:
        if item.snapshot:
            snapshot = next(estimates)
            reason = item.reason
            if storage and snapshot.inputs.storage_amount is None:
                snapshot = storage.apply(snapshot)
                if snapshot.inputs.storage_amount is not None and reason in (
                    Reason.STORAGE_ORDER,
                    Reason.STORAGE_ZERO,
                    Reason.STORAGE_BUYOUT,
                ):
                    reason = None
            if reason is None and snapshot.inputs.logistics_amount is None:
                reason = Reason.LOGISTICS
            item = replace(item, snapshot=snapshot, reason=reason)
        results.append(item)
    return tuple(results)
