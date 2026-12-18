from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from app.application.ozon_report_work import report_items
from app.core.constants import (
    OZON_ADVERTISING,
    AdvertisingSource,
    AdvertisingState,
    OzonPriceState,
    OzonStockView,
    ProcurementAdReason,
    ProcurementIssue,
    ProcurementPriceIssue,
)
from app.dto.ozon_advertising import AdvertisingPeriod, AdvertisingSourceDay
from app.dto.ozon_analytics import OzonAnalyticsPrice
from app.dto.ozon_economics import OzonProductsQuery
from app.dto.ozon_prices import PriceValue
from app.dto.ozon_procurement import ProcurementAd, ProcurementError, ProcurementItem
from app.economics.ozon_margin import calculate_day
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_orders_repository import AsyncOrdersRepository
from app.infrastructure.async_prices_repository import stored_price_values
from app.infrastructure.async_turnover_repository import AsyncTurnoverRepository
from app.infrastructure.ozon_article_reports import article_advertising_history
from app.infrastructure.ozon_economics_repository import OzonEconomicsRepository
from app.infrastructure.ozon_list_revision import RevisionReader
from app.infrastructure.ozon_margin_repository import OzonMarginRepository
from app.infrastructure.ozon_prices_orm import OzonPriceDailyRecord
from app.ozon.advertising_normalizer import daily_expense, kind_source, source_days, spend_summary
from app.ozon.advertising_read_index import AdvertisingReadIndex
from app.ozon.history_normalizer import observed_price


@dataclass(frozen=True, slots=True, kw_only=True)
class _ObservedPrice:
    amount: Decimal | None = None
    issue: ProcurementPriceIssue | None = None


def _observation(value: PriceValue | None, day: date) -> _ObservedPrice:
    amount = observed_price(value, day)
    if amount is not None or value is None:
        return _ObservedPrice(amount=amount)
    if value.state == OzonPriceState.CONFLICT:
        return _ObservedPrice(issue=ProcurementPriceIssue.CONFLICT)
    if value.amount is None:
        if value.state == OzonPriceState.MISSING and value.received_at is None:
            return _ObservedPrice()
        return _ObservedPrice(issue=ProcurementPriceIssue.AMOUNT)
    if value.received_at is None:
        return _ObservedPrice(issue=ProcurementPriceIssue.TIME)
    return _ObservedPrice(issue=ProcurementPriceIssue.DATE)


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


class OzonProcurementRepository:
    def __init__(
        self, database: AsyncDatabase, article_daily_path: Path | None, revision: RevisionReader
    ) -> None:
        self.database = database
        self.article_daily_path = article_daily_path
        self.revision = revision

    async def _prices(self, stores: tuple[str, ...], day: date) -> tuple[OzonAnalyticsPrice, ...]:
        prices = table_for(OzonPriceDailyRecord).c
        query = select(prices.store_slug, prices.offer_id, prices.product_id, prices.last_payload).where(
            prices.store_slug.in_(stores), prices.day == day.isoformat()
        )
        async with self.database.transaction() as connection:
            rows = await connection.execute(query)
        return tuple(
            OzonAnalyticsPrice(
                store_slug=row.store_slug,
                article=row.offer_id,
                product_id=row.product_id,
                day=day,
                values=stored_price_values(row.last_payload),
            )
            for row in rows
        )

    async def load(self, stores: tuple[str, ...], day: date) -> tuple[ProcurementItem, ...]:
        before = await self.revision()
        today = day + timedelta(days=1)
        period = AdvertisingPeriod(start=day, end=day)
        reports = await article_advertising_history(
            self.database, self.article_daily_path, stores, period, ""
        )
        catalog = await OzonEconomicsRepository(
            self.database, article_daily_path=self.article_daily_path
        ).catalog(stores, stock_view=OzonStockView.ALL, today=today)
        selected = {product.store_slug for product in catalog.products}
        required = {kind_source(kind) for kind in OZON_ADVERTISING.required_spend_kinds}
        indexes = {}
        issues: dict[str, tuple[ProcurementAd, ...]] = {}
        empty: list[ProcurementAd] = []
        for store in stores:
            statuses = tuple(report for report in reports if report.store_slug == store)
            attempted = frozenset(
                status.source for status in statuses if status.period.start <= day <= status.period.end
            )
            sources = source_days(period, statuses)
            indexes[store] = AdvertisingReadIndex(sources)
            issues[store] = tuple(
                ProcurementAd(
                    store=store,
                    source=report.source.name,
                    reason=reason,
                    absent=reason == ProcurementAdReason.ABSENT,
                    empty_store=store not in selected,
                )
                for report in sources
                if report.source in required
                if (reason := _advertising_reason(store, report, attempted)) is not None
            )
            if store not in selected:
                empty.extend(issues[store])
        prices = {
            (item.store_slug, item.product_id, item.article): item.values
            for item in await self._prices(stores, day)
        }
        margins = {
            (item.store_slug, item.article): item
            for item in await OzonMarginRepository(self.database).history(stores, day, day)
            if item.day == day
        }
        states = await AsyncOrdersRepository(self.database).state_evidence(stores, day, day)
        turnover = await AsyncTurnoverRepository(self.database).load(
            OzonProductsQuery(stores=stores, period_from=day, period_to=day), today=today, order_states=states
        )
        if await self.revision() != before:
            raise ProcurementError(ProcurementIssue.REVISION)

        result: list[ProcurementItem] = []
        async for product in report_items(catalog.products):
            store, article = product.store_slug, product.article
            snapshot = margins.get((store, article))
            price = prices.get((store, product.mp_product_id, article)) if product.mp_product_id else None
            seller = _observation(price.seller_price if price else None, day)
            storefront = _observation(price.black_price if price else None, day)
            card = _observation(price.green_price if price else None, day)
            expenses = None
            if not issues[store]:
                expenses = spend_summary(
                    period,
                    indexes[store].article(article),
                    article=article,
                    credentials_present=True,
                ).days[0]
            result.append(
                ProcurementItem(
                    product=product,
                    seller=seller.amount,
                    seller_issue=seller.issue,
                    storefront=storefront.amount,
                    storefront_issue=storefront.issue,
                    card=card.amount,
                    card_issue=card.issue,
                    advertising=issues[store] if result else (*issues[store], *empty),
                    has_margin_snapshot=snapshot is not None,
                    economics=calculate_day(store, article, day, snapshot, turnover, expenses),
                )
            )
        return tuple(result)
