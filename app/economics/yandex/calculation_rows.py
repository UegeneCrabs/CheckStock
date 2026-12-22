from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date

from app.core.export_journal import product_diagnostics
from app.dto.yandex_economics import EconomicsResult
from app.dto.yandex_unit_economics import (
    YandexAddressedCalculation,
    YandexAddressedPeriodEconomics,
    YandexAdvertising,
    YandexCalculationDetail,
    YandexCalculationProduct,
    YandexCompactCoverage,
    YandexCoverage,
    YandexCurrentEconomics,
    YandexDisplayPrice,
    YandexHistoryDay,
    YandexMarginCoverage,
    YandexPeriodEconomics,
    YandexResolvedPrices,
    YandexStockDemand,
)
from app.economics.completeness import describe
from app.economics.daily_calculation import calculate as calculate_daily
from app.repositories import daily_economics, yandex_economics, yandex_storefront
from app.repositories import unit_economics_yandex as metrics
from app.repositories.yandex_source_values import ArticleSourceValues
from app.repositories.yandex_storefront import ArticlePrice
from app.yandex import economics
from app.yandex import economics_shared as shared
from app.yandex.economics_advertising import calculation_week
from app.yandex.economics_days import (
    CalculationDay,
    CalculationPeriodSources,
    SavedCalculationDay,
    resolve_calculation_period,
)
from app.yandex.economics_models import (
    CurrentDayMetrics,
    EconomicsContext,
    EconomicsSource,
    LedgerDay,
    SettingsRecord,
)


@dataclass(frozen=True, slots=True)
class CalculationRowInputs:
    article: str
    source_1c: ArticleSourceValues | None
    price: ArticlePrice | None
    buyout_percent: float
    turnover: float | None
    orders: int | None
    turnover_coverage: YandexCoverage | None
    advertising: YandexAdvertising
    demand: YandexStockDemand
    errors: list[str]


@dataclass(frozen=True, slots=True)
class CurrentProductResult:
    economics: YandexCurrentEconomics
    errors: list[str]
    calculator: YandexCalculationDetail | None


def _history_day(day: CalculationDay) -> YandexHistoryDay:
    return YandexHistoryDay(
        day=date.fromisoformat(day.day),
        orders_count=day.orders_count,
        net_orders_count=day.net_orders_count,
        expected_buyouts=day.expected_buyouts,
        advertising_spend=day.advertising_spend,
        profit=day.profit,
        purchase_value=day.purchase_value,
        complete=day.complete,
        status=day.status,
        messages=["Не учтены / неизвестны: " + ", ".join(describe(day.missing, day.day))]
        if day.missing
        else [],
        missing=list(day.missing),
        calculation_version=day.calculation_version,
    )


def build_calculation_rows(
    store: str,
    inputs: list[CalculationRowInputs],
    history: metrics.CalculationHistory,
    *,
    start: date,
    end: date,
    today: date,
    addressed: bool,
) -> list[YandexAddressedCalculation | YandexCalculationProduct]:
    if not inputs:
        return []
    key = today.isoformat()
    articles = tuple(row.article for row in inputs)
    if len(articles) == 1:
        settings = [
            SettingsRecord(
                article=row.article, scheme=row.scheme, updated_at=row.updated_at, values=row.values
            )
            for row in yandex_economics.get_calculation_settings(store, articles[0])
        ]
    else:
        settings = [
            SettingsRecord.model_validate(row) for row in yandex_economics.all_settings(store).values()
        ]
    cache = EconomicsContext(
        sources=[
            EconomicsSource(article=sku, source=name, **row)
            for (sku, name), row in yandex_economics.current_sources(store, articles).items()
            if not name.startswith("migration:") and isinstance(row["values"], dict)
        ],
        settings=settings,
        day_records=[
            LedgerDay.model_validate({**row, "article": sku})
            for sku, row in daily_economics.day_records(
                metrics.MARKETPLACE, store, key, articles=articles
            ).items()
        ],
        day_records_day=key,
    )
    ledgers = {row.article: row for row in cache.day_records}
    if addressed:
        cache.advertising_week = calculation_week(today, history)

    def calculate_current(item: CalculationRowInputs, day: CurrentDayMetrics) -> CurrentProductResult:
        article = item.article
        if addressed:
            config = economics.detail(
                store,
                article,
                today=today,
                state_cache=cache,
                source_1c=item.source_1c,
                price=item.price,
                buyout_percent=item.buyout_percent,
                daily_metrics=day,
                include_history=False,
            )
            values, result, day_result = config.values, config.result, config.day_result
            net_orders, spend, issues = (
                config.net_orders_count,
                config.advertising_spend,
                config.current_issues,
            )
        else:
            config = economics.current_inputs(
                store,
                article,
                "FBY",
                today=today,
                state_cache=cache,
                source_1c=item.source_1c,
                price=item.price,
                buyout_percent=item.buyout_percent,
            )
            ledger = ledgers.get(article)
            spend, orders, cancellations = day.spend, day.orders, day.cancel_count
            day_issues = day.issues
            if ledger:
                config.values = ledger.values
                overrides = ledger.overrides.model_dump(exclude_unset=True)
                orders = overrides.get("orders_count", orders)
                spend = overrides.get("advertising_spend", spend)
                day_issues = [
                    issue
                    for issue in day_issues
                    if not ("расходы на рекламу" in issue and spend is not None)
                    and not ("заказы за сегодня" in issue and orders is not None)
                ]
            values = config.values
            net_orders = max(orders - (cancellations or 0), 0) if orders is not None else None
            result = EconomicsResult.model_validate(
                economics.calculate(
                    values.model_dump(exclude_unset=True), advertising_spend=spend, orders_count=net_orders
                )
            )
            config.result = result
            day_result = EconomicsResult.model_validate(
                calculate_daily(
                    metrics.MARKETPLACE,
                    {
                        **values.model_dump(exclude_unset=True),
                        "orders_count": orders,
                        "cancel_count": cancellations,
                        "advertising_spend": spend,
                    },
                )[1]
            )
            issues = economics.current_issues(
                config,
                CurrentDayMetrics(
                    spend=spend, orders=net_orders, cancel_count=cancellations, issues=day_issues
                ),
            )
        required_inputs = economics.calculate(values.model_dump(exclude_unset=True), without_advertising=True)
        errors = list(
            dict.fromkeys(
                item.errors
                + issues.margin
                + [issue for issue in issues.roi if not issue.startswith("Сегодня нет выкупленных товаров")]
                + required_inputs["messages"]
            )
        )
        current = YandexCurrentEconomics(
            margin=result.margin,
            roi=result.roi,
            orders=net_orders,
            buyout_percent=values.buyout_percent,
            advertising_spend=spend,
            period_to=today,
            day_profit=day_result.day_profit,
            expected_buyouts=day_result.expected_buyouts,
            day_purchase_value=day_result.purchase_value,
            purchase_value=values.purchase_price,
            complete=result.complete,
            daily_complete=day_result.daily_complete,
            daily_messages=day_result.daily_messages,
            status=result.status,
            messages=result.messages,
            missing=result.missing,
            issues=issues,
        )
        calculator = (
            YandexCalculationDetail.model_validate(
                {**config.model_dump(exclude_unset=True), "history": []}, extra="ignore"
            )
            if addressed
            else None
        )
        return CurrentProductResult(current, errors, calculator)

    expected = metrics.days_between(start.isoformat(), end.isoformat())
    saved, orders, advertising = defaultdict(list), defaultdict(list), defaultdict(list)
    for row in yandex_economics.history(store, expected[0], expected[-1], articles=articles):
        saved[row["article"]].append(row)
    for row in history.orders.rows:
        orders[row.article].append(row)
    for row in history.advertising.rows:
        advertising[row.article].append(row)
    order_days = history.orders.loaded_days
    ad_days = history.advertising.loaded_days
    issues = []
    if key not in ad_days:
        issues.append(f"Не загружены расходы на рекламу за сегодня ({key}, МСК).")
    if key not in order_days:
        issues.append(f"Не загружены заказы за сегодня ({key}, МСК).")
    result = []
    diagnostics = []
    for item in inputs:
        article = item.article
        current_orders = [row for row in orders[article] if row.day == key]
        day_metrics = CurrentDayMetrics(
            spend=sum(row.spend or 0.0 for row in advertising[article] if row.day == key)
            if key in ad_days
            else None,
            orders=sum(row.orders_count or 0 for row in current_orders) if key in order_days else None,
            cancel_count=sum(row.cancel_count or 0 for row in current_orders) if key in order_days else None,
            issues=issues,
        )
        price_row = item.price
        pricing = yandex_storefront.resolved_prices(price_row)
        current = calculate_current(item, day_metrics)
        days = resolve_calculation_period(
            CalculationPeriodSources(
                expected,
                [
                    SavedCalculationDay(
                        day=row["day"],
                        inputs=row.get("inputs") or {},
                        overrides=row.get("overrides") or {},
                        calculation_version=row.get("calculation_version"),
                    )
                    for row in shared.history(saved[article], article)
                ],
                orders[article],
                advertising[article],
                order_days,
                ad_days,
            )
        )
        daily = [
            {
                "day": day.day,
                "advertising_spend": day.advertising_spend,
                "profit": day.profit,
                "purchase_value": day.purchase_value,
                "missing": day.missing,
            }
            for day in days
        ]
        period = economics.aggregate(daily, expected)
        profit = period["margin"]
        totals = {
            "turnover": item.turnover,
            "orders": item.orders,
            "turnover_coverage": item.turnover_coverage,
            "margin": profit,
            "profit": profit,
            "roi_profit": profit,
            "roi": period["roi"],
            "purchase_value": period["purchase_value"],
            "roi_purchase_value": period["roi_purchase_value"],
            "unallocated_advertising": period["unallocated_advertising"],
        }
        seller, buyer, pay = pricing.seller_price, pricing.buyer_price, pricing.pay_price
        last_known_buyer_price = price_row.buyer_price if price_row is not None else None
        price_check = YandexResolvedPrices.model_validate(
            {
                **asdict(pricing),
                "status": price_row.status if price_row is not None else "pending",
                "last_known_buyer_price": last_known_buyer_price,
                "is_stale": last_known_buyer_price is not None and buyer is None,
                "seller_fresh": pricing.origins.seller_price == "API: цена продавца",
            },
            extra="ignore",
        )
        fields = {
            "store_slug": store,
            "article": article,
            "price": YandexDisplayPrice(current=seller, with_spp=buyer, with_wallet=pay),
            "price_check": price_check,
            "current_economics": current.economics,
            "advertising": item.advertising,
            "stock": item.demand,
            "data_errors": current.errors,
        }
        if current.calculator is not None:
            coverage = YandexMarginCoverage.model_validate(period["coverage"])
            product = YandexAddressedCalculation(
                **fields,
                economics_7d=YandexAddressedPeriodEconomics(
                    **totals,
                    margin_coverage=coverage,
                    roi_coverage=coverage,
                    complete=period["complete"],
                    messages=period["messages"],
                ),
                ym_economics=current.calculator.model_copy(
                    update={"history": [_history_day(day) for day in days]}
                ),
            )
        else:
            product = YandexCalculationProduct(
                **fields,
                economics_7d=YandexPeriodEconomics(
                    **totals,
                    coverage=YandexCompactCoverage.model_validate(period["coverage"], extra="ignore"),
                ),
            )
        result.append(product)
        diagnostics.append(
            {
                "store_slug": store,
                "article": article,
                "data_errors": current.errors,
                "current_economics": {"issues": current.economics.issues.model_dump()},
                "economics_7d": {
                    "turnover_coverage": item.turnover_coverage.model_dump(mode="json")
                    if item.turnover_coverage
                    else None,
                    "margin_coverage": period["coverage"],
                    "roi_coverage": period["coverage"],
                },
            }
        )
    product_diagnostics(metrics.MARKETPLACE, diagnostics)
    return result
