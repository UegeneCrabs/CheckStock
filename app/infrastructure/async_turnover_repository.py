from collections import defaultdict
from datetime import date, datetime

from sqlalchemy import JSON, String, and_, case, cast, func, or_, select, type_coerce

from app.core.constants import OZON_LOGISTICS, OZON_ORDERS, TIME, DatabaseDialect, Marketplace, OrderScheme
from app.dto.ozon_economics import OzonConfirmedDay, OzonOrderDay, OzonProductsQuery, OzonTurnoverData
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.economics_coverage_orm import economics_source_days
from app.infrastructure.orm import SalesOrderLineRecord, SalesSyncStateRecord
from app.infrastructure.ozon_logistics_orm import OzonFboHandoffRecord


class AsyncTurnoverRepository:
    def __init__(self, database: AsyncDatabase):
        self.database = database

    async def load(self, query: OzonProductsQuery) -> OzonTurnoverData:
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
            func.substr(delivered, 1, 10).between(day, datetime.now(TIME.moscow_timezone).date().isoformat()),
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
        statement = (
            select(
                orders.c.store_slug,
                orders.c.article,
                day.label("day"),
                func.sum(orders.c.order_amount - orders.c.cancelled_amount).label("amount"),
                func.sum(orders.c.order_amount).label("gross_amount"),
                func.sum(orders.c.cancelled_amount).label("cancelled_amount"),
                func.sum(orders.c.quantity - orders.c.cancelled_quantity).label("ordered"),
                func.sum(case((stage == "before", orders.c.cancelled_quantity), else_=0)).label(
                    "cancelled_before"
                ),
                func.sum(case((stage == "after", orders.c.cancelled_quantity), else_=0)).label(
                    "cancelled_after"
                ),
                func.sum(case((stage == "before", orders.c.cancelled_amount), else_=0)).label(
                    "early_cancelled_amount"
                ),
                func.sum(orders.c.sold_quantity).label("received"),
                func.sum(orders.c.cancelled_quantity).label("cancelled"),
                func.sum(case((orders.c.scheme == OrderScheme.FBS, orders.c.quantity), else_=0)).label(
                    "fbs_ordered"
                ),
            )
            .where(
                orders.c.marketplace == Marketplace.OZON,
                orders.c.store_slug.in_(query.stores),
                day.between(query.period_from.isoformat(), query.period_to.isoformat()),
            )
            .group_by(orders.c.store_slug, orders.c.article, day)
        )
        if query.article:
            statement = statement.where(orders.c.article == query.article)
        async with self.database.transaction() as connection:
            amounts = tuple(
                OzonOrderDay.model_validate(row) for row in (await connection.execute(statement)).mappings()
            )
            confirmed = tuple(
                OzonConfirmedDay.model_validate(row)
                for row in (
                    await connection.execute(
                        select(economics_source_days.c.store_slug, economics_source_days.c.day).where(
                            economics_source_days.c.marketplace == Marketplace.OZON,
                            economics_source_days.c.source == OZON_ORDERS.coverage_source,
                            economics_source_days.c.store_slug.in_(query.stores),
                            economics_source_days.c.day.between(
                                query.period_from.isoformat(), query.period_to.isoformat()
                            ),
                        )
                    )
                ).mappings()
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
        products: dict[tuple[str, str], list[OzonOrderDay]] = defaultdict(list)
        days: dict[str, set[date]] = defaultdict(set)
        for amount in amounts:
            products[amount.store_slug, amount.article].append(amount)
        for item in confirmed:
            days[item.store_slug].add(item.day)
        states_by_day = {
            (item.store_slug, item.day, item.scheme): item
            for item in await AsyncOrdersRepository(self.database).days(query.stores)
        }
        eligible: dict[str, set[date]] = defaultdict(set)
        updated = {}
        for store, cohort_day, _ in states_by_day:
            entries = tuple(states_by_day.get((store, cohort_day, scheme)) for scheme in OZON_ORDERS.schemes)
            if all(
                item is not None
                and item.listed
                and item.ok
                and (item.finalized or cohort_day == datetime.now(TIME.moscow_timezone).date())
                for item in entries
            ):
                eligible[store].add(cohort_day)
                updated[store, cohort_day] = min(item.attempted_at for item in entries if item is not None)
            if all(item is not None and item.finalized for item in entries):
                days[store].add(cohort_day)
        return OzonTurnoverData(
            products={key: tuple(rows) for key, rows in products.items()},
            confirmed_days={store: frozenset(values) for store, values in days.items()},
            stale_stores=stale,
            eligible_days={store: frozenset(values) for store, values in eligible.items()},
            updated_at=updated,
        )
