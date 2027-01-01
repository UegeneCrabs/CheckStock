import json
from collections.abc import Sequence, Set
from datetime import date, datetime, time
from decimal import Decimal

from app.core.constants import OZON_CABINET, OZON_MARGIN, TIME, OzonHistoryField, OzonPriceState
from app.dto.ozon_advertising import AdvertisingPeriod
from app.dto.ozon_analytics import OzonAnalyticsFunnelValue
from app.dto.ozon_history import (
    OzonHistoryDay,
    OzonHistoryEvidence,
    OzonHistoryFunnel,
    OzonHistoryFunnelSku,
    OzonHistoryQuery,
    OzonStockDay,
)
from app.dto.ozon_prices import PriceValue
from app.economics.ozon_margin import calculate_day
from app.economics.ozon_price_calculator import discount_percent
from app.ozon.advertising_normalizer import period_days, source_days, spend_summary, traffic_metrics
from app.ozon.advertising_read_index import AdvertisingReadIndex
from app.ozon.cabinet_normalizer import effective_buyout
from app.ozon.drr import metrics
from app.ozon.margin_normalizer import money
from app.ozon.turnover_normalizer import net_orders_count


def observed_price(value: PriceValue | None, day: date) -> Decimal | None:
    if value is None or value.state == OzonPriceState.CONFLICT or not value.received_at:
        return None
    return value.amount if value.received_at.astimezone(TIME.moscow_timezone).date() == day else None


def stale_price(value: PriceValue | None) -> bool:
    return value is not None and (value.stale or value.state != OzonPriceState.AVAILABLE)


def counter_sum(values: tuple[int | None, ...], complete: bool) -> int | None:
    if not values or None in values:
        return None
    total = sum(value for value in values if value is not None)
    return total if total or complete else None


def posting_confirms_sku(raw: str, sku: str, article: str) -> bool:
    if not sku.isdecimal():
        return False
    try:
        posting = json.loads(raw)
    except ValueError:
        return False
    products = posting.get("products") if isinstance(posting, dict) else None
    if not isinstance(products, list):
        return False
    offers = {
        offer.strip()
        for item in products
        if isinstance(item, dict)
        and str(item.get("sku")) == sku
        and isinstance(offer := item.get("offer_id"), str)
        and offer.strip()
    }
    return offers == {article}


def article_funnel(
    items: Sequence[OzonAnalyticsFunnelValue],
    *,
    catalog_sku: str | None,
    posting_skus: Set[str],
    complete: bool,
) -> OzonHistoryFunnel:
    unique: dict[str, OzonAnalyticsFunnelValue] = {}
    conflicting: set[str] = set()
    for item in items:
        if not item.sku:
            complete = False
            continue
        if item.sku in unique:
            complete = False
            if item != unique[item.sku]:
                conflicting.add(item.sku)
        else:
            unique[item.sku] = item
    for sku in conflicting:
        del unique[sku]
    return OzonHistoryFunnel(
        items=tuple(unique.values()),
        complete=complete and catalog_sku in unique and posting_skus <= unique.keys(),
    )


def history_days(
    query: OzonHistoryQuery, period: AdvertisingPeriod, evidence: OzonHistoryEvidence
) -> tuple[OzonHistoryDay, ...]:
    turnover = evidence.turnover
    orders = {row.day: row for row in turnover.products.get((query.store, query.article), ())}
    confirmed = turnover.confirmed_days.get(query.store, frozenset())
    eligible = turnover.eligible_days.get(query.store, frozenset())
    sources = AdvertisingReadIndex(source_days(period, evidence.advertising)).article(query.article)
    spending = spend_summary(period, sources, article=query.article, credentials_present=True)
    ads = {row.day: row for row in spending.days}
    stocks = {row.day: row for row in evidence.stocks}
    prices = {row.day: row for row in evidence.prices}
    buyouts = {row.day: row for row in evidence.buyouts if row.store_slug == query.store}
    margins = {
        row.day: row
        for row in evidence.margins
        if row.store_slug == query.store and row.article == query.article
    }
    result = []
    for day in period_days(period):
        partial = []
        stale = []
        order = orders.get(day)
        ordered = net_orders_count(order, confirmed=day in confirmed)
        known_orders = ordered is not None
        if known_orders and day not in confirmed:
            partial.append(OzonHistoryField.ORDERS)
        if known_orders and (day not in eligible or query.store in turnover.stale_stores):
            stale.append(OzonHistoryField.ORDERS)
        expense = ads[day]
        if expense.amount is not None and not expense.complete:
            partial.append(OzonHistoryField.ADS)
        if expense.amount is not None and expense.stale:
            stale.append(OzonHistoryField.ADS)
        margin = calculate_day(query.store, query.article, day, margins.get(day), turnover, expense)
        if margin.profit is not None:
            if margin.missing or margin.issues or day not in confirmed:
                partial.append(OzonHistoryField.MARGIN)
            if (
                OZON_MARGIN.sources_stale in margin.issues
                or day not in eligible
                or query.store in turnover.stale_stores
                or expense.stale
            ):
                stale.append(OzonHistoryField.MARGIN)
        margin_percent, profit = margin.margin_percent, margin.profit
        saved_margin = margins.get(day)
        if saved_margin and (margin.orders is None or not expense.margin_available):
            if (
                margin_percent is None
                and margin.expected_buyouts != 0
                and saved_margin.daily_margin_percent is not None
            ):
                margin_percent = saved_margin.daily_margin_percent
                stale.append(OzonHistoryField.MARGIN)
            if profit is None and saved_margin.daily_profit_rub is not None:
                profit = saved_margin.daily_profit_rub
                stale.append(OzonHistoryField.MARGIN)
        saved_buyout = buyouts.get(day)
        version = (
            OZON_CABINET.all_cancellations_buyout_version
            if saved_buyout and saved_buyout.formula_version == OZON_CABINET.all_cancellations_buyout_version
            else OZON_CABINET.buyout_formula_version
        )
        buyout = effective_buyout(
            query.article,
            saved_buyout,
            saved_buyout.observed_at
            if saved_buyout and saved_buyout.observed_at.astimezone(TIME.moscow_timezone).date() == day
            else datetime.combine(day, time.min, TIME.moscow_timezone),
            formula_version=version,
        )
        ratio = metrics(
            AdvertisingPeriod(start=day, end=day),
            turnover,
            sources,
            store=query.store,
            article=query.article,
            spending=spending,
            buyout=buyout,
        )
        if ratio.drr is not None and (not ratio.coverage.complete or day not in confirmed):
            partial.append(OzonHistoryField.DRR)
        if buyout.stale:
            stale.append(OzonHistoryField.DRR)
        stock = stocks.get(day, OzonStockDay(day=day))
        quantities = (stock.fbo, stock.fbs, stock.fulfillment)
        known_stock = tuple(value for value in quantities if value is not None)
        if known_stock and any(value is None for value in quantities):
            partial.append(OzonHistoryField.STOCK)
        price_day = prices.get(day)
        price = price_day.value if price_day else None
        price_amount = observed_price(price, day)
        supplier = observed_price(price_day.base, day) if price_day else None
        seller = observed_price(price_day.seller, day) if price_day else None
        wallet = observed_price(price_day.wallet, day) if price_day else None
        spp_percent = discount_percent(seller, price_amount)
        bank_percent = discount_percent(price_amount, wallet)
        coinvest = (
            money(spp_percent + bank_percent)
            if spp_percent is not None and bank_percent is not None
            else None
        )
        if (
            coinvest is not None
            and price_day is not None
            and any(stale_price(value) for value in (price_day.seller, price_day.value, price_day.wallet))
        ):
            stale.append(OzonHistoryField.COINVEST)
        funnel = evidence.funnel.get(day, OzonHistoryFunnel())
        items = funnel.items
        if items and not funnel.complete:
            partial.append(OzonHistoryField.FUNNEL)
        positions = {item.search_position for item in items}
        conversions = {item.cart_conversion for item in items}
        details: tuple[OzonHistoryFunnelSku, ...] = ()
        if len(positions) > 1 or len(conversions) > 1:
            details = tuple(OzonHistoryFunnelSku.model_validate(item) for item in items)
        traffic = traffic_metrics(AdvertisingPeriod(start=day, end=day), sources, article=query.article)
        if traffic.ctr is not None and not traffic.coverage.complete:
            partial.append(OzonHistoryField.AD_CTR)
        if traffic.coverage.stale:
            stale.append(OzonHistoryField.AD_CTR)
        if price_amount is not None and stale_price(price):
            stale.append(OzonHistoryField.PRICE)
        has_unit_result = margin_percent is not None or (
            profit is not None and margin.expected_buyouts is not None and margin.expected_buyouts > 0
        )
        result.append(
            OzonHistoryDay(
                buyout=buyout,
                buyout_formula_version=saved_buyout.formula_version if saved_buyout else None,
                date=day,
                orders_count=ordered,
                turnover_rub=order.amount if order else Decimal(0) if known_orders else None,
                advertising_rub=expense.amount,
                drr_percent=ratio.drr,
                buyout_percent=ratio.buyout_percent,
                stock_units=sum(known_stock) if known_stock else None,
                fbo_units=stock.fbo,
                fbs_units=stock.fbs,
                fulfillment_units=stock.fulfillment,
                price_with_spp_rub=price_amount,
                margin_rub=profit,
                margin_percent=margin_percent,
                logistics_estimated=has_unit_result and OZON_MARGIN.logistics_estimated in margin.issues,
                storage_estimated=margin.profit is not None
                and OZON_MARGIN.storage_estimated in margin.issues,
                sales_units=evidence.sales.get(day, 0 if day in confirmed else None),
                carts=counter_sum(tuple(item.carts for item in items), funnel.complete),
                card_views=counter_sum(tuple(item.card_views for item in items), funnel.complete),
                total_views=counter_sum(tuple(item.total_views for item in items), funnel.complete),
                search_position=items[0].search_position if len(positions) == 1 else None,
                cart_conversion=items[0].cart_conversion if len(conversions) == 1 else None,
                funnel_skus=details,
                ad_ctr=traffic.ctr,
                supplier_price=supplier,
                order_price=money(order.amount / order.ordered) if order and order.ordered > 0 else None,
                coinvest_percent=coinvest,
                partial_fields=tuple(partial),
                stale_fields=tuple(dict.fromkeys(stale)),
            )
        )
    return tuple(result)
