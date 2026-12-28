from collections import defaultdict
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

from sqlalchemy import literal, select

from app.application.ozon_report_work import report_items
from app.core.constants import (
    OZON_ADVERTISING,
    TIME,
    AdvertisingSource,
    AdvertisingState,
    OzonPriceState,
    OzonStockView,
    ProcurementAdReason,
    ProcurementIssue,
    ProcurementPriceIssue,
)
from app.core.stores import StoreSlug
from app.dto.ozon_advertising import AdvertisingPeriod, AdvertisingSourceDay, AdvertisingSpendDay
from app.dto.ozon_cabinet import OzonProductGoals
from app.dto.ozon_economics import OzonCalculatorMetrics, OzonCatalogProduct, OzonProductsQuery
from app.dto.ozon_prices import PriceValue
from app.dto.ozon_procurement import (
    ProcurementAd,
    ProcurementDates,
    ProcurementError,
    ProcurementEvidence,
    ProcurementItem,
    RecoveryReport,
    Restoration,
)
from app.economics.ozon_margin import calculate_day
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.async_turnover_repository import AsyncTurnoverRepository
from app.infrastructure.ozon_article_reports import article_advertising_history
from app.infrastructure.ozon_cabinet_repository import OzonCabinetRepository
from app.infrastructure.ozon_economics_repository import OzonEconomicsRepository
from app.infrastructure.ozon_list_revision import RevisionReader
from app.infrastructure.ozon_margin_orm import OzonMarginDailyRecord
from app.infrastructure.ozon_prices_orm import OzonPriceDailyRecord
from app.infrastructure.ozon_procurement_economics import procurement_economics
from app.infrastructure.ozon_procurement_orm import (
    OzonProcurementPriceRecord,
    ProcurementDailyRecord,
    ProcurementRecoveryRecord,
)
from app.infrastructure.ozon_procurement_prices import ProcurementPrice, ProcurementPrices, procurement_prices
from app.ozon import drr, tokens
from app.ozon.advertising_normalizer import (
    daily_expense,
    kind_source,
    period_days,
    source_days,
    spend_days,
    spend_summary,
)
from app.ozon.advertising_read_index import AdvertisingReadIndex


def _advertising_reason(
    store: str, report: AdvertisingSourceDay, attempted: frozenset[AdvertisingSource]
) -> ProcurementAdReason | None:
    if report.snapshot is None:
        if report.state == AdvertisingState.ERROR:
            return ProcurementAdReason.ERROR
        if report.state == AdvertisingState.NO_CREDENTIALS:
            return ProcurementAdReason.CREDENTIALS
        optional = (store, report.source) in OZON_ADVERTISING.optional_campaign_sources
        if optional and report.historical_campaign_absent:
            return ProcurementAdReason.ABSENT
        if report.source not in attempted:
            return ProcurementAdReason.NOT_ATTEMPTED
        return ProcurementAdReason.MISSING
    if not report.snapshot.finalized:
        return ProcurementAdReason.PRELIMINARY
    if report.stale:
        return ProcurementAdReason.STALE
    for kind in OZON_ADVERTISING.required_spend_kinds:
        if kind_source(kind) != report.source:
            continue
        expense = daily_expense(kind, report, article="", credentials_present=True)
        if expense.state != AdvertisingState.READY or expense.amount is None:
            return ProcurementAdReason.UNALLOCATED
    return None


def _drr_issue(metrics: OzonCalculatorMetrics) -> ProcurementIssue | None:
    if metrics.total_drr is not None:
        return None
    if (metrics.turnover is not None and metrics.turnover <= 0) or (
        metrics.buyout_percent is not None and metrics.buyout_percent <= 0
    ):
        return None
    if metrics.turnover is None:
        return ProcurementIssue.ORDERS
    if metrics.buyout_percent is None:
        return ProcurementIssue.BUYOUT
    return ProcurementIssue.PENDING


class OzonProcurementRepository:
    def __init__(
        self, database: AsyncDatabase, article_daily_path: Path | None, revision: RevisionReader
    ) -> None:
        self.database = database
        self.article_daily_path = article_daily_path
        self.revision = revision

    async def _historical_products(
        self, stores: tuple[str, ...], day: date
    ) -> tuple[OzonCatalogProduct, ...]:
        prices = table_for(OzonPriceDailyRecord).c
        fields = table_for(OzonProcurementPriceRecord).c
        daily = table_for(ProcurementDailyRecord).c
        margin = table_for(OzonMarginDailyRecord).c
        keys = (
            select(prices.store_slug, prices.offer_id, prices.product_id)
            .where(prices.store_slug.in_(stores), prices.day == day.isoformat())
            .union(
                select(fields.store_slug, fields.offer_id, fields.product_id).where(
                    fields.store_slug.in_(stores), fields.day == day.isoformat()
                ),
                select(daily.store_slug, daily.article, daily.product_id).where(
                    daily.store_slug.in_(stores), daily.day == day.isoformat()
                ),
                select(margin.store_slug, margin.article, literal(None)).where(
                    margin.store_slug.in_(stores), margin.day == day.isoformat()
                ),
            )
        )
        cards: dict[tuple[str, str], set[str]] = defaultdict(set)
        async with self.database.transaction() as connection:
            for store, article, product_id in await connection.execute(keys):
                ids = cards[store, article]
                if product_id:
                    ids.add(product_id)
        return tuple(
            OzonCatalogProduct(
                id=f"ozon:{store}:{article}",
                store_slug=store,
                store_name=store,
                article=article,
                barcode=None,
                name=article,
                image_url=None,
                mp_sku=None,
                mp_product_id=next(iter(ids)) if len(ids) == 1 else None,
            )
            for (store, article), ids in sorted(cards.items())
        )

    async def _operations(self, stores: tuple[str, ...], day: date) -> tuple[RecoveryReport, ...]:
        ops = table_for(ProcurementRecoveryRecord).c
        async with self.database.transaction() as connection:
            saved = await connection.scalars(
                select(ops.payload).where(
                    ops.day.in_((day.isoformat(), (day - timedelta(days=1)).isoformat())), ops.cancelled == 0
                )
            )
        return tuple(
            report
            for payload in saved
            if (report := RecoveryReport.model_validate_json(payload)).day in (day, day - timedelta(days=1))
            and set(stores).intersection(report.stores)
        )

    async def load(
        self, stores: tuple[StoreSlug, ...], day: date, *, historical: bool = False
    ) -> tuple[ProcurementItem, ...]:
        before = await self.revision()
        today = day + timedelta(days=1)
        period = (
            AdvertisingPeriod(start=day, end=day) if historical else drr.calculator_advertising_period(today)
        )
        snapshot_at = min(
            datetime.now(UTC), datetime.combine(today, time.max, TIME.moscow_timezone)
        ).astimezone(UTC)
        reports = await article_advertising_history(
            self.database, self.article_daily_path, stores, period, ""
        )
        products = (
            await self._historical_products(stores, day)
            if historical
            else (
                await OzonEconomicsRepository(
                    self.database, article_daily_path=self.article_daily_path
                ).catalog(stores, stock_view=OzonStockView.ALL, today=today)
            ).products
        )
        selected = {product.store_slug for product in products}
        required = {kind_source(kind) for kind in OZON_ADVERTISING.required_spend_kinds}
        indexes: dict[str, AdvertisingReadIndex] = {}
        configured: dict[str, bool] = {}
        defaults: dict[str, dict[date, AdvertisingSpendDay]] = {}
        days = period_days(period)
        issues: dict[str, tuple[ProcurementAd, ...]] = {}
        empty: list[ProcurementAd] = []
        store: str
        for store in stores:
            configured[store] = historical or tokens.has_performance_credentials(store)
            statuses = tuple(report for report in reports if report.store_slug == store)
            attempted = frozenset(
                status.source for status in statuses if status.period.start <= day <= status.period.end
            )
            sources = source_days(period, statuses)
            indexes[store] = AdvertisingReadIndex(sources)
            defaults[store] = {
                item.day: item
                for item in spend_days(
                    days, indexes[store].unallocated(), article="", credentials_present=configured[store]
                )
            }
            issues[store] = tuple(
                ProcurementAd(
                    store=store,
                    source=report.source.name,
                    reason=reason,
                    absent=reason == ProcurementAdReason.ABSENT,
                    empty_store=store not in selected,
                )
                for report in sources
                if report.day == day and report.source in required
                if (reason := _advertising_reason(store, report, attempted)) is not None
            )
            if store not in selected:
                empty.extend(issues[store])
        operations = await self._operations(stores, day)
        additions: dict[tuple[str, str, str], list[ProcurementEvidence]] = defaultdict(list)
        references: dict[tuple[str, str, str], list[Restoration]] = defaultdict(list)
        prices = {
            (p.store_slug, p.offer_id, p.product_id): p
            for p in await procurement_prices(self.database, stores, day)
        }
        for operation in sorted(operations, key=lambda op: op.day, reverse=True):
            for entry in operation.additions:
                key = entry.store_slug, entry.article, entry.product_id
                if entry.day != operation.day or entry.store_slug not in stores:
                    continue
                if entry.field in ProcurementDates._fields:
                    restored = _restore_price(key, prices.get(key), entry)
                    if restored is None:
                        continue
                    prices[key] = restored
                elif entry.day != day:
                    continue
                additions[key].append(entry)
                references[key].append(Restoration(operation.version, entry.field))
        margins = {
            (item.store_slug, item.article): item
            for item in await procurement_economics(
                self.database,
                stores,
                day,
                products,
                prices=tuple(prices.values()),
                recovered=tuple(e for group in additions.values() for e in group),
            )
        }
        states = await AsyncOrdersRepository(self.database).state_evidence(stores, period.start, day)
        query = OzonProductsQuery(stores=stores, period_from=period.start, period_to=day)
        orders = await AsyncTurnoverRepository(self.database).read(query, today=today, order_states=states)
        turnover = orders.view(query)
        daily = turnover
        if not historical:
            daily = orders.view(query.model_copy(update={"period_from": day}))
            daily = replace(
                daily,
                stale_stores=frozenset(
                    slug for slug in stores if day not in daily.eligible_days.get(slug, ())
                ),
            )
        cabinets = (
            None
            if historical
            else await OzonCabinetRepository(self.database).parameters(stores, today, snapshot_at)
        )
        if await self.revision() != before:
            raise ProcurementError(ProcurementIssue.REVISION)

        result: list[ProcurementItem] = []
        goals = OzonProductGoals()
        async for product in report_items(products):
            store, article = product.store_slug, product.article
            economic = margins[store, article]
            snapshot = economic.snapshot
            card_key = store, article, product.mp_product_id or ""
            price = prices.get(card_key) if product.mp_product_id else None
            unavailable = ProcurementPrice(
                issue=None if product.mp_product_id else ProcurementPriceIssue.IDENTITY
            )
            seller = price.seller if price else unavailable
            storefront = price.storefront if price else unavailable
            card = price.card if price else unavailable
            reports_for_product = indexes[store].article(article)
            spending = spend_summary(
                period,
                reports_for_product,
                article=article,
                credentials_present=configured[store],
                defaults=defaults[store],
            )
            expenses = None if issues[store] else spending.days[-1]
            metrics = (
                drr.calculator(
                    today,
                    turnover,
                    reports_for_product,
                    store=store,
                    article=article,
                    buyout=cabinets[store].for_product(article, None, goals).buyout,
                    credentials_present=configured[store],
                    spending=spending,
                )
                if cabinets is not None
                else None
            )
            result.append(
                ProcurementItem(
                    product=product,
                    restorations=tuple(references.get(card_key, ())),
                    origins=(
                        *economic.origins,
                        *(
                            f"{field} {v.value.source or 'price_history'} {v.value.received_at.isoformat()}"
                            for field, v in zip(
                                ProcurementDates._fields, (seller, storefront, card), strict=True
                            )
                            if v.value
                            and v.value.received_at
                            and not any(r.field == field for r in references.get(card_key, ()))
                        ),
                    ),
                    recovered=len(additions.get(card_key, ())),
                    buyout=economic.buyout,
                    economics_reason=economic.reason,
                    dates=ProcurementDates(seller.day, storefront.day, card.day),
                    seller=seller.amount,
                    seller_issue=seller.issue,
                    storefront=storefront.amount,
                    storefront_issue=storefront.issue,
                    card=card.amount,
                    card_issue=card.issue,
                    advertising=issues[store] if result else (*issues[store], *empty),
                    has_margin_snapshot=snapshot is not None,
                    economics=calculate_day(store, article, day, snapshot, daily, expenses),
                    drr=metrics.total_drr if metrics else None,
                    drr_issue=_drr_issue(metrics) if metrics else None,
                )
            )
        return tuple(result)


def _restore_price(
    key: tuple[str, str, str], price: ProcurementPrices | None, entry: ProcurementEvidence
) -> ProcurementPrices | None:
    empty = ProcurementPrice()
    price = price or ProcurementPrices(
        store_slug=key[0],
        offer_id=key[1],
        product_id=key[2],
        seller=empty,
        storefront=empty,
        card=empty,
        commission=None,
    )
    current: ProcurementPrice = getattr(price, entry.field)
    if (current.day and current.day >= entry.day) or current.issue in (
        ProcurementPriceIssue.AMBIGUOUS,
        ProcurementPriceIssue.CONFLICT,
    ):
        return None
    value = PriceValue(
        amount=entry.amount, received_at=entry.received_at, state=OzonPriceState.AVAILABLE, currency="RUB"
    )
    restored = ProcurementPrice(value=value)
    if entry.field == "seller":
        return replace(price, seller=restored)
    if entry.field == "storefront":
        return replace(price, storefront=restored)
    return replace(price, card=restored)
