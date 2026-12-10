from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import JSON, String, and_, case, cast, func, or_, select, type_coerce

from app.core.constants import OZON_LOGISTICS, OZON_ORDERS, TIME, DatabaseDialect, Marketplace, OrderScheme
from app.dto.orders import OzonOrderStateEvidence
from app.dto.ozon_economics import OzonOrderDay, OzonProductsQuery, OzonTurnoverData
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.orm import SalesOrderLineRecord, SalesSyncStateRecord
from app.infrastructure.ozon_logistics_orm import OzonFboHandoffRecord


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonTurnoverSource:
    scope: OzonProductsQuery
    today: date
    amounts: tuple[OzonOrderDay, ...]
    stale_stores: frozenset[str]
    order_states: OzonOrderStateEvidence

    def covers(self, query: OzonProductsQuery) -> bool:
        return (
            self.scope.stores == query.stores
            and self.scope.article == query.article
            and self.scope.period_from <= query.period_from
            and query.period_to <= self.scope.period_to
        )

    def view(self, query: OzonProductsQuery) -> OzonTurnoverData:
        if not self.covers(query):
            raise ValueError("Turnover source does not cover the requested scope")
        products: dict[tuple[str, str], list[OzonOrderDay]] = defaultdict(list)
        days: dict[str, set[date]] = defaultdict(set)
        for amount in self.amounts:
            if query.period_from <= amount.day <= query.period_to:
                products[amount.store_slug, amount.article].append(amount)
        store_set = frozenset(query.stores)
        for legacy in self.order_states.legacy:
            if legacy.store_slug in store_set and query.period_from <= legacy.day <= query.period_to:
                days[legacy.store_slug].add(legacy.day)
        eligible: dict[str, set[date]] = defaultdict(set)
        updated = {}
        cohorts = dict.fromkeys(
            (store, day) for store, day, _ in self.order_states.by_key if store in store_set
        )
        for store, cohort_day in cohorts:
            entries = tuple(
                self.order_states.by_key.get((store, cohort_day, scheme)) for scheme in OZON_ORDERS.schemes
            )
            if all(
                item is not None and item.listed and item.ok and (item.finalized or cohort_day == self.today)
                for item in entries
            ):
                eligible[store].add(cohort_day)
                updated[store, cohort_day] = min(item.attempted_at for item in entries if item is not None)
            if all(item is not None and item.finalized for item in entries):
                days[store].add(cohort_day)
        return OzonTurnoverData(
            products={key: tuple(rows) for key, rows in products.items()},
            confirmed_days={store: frozenset(values) for store, values in days.items()},
            stale_stores=self.stale_stores,
            eligible_days={store: frozenset(values) for store, values in eligible.items()},
            updated_at=updated,
        )


class AsyncTurnoverRepository:
    def __init__(self, database: AsyncDatabase):
        self.database = database

    async def load(
        self,
        query: OzonProductsQuery,
        *,
        order_states: OzonOrderStateEvidence | None = None,
        today: date | None = None,
    ) -> OzonTurnoverData:
        source = await self.read(query, order_states=order_states, today=today)
        return source.view(query)

    async def read(
        self,
        query: OzonProductsQuery,
        *,
        order_states: OzonOrderStateEvidence | None = None,
        today: date | None = None,
    ) -> OzonTurnoverSource:
        calculation_day = today or datetime.now(TIME.moscow_timezone).date()
        orders = table_for(SalesOrderLineRecord)
        states = table_for(SalesSyncStateRecord)
        day = func.substr(orders.c.ordered_at, 1, 10)
        raw = (
            cast(orders.c.raw_json, JSON)
            if self.database.dialect == DatabaseDialect.POSTGRESQL
            else type_coerce(case((func.json_valid(orders.c.raw_json), orders.c.raw_json)), JSON)
        )
        cancellation = raw["cancellation"]
        flag = cast(cancellation["cancelled_after_ship"].as_string(), String)
        reason = cast(
            func.coalesce(cancellation["cancel_reason_id"].as_string(), raw["cancel_reason_id"].as_string()),
            String,
        )
        handoff = table_for(OzonFboHandoffRecord)
        transport = (
            select(handoff.c.posting_number)
            .where(
                handoff.c.store_slug == orders.c.store_slug, handoff.c.posting_number == orders.c.order_key
            )
            .exists()
        )
        delivered = func.coalesce(
            raw["analytics_data"]["fact_delivery_date"].as_string(), raw["fact_delivery_date"].as_string(), ""
        )
        fbo_after = or_(
            transport,
            func.substr(delivered, 1, 10).between(day, calculation_day.isoformat()),
            reason.in_(OZON_LOGISTICS.handoff_refusal_reasons),
        )
        stage = case(
            (orders.c.cancelled_quantity <= 0, None),
            (
                orders.c.scheme == OrderScheme.FBS,
                case((flag.in_(("true", "1")), "after"), (flag.in_(("false", "0")), "before")),
            ),
            (and_(orders.c.scheme == OrderScheme.FBO, fbo_after), "after"),
            (
                and_(orders.c.scheme == OrderScheme.FBO, reason.in_(OZON_LOGISTICS.pre_handoff_reasons)),
                "before",
            ),
        )
        filtered = select(
            orders.c.store_slug,
            orders.c.article,
            day.label("day"),
            orders.c.scheme,
            orders.c.quantity,
            orders.c.order_amount,
            orders.c.sold_quantity,
            orders.c.cancelled_quantity,
            orders.c.cancelled_amount,
            stage.label("cancellation_stage"),
        ).where(
            orders.c.marketplace == Marketplace.OZON,
            orders.c.store_slug.in_(query.stores),
            orders.c.ordered_at >= query.period_from.isoformat(),
            day <= query.period_to.isoformat(),
        )
        if query.period_to < date.max:
            filtered = filtered.where(orders.c.ordered_at < (query.period_to + timedelta(days=1)).isoformat())
        if query.article:
            filtered = filtered.where(orders.c.article == query.article)
        classified = filtered.cte("classified").prefix_with("MATERIALIZED")
        line = classified.c
        statement = (
            select(
                line.store_slug,
                line.article,
                line.day,
                func.sum(line.order_amount - line.cancelled_amount).label("amount"),
                func.sum(line.order_amount).label("gross_amount"),
                func.sum(line.cancelled_amount).label("cancelled_amount"),
                func.sum(line.quantity - line.cancelled_quantity).label("ordered"),
                func.sum(case((line.cancellation_stage == "before", line.cancelled_quantity), else_=0)).label(
                    "cancelled_before"
                ),
                func.sum(case((line.cancellation_stage == "after", line.cancelled_quantity), else_=0)).label(
                    "cancelled_after"
                ),
                func.sum(case((line.cancellation_stage == "before", line.cancelled_amount), else_=0)).label(
                    "early_cancelled_amount"
                ),
                func.sum(
                    case(
                        (
                            and_(line.cancelled_quantity > 0, line.cancellation_stage.is_(None)),
                            line.cancelled_amount,
                        )
                    )
                ).label("unknown_cancelled_amount"),
                func.sum(line.sold_quantity).label("received"),
                func.sum(line.cancelled_quantity).label("cancelled"),
                func.sum(case((line.scheme == OrderScheme.FBO, line.quantity), else_=0)).label("fbo_ordered"),
                func.sum(case((line.scheme == OrderScheme.FBO, line.cancelled_quantity), else_=0)).label(
                    "fbo_cancelled"
                ),
                func.sum(case((line.scheme == OrderScheme.FBS, line.quantity), else_=0)).label("fbs_ordered"),
            )
            .group_by(line.store_slug, line.article, line.day)
            .order_by(line.store_slug, line.article, line.day)
        )
        async with self.database.transaction() as connection:
            amounts = tuple(
                OzonOrderDay.model_validate(row) for row in (await connection.execute(statement)).mappings()
            )
            stale: frozenset[str] = frozenset(
                (
                    await connection.execute(
                        select(states.c.store_slug).where(
                            states.c.marketplace == Marketplace.OZON,
                            states.c.store_slug.in_(query.stores),
                            states.c.ok == 0,
                        )
                    )
                ).scalars()
            )
        if order_states is None:
            order_states = await AsyncOrdersRepository(self.database).state_evidence(query.stores)
        return OzonTurnoverSource(
            scope=query, today=calculation_day, amounts=amounts, stale_stores=stale, order_states=order_states
        )
