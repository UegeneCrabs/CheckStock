from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.constants import OZON_CABINET, TIME, DatabaseDialect, OzonBuyoutState, OzonStockView
from app.dto.common import DtoModel
from app.dto.ozon_cabinet import (
    OzonBuyoutProduct,
    OzonBuyoutSnapshot,
    OzonCabinetExpenses,
    OzonEffectiveBuyout,
)
from app.dto.ozon_economics import OzonCatalogProduct
from app.dto.ozon_logistics import LogisticsDimensions
from app.dto.ozon_margin import OzonMarginSource
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.ozon_procurement_orm import ProcurementDailyRecord
from app.ozon.cabinet_normalizer import BuyoutParameters, OzonCabinetParameters, confirmed_buyout


class MarginObservation(DtoModel):
    observed_at: datetime
    source: OzonMarginSource
    synced_at: datetime | None
    expenses: OzonCabinetExpenses
    default_percent: float | None


class BuyoutObservation(DtoModel):
    formula_version: int
    observed_at: datetime
    article: str
    store_slug: str
    default_percent: float | None
    applied: OzonEffectiveBuyout
    product: OzonBuyoutProduct | None = None

    def matches(self, day: date) -> bool:
        return (
            self.formula_version == OZON_CABINET.buyout_formula_version
            and observed_day(self.observed_at) == day
            and self.applied.observed_at == self.observed_at
            and self.applied.period_from == day - timedelta(days=OZON_CABINET.default_period_days)
            and self.applied.period_to == day - timedelta(days=1)
            and not self.applied.error
            and (self.product is None or self.product.article == self.article)
        )

    def confirmed(self, day: date) -> bool:
        result = self.applied
        if (
            not self.matches(day)
            or result.percent is None
            or not 0 <= result.percent <= OZON_CABINET.percent_factor
            or result.received is None
            or result.cancelled is None
            or result.returned is None
            or min(result.received, result.cancelled, result.returned, result.unknown_cancelled) < 0
            or result.returned > result.received
        ):
            return False
        actual = confirmed_buyout(result.received, result.cancelled, result.returned)
        if result.state == OzonBuyoutState.PARTIAL:
            return bool(result.unknown_cancelled and not result.default_applied and result.percent == actual)
        if result.state != OzonBuyoutState.AVAILABLE or result.unknown_cancelled:
            return False
        if result.default_applied:
            return actual in (None, 0) and result.percent == self.default_percent
        return result.percent == actual


def observed_day(value: datetime | None) -> date | None:
    return (
        value.astimezone(TIME.moscow_timezone).date()
        if value is not None and value.tzinfo is not None
        else None
    )


async def selection(
    database: AsyncDatabase, stores: tuple[str, ...], day: date, path: Path | None
) -> tuple[OzonCatalogProduct, ...]:
    from app.infrastructure.ozon_economics_repository import OzonEconomicsRepository

    return (
        await OzonEconomicsRepository(database, article_daily_path=path).catalog(
            stores, stock_view=OzonStockView.ALL, today=day
        )
    ).products


async def missing_dimensions(
    database: AsyncDatabase, store: str, now: datetime, path: Path | None
) -> tuple[str, ...]:
    from app.infrastructure.async_logistics_repository import AsyncLogisticsRepository

    day = now.astimezone(TIME.moscow_timezone).date()
    products = await selection(database, (store,), day, path)
    paused = {(store, p.article): p.mp_product_id for p in products if p.stock_paused and p.mp_product_id}
    if not paused:
        return ()
    t = table_for(ProcurementDailyRecord).c
    async with database.transaction() as connection:
        saved = await connection.execute(
            select(t.article, t.product_id).where(
                t.store_slug == store, t.day == day.isoformat(), t.volume_l.is_not(None)
            )
        )
        for row in saved:
            if paused.get((store, row.article)) == row.product_id:
                paused.pop((store, row.article), None)
    volumes = await AsyncLogisticsRepository(database).measured_volumes(day, {key: now for key in paused})
    return tuple(article for slug, article in paused if (slug, article) not in volumes)


async def _write(connection: AsyncConnection, rows: Sequence[Mapping[str, object]], *, buyout: bool) -> None:
    if not rows:
        return
    table = table_for(ProcurementDailyRecord)
    insert = pg_insert if connection.dialect.name == DatabaseDialect.POSTGRESQL else sqlite_insert
    statement = insert(table)
    new = statement.excluded
    same = table.c.product_id.is_not_distinct_from(new.product_id)
    values: dict[str, object] = {"product_id": new.product_id}
    if buyout:
        values.update(
            buyout_payload=new.buyout_payload,
            margin_payload=case((same, table.c.margin_payload)),
            volume_l=case((same, table.c.volume_l)),
            volume_observed_at=case((same, table.c.volume_observed_at)),
        )
    else:
        values.update(
            margin_payload=new.margin_payload,
            buyout_payload=case((same, table.c.buyout_payload)),
            volume_l=func.coalesce(new.volume_l, case((same, table.c.volume_l))),
            volume_observed_at=func.coalesce(
                new.volume_observed_at, case((same, table.c.volume_observed_at))
            ),
        )
    await connection.execute(
        statement.on_conflict_do_update(index_elements=list(table.primary_key), set_=values), list(rows)
    )


async def save_buyout_observations(
    connection: AsyncConnection,
    products: tuple[OzonCatalogProduct, ...],
    snapshot: OzonBuyoutSnapshot,
    default_percent: float | None,
) -> None:
    if (
        snapshot.formula_version != OZON_CABINET.buyout_formula_version
        or observed_day(snapshot.observed_at) != snapshot.day
        or snapshot.state == OzonBuyoutState.MISSING
        or snapshot.error
    ):
        return
    parameters = BuyoutParameters.from_snapshot(snapshot, snapshot.observed_at, default_percent)
    if not parameters.matches or (snapshot.state == OzonBuyoutState.AVAILABLE and snapshot.missing_dates):
        return
    retained = set()
    if snapshot.state == OzonBuyoutState.PARTIAL:
        daily = table_for(ProcurementDailyRecord).c
        previous = await connection.execute(
            select(daily.article, daily.product_id, daily.buyout_payload)
            .where(
                daily.store_slug == snapshot.store_slug,
                daily.day == snapshot.day.isoformat(),
                daily.buyout_payload.is_not(None),
            )
            .with_for_update()
        )
        for row in previous:
            prior = BuyoutObservation.model_validate_json(row.buyout_payload)
            if (prior.store_slug, prior.article) == (snapshot.store_slug, row.article) and prior.confirmed(
                snapshot.day
            ):
                retained.add((row.article, row.product_id))
    by_article = {item.article: item for item in snapshot.products}
    rows = []
    for product in products:
        raw = by_article.get(product.article)
        if raw is None or (product.article, product.mp_product_id) in retained:
            continue
        applied = parameters.resolve(raw)
        saved = BuyoutObservation(
            formula_version=snapshot.formula_version,
            observed_at=snapshot.observed_at,
            article=product.article,
            store_slug=product.store_slug,
            default_percent=default_percent,
            applied=applied,
            product=raw,
        )
        rows.append(
            dict(
                store_slug=product.store_slug,
                day=snapshot.day.isoformat(),
                article=product.article,
                product_id=product.mp_product_id,
                buyout_payload=saved.model_dump_json(),
            )
        )
    await _write(connection, rows, buyout=True)


async def save_margin_observations(
    database: AsyncDatabase,
    products: tuple[OzonCatalogProduct, ...],
    sources: tuple[OzonMarginSource, ...],
    synced: Mapping[tuple[str, str], str | None],
    cabinets: Mapping[str, OzonCabinetParameters],
    dimensions: tuple[LogisticsDimensions, ...],
    now: datetime,
) -> None:
    day = now.astimezone(TIME.moscow_timezone).date()
    measurements: dict[str, set[Decimal]] = {}
    for dimension in dimensions:
        if (volume := dimension.volume()) is not None:
            measurements.setdefault(dimension.offer_id, set()).add(volume)
    catalog = {(p.store_slug, p.article): p for p in products}
    rows = []
    for source in sources:
        key = source.store_slug, source.article
        card = catalog.get(key)
        if card is None or card.mp_product_id != source.mp_product_id:
            continue
        stamp = synced[key]
        received = datetime.fromisoformat(stamp) if stamp else None
        if observed_day(received) != day or received is None or received > now:
            source = source.model_copy(
                update={"purchase_price": None, "fulfillment_cost": None, "team_commission_percent": None}
            )
        cabinet = cabinets[source.store_slug]
        observation = MarginObservation(
            observed_at=now,
            source=source,
            synced_at=received,
            expenses=cabinet.expenses,
            default_percent=cabinet.buyout.default_percent,
        )
        measured = measurements.get(source.article)
        volume = next(iter(measured)) if card.stock_paused and measured and len(measured) == 1 else None
        rows.append(
            dict(
                store_slug=source.store_slug,
                day=day.isoformat(),
                article=source.article,
                product_id=source.mp_product_id,
                margin_payload=observation.model_dump_json(),
                volume_l=str(volume) if volume is not None else None,
                volume_observed_at=now.isoformat() if volume is not None else None,
            )
        )
    async with database.transaction(write=True) as connection:
        await _write(connection, rows, buyout=False)
