"""Persistent YM economics. Reads never call marketplace APIs or write snapshots."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict, replace
from datetime import date, datetime, timedelta

from app.core.constants import YANDEX_ECONOMICS
from app.core.domain import MOSCOW_TIMEZONE
from app.core.stores import StoreSlug
from app.dto.yandex_economics import (
    AdvertisingDay,
    EconomicsOrigins,
    EconomicsResult,
    EconomicsValues,
    SalesOrderDay,
    StoredValues,
)
from app.dto.yandex_unit_economics import YandexLoadedProduct
from app.economics.report_sources import ReportSources
from app.economics.wb.calculations import resolve_buyout_percent
from app.jobs.locks import hold
from app.repositories import unit_economics_yandex as metrics
from app.repositories import yandex_economics as repository
from app.repositories import yandex_source_values, yandex_storefront
from app.repositories.yandex_source_values import ArticleSourceValues
from app.repositories.yandex_storefront import ArticlePrice
from app.yandex import economics_shared as shared
from app.yandex.category_commissions import SOURCE as CATEGORY_COMMISSION_SOURCE
from app.yandex.category_commissions import commission_value
from app.yandex.economics_advertising import apply_calculator_drr, product_drr, weekly_history
from app.yandex.economics_calculation import (
    CABINET_DEFAULTS,
    REMOVED_FIELDS,
    VERSION,
    aggregate,
    break_even_prices,
    calculate,
    delivery_components,
    resolve,
    sheet_logistics,
)
from app.yandex.economics_days import resolve_period
from app.yandex.economics_diagnostics import current_issues
from app.yandex.economics_models import (
    BuyoutSettings,
    BuyoutSnapshot,
    CapturedEconomics,
    CurrentDayMetrics,
    CurrentMetricHistory,
    EconomicsContext,
    EconomicsDetail,
    EconomicsHistoryDay,
    EconomicsSource,
    EconomicsState,
    EconomicsTariff,
    ImportedValues,
    LedgerDay,
    MigrationSource,
    PeriodResult,
    PriceRecord,
    SettingsRecord,
    SourceValues,
    TariffMatch,
    YandexArticle,
    article_rows,
)
from app.yandex.price_calculation import discounted_price


def context(
    store: str,
    *,
    sources: ReportSources | None = None,
    articles: Iterable[YandexArticle] | None = None,
    include_day_inputs: bool = True,
) -> EconomicsContext:
    read = sources.read if sources is not None else lambda loader, *args: loader(*args)
    source_loader = repository.sources if include_day_inputs else repository.current_sources
    records = read(source_loader, store, articles) if articles is not None else read(source_loader, store)
    return EconomicsContext(
        sources=[
            EconomicsSource(article=sku, source=name, **row)
            for (sku, name), row in records.items()
            if not name.startswith("migration:") and isinstance(row["values"], dict)
        ],
        migrations=[
            MigrationSource(article=sku, source=name, **row)
            for (sku, name), row in records.items()
            if name.startswith("migration:") or not isinstance(row["values"], dict)
        ],
        settings=[
            SettingsRecord.model_validate(row) for row in read(repository.all_settings, store).values()
        ],
        source_1c=[
            ImportedValues.model_validate(row)
            for row in read(yandex_source_values.get_values, store).values()
        ],
        prices=[
            PriceRecord.model_validate(row) for row in read(yandex_storefront.get_prices, store).values()
        ],
        buyout=BuyoutSnapshot.model_validate(read(metrics.get_snapshots, store).get("buyout", {})),
        buyout_settings=BuyoutSettings.model_validate(read(metrics.get_buyout_settings, store)),
    )


def effective(
    store: str,
    article: str,
    scheme: str,
    *,
    scenario: EconomicsValues | None = None,
    state_cache: EconomicsContext | None = None,
    estimate_tariff: bool = False,
    source_1c: ArticleSourceValues | None = None,
    price: ArticlePrice | None = None,
    buyout_percent: float | None = None,
) -> EconomicsState:
    """Current quotes must match; planning can keep the last compatible saved tariff."""
    cache = (
        state_cache
        if state_cache is not None
        else context(store, articles=(YandexArticle(article),), include_day_inputs=False)
    )
    scenario_values = scenario.model_dump(exclude_unset=True) if scenario is not None else {}
    saved_sources = {(row.article, row.source): row for row in article_rows(cache.sources, article)}
    seed = saved_sources.get((article, "initial:FBY")) or saved_sources.get((article, "initial:FBS"))
    catalog = saved_sources.get((article, "catalog"))
    category = saved_sources.get((article, "category"))
    category_values = category.values.model_dump(exclude_unset=True) if category else {}
    settings = {
        (row.article, row.scheme): row.model_dump(exclude_unset=True)
        for sku in ("", article)
        for row in article_rows(cache.settings, sku)
    }
    cabinet = shared.settings(settings, "")
    product = shared.settings(settings, article)
    price_observation = price
    if buyout_percent is None:
        imported = next(iter(article_rows(cache.source_1c, article)), None)
        if imported is not None:
            source_1c = ArticleSourceValues(imported.purchase_price, imported.fulfillment_cost)
        price_observation = cache.observed_price(article)
        snap = cache.buyout
        buyouts = article_rows(snap.data or [], article)
        if (
            snap.period_from
            and snap.period_to
            and (date.fromisoformat(snap.period_to) - date.fromisoformat(snap.period_from)).days + 1
            != cache.buyout_settings.buyout_period_days
        ):
            buyouts = []
        buyout_percent = resolve_buyout_percent(
            buyouts[-1].buyout_percent if buyouts else None,
            cache.buyout_settings.default_buyout_percent,
        )
    base = {
        "purchase_price": source_1c.purchase_price if source_1c is not None else None,
    }
    pricing = yandex_storefront.resolved_prices(price_observation)
    layers = [
        ("Google-таблица 1С · лист YM · последняя загрузка", base),
        (
            "Перенесено из листа",
            seed.values.model_dump(exclude_unset=True, exclude={"purchase_price"}) if seed else {},
        ),
        ("API: каталог", catalog.values.model_dump(exclude_unset=True) if catalog else {}),
        (pricing.origins.seller_price, {"seller_price": pricing.seller_price}),
        (pricing.origins.buyer_price, {"buyer_price": pricing.buyer_price}),
        ("API: выкуп", {"buyout_percent": buyout_percent}),
        ("По умолчанию", CABINET_DEFAULTS),
        ("Настройки кабинета", cabinet["values"]),
        ("Изменено на сайте", product["values"]),
    ]
    if (category.updated_at if category else "") >= (catalog.updated_at if catalog else ""):
        layers.insert(
            3, ("API: категория", {key: category_values.get(key) for key in ("category_id", "category_name")})
        )
    values, _ = resolve(*layers, ("Сценарий", scenario_values))
    match = common_tariff(
        list(saved_sources.values()), StoredValues.model_validate(values), estimate=estimate_tariff
    )
    tariff_data = match.record.values if match.record else SourceValues()
    updated_at = match.record.updated_at if match.record else None
    source_scheme = tariff_data.signature.scheme if tariff_data.signature else "FBY"
    record = saved_sources.get((article, CATEGORY_COMMISSION_SOURCE + source_scheme))
    commission = record.values.model_dump(exclude_unset=True) if record else {}
    reference_percent = commission_value(commission, values)
    if reference_percent is not None:
        layers.insert(-2, ("API: комиссия категории за неделю", {"commission_percent": reference_percent}))
    tariff_fresh = yandex_storefront.fresh(updated_at)
    if match.valid or match.approximate:
        origin = "Последний загруженный тариф API" if match.approximate else "API: тариф"
        # Legacy API quotes must not restore the removed withdrawal fee
        # or overwrite the configurable payment-transfer rate.
        components = {
            key: value
            for key, value in (tariff_data.components or StoredValues())
            .model_dump(exclude_unset=True)
            .items()
            if key not in {"payment_transfer_percent", "acquiring_percent"}
        }
        components = {
            **delivery_components(
                [item.model_dump(exclude_unset=True) for item in tariff_data.services or []]
            ),
            **components,
        }
        # A saved quote is a planning fallback, not a replacement for a current category rate.
        if match.approximate and reference_percent is not None:
            components = {key: value for key, value in components.items() if key != "commission_percent"}
        layers.insert(-2, (origin, components))
    values, origins = resolve(*layers, ("Сценарий", scenario_values))
    # Use the latest 1C import, never an obsolete seed or saved legacy override.
    fulfillment_override = scenario_values.get("fulfillment_cost")
    imported_fulfillment = source_1c.fulfillment_cost if source_1c is not None else None
    values["fulfillment_cost"] = (
        imported_fulfillment if fulfillment_override is None else fulfillment_override
    )
    origins["fulfillment_cost"] = (
        "Google-таблица 1С · лист YM · колонка «Проч. затр., руб»"
        if fulfillment_override is None
        else "Сценарий"
    )
    apply_sheet_logistics(values, origins, scenario=scenario_values)
    if scenario_values.get("seller_price") is not None and scenario_values.get("buyer_price") is None:
        values["buyer_price"] = discounted_price(values["seller_price"], pricing.spp_percent)
        origins["buyer_price"] = (
            "Сценарий: по последнему СПП" if values["buyer_price"] is not None else "Нет сохранённого СПП"
        )
    if values.get("seller_price") != pricing.seller_price or values.get("buyer_price") != pricing.buyer_price:
        pricing = replace(
            pricing,
            seller_price=values.get("seller_price"),
            buyer_price=values.get("buyer_price"),
            buyer_estimated=values.get("buyer_price") is not None
            and origins.get("buyer_price") == "Сценарий: по последнему СПП",
            pay_price=discounted_price(values.get("buyer_price"), pricing.pay_discount_percent),
            pay_estimated=True,
            origins=replace(
                pricing.origins,
                buyer_price=origins.get("buyer_price"),
                pay_price="Сценарий: по последней скидке Пэй",
            ),
        )
    if scenario_values.get("pay_price") is not None:
        pricing = replace(
            pricing,
            pay_price=scenario_values["pay_price"],
            pay_estimated=False,
            origins=replace(pricing.origins, pay_price="Сценарий"),
        )
    values["pay_price"] = pricing.pay_price
    origins["pay_price"] = pricing.origins.pay_price
    return EconomicsState(
        values=values,
        origins=origins,
        revision=product["revision"],
        overrides={
            key: value
            for key, value in product["values"].items()
            if key not in REMOVED_FIELDS and key != "fulfillment_cost"
        },
        cabinet_revision=cabinet["revision"],
        pricing=pricing,
        category=category_values if category_values.get("category_id") == values.get("category_id") else {},
        category_commission={**commission, "valid": reference_percent is not None},
        tariff=EconomicsTariff(
            source_scheme=source_scheme,
            valid=match.valid,
            approximate=bool(match.approximate),
            stale=bool(match.approximate and not tariff_fresh),
            updated_at=updated_at,
            services=tariff_data.services or [],
        ),
    )


def apply_sheet_logistics(values, origins, *, scenario=None):
    from app.yandex.economics_calculation import DELIVERY_FIELDS

    if (
        any((scenario or {}).get(key) is not None for key in DELIVERY_FIELDS)
        and (scenario or {}).get("delivery_cost") is None
    ):
        parts = [values.get(key) for key in DELIVERY_FIELDS]
        values["delivery_cost"] = sum(parts) if all(part is not None for part in parts) else None
        origins["delivery_cost"] = "Сумма составляющих доставки в сценарии"
    derived = sheet_logistics(values, scenario=scenario)
    values.update(derived)
    origins.update(
        volume_l="Габариты упаковки: длина × ширина × высота / 1000",
        return_middle_mile="Средняя миля из тарифа доставки ЯМ",
        return_cost="Средняя миля из тарифа доставки ЯМ + 15 ₽",
    )
    for key in derived:
        if (scenario or {}).get(key) is not None:
            origins[key] = "Сценарий"


def tariff_signature(values, scheme):
    keys = (
        "seller_price",
        "category_id",
        "length",
        "width",
        "height",
        "weight",
        "campaign_id",
    )
    # Invalidate legacy quotes that silently replaced missing acquiring with zero.
    return {**{key: values.get(key) for key in keys}, "scheme": scheme, "quote_source": "campaign-v2"}


def checked_today(timestamp, today):
    try:
        return datetime.fromisoformat(timestamp).astimezone(
            MOSCOW_TIMEZONE
        ).date() == today and yandex_storefront.fresh(timestamp)
    except (TypeError, ValueError):
        return False


def common_tariff(
    sources: list[EconomicsSource], values: StoredValues, *, estimate: bool = False, today: date | None = None
) -> TariffMatch:
    by_name = {row.source: row for row in sources}
    for approximate in (False, True) if estimate else (False,):
        for scheme in (shared.SCHEME, *shared.SOURCE_SCHEMES):
            record = by_name.get("tariff:" + scheme)
            if (
                not record
                or not (signature := record.values.signature)
                or signature.scheme not in shared.SOURCE_SCHEMES
            ):
                continue
            expected = tariff_signature(values.model_dump(exclude_unset=True), signature.scheme)
            actual = signature.model_dump(exclude_unset=True)
            if approximate:
                actual.pop("seller_price", None)
                expected.pop("seller_price", None)
            elif not (
                checked_today(record.updated_at, today)
                if today
                else yandex_storefront.fresh(record.updated_at)
            ):
                continue
            if actual == expected:
                return TariffMatch(record, not approximate, approximate)
    return TariffMatch()


def current_inputs(
    store: str,
    article: str,
    scheme: str,
    *,
    today: date,
    scenario: EconomicsValues | None = None,
    state_cache: EconomicsContext | None = None,
    source_1c: ArticleSourceValues | None = None,
    price: ArticlePrice | None = None,
    buyout_percent: float | None = None,
) -> EconomicsState:
    """Today's metrics and standing costs, with explicit price estimates when needed.

    A price scenario is never a current marketplace observation. A stored tariff must have been quoted today for these observed prices."""
    cache = (
        state_cache
        if state_cache is not None
        else context(store, articles=(YandexArticle(article),), include_day_inputs=False)
    )

    scenario_values = {
        key: value
        for key, value in (scenario.model_dump(exclude_unset=True) if scenario is not None else {}).items()
        if key
        not in {
            "seller_price",
            "buyer_price",
            "pay_price",
            "advertising_mode",
            "plan_drr",
            "advertising_spend",
            "advertising_per_buyout",
            "logistics_total",
            "logistics_returns",
            "repeat_delivery",
        }
    }
    state = effective(
        store,
        article,
        scheme,
        scenario=EconomicsValues.model_construct(**scenario_values) if scenario_values else None,
        state_cache=cache,
        source_1c=source_1c,
        price=price,
        buyout_percent=buyout_percent,
    )
    values, origins = (
        state.values.model_dump(exclude_unset=True),
        state.origins.model_dump(exclude_unset=True),
    )
    pricing = yandex_storefront.resolved_prices(
        cache.observed_price(article) if buyout_percent is None else price
    )
    state.pricing = pricing
    values.update(
        seller_price=pricing.seller_price, buyer_price=pricing.buyer_price, pay_price=pricing.pay_price
    )
    origins.update(asdict(pricing.origins))
    values["advertising_mode"] = "actual"
    origins["advertising_mode"] = "Реклама и заказы за сегодня"

    match = common_tariff(
        article_rows(cache.sources, article), StoredValues.model_validate(values), today=today
    )
    quote = match.record.values if match.record else SourceValues()
    state.tariff.valid = match.valid
    reference_percent = commission_value(state.category_commission.model_dump(exclude_unset=True), values)
    state.category_commission.valid = reference_percent is not None
    fields = (
        "commission_percent",
        "payment_acceptance",
        "delivery_cost",
        "delivery_customer",
        "middle_mile",
        "delivery_other",
    )
    components = {
        **delivery_components([item.model_dump(exclude_unset=True) for item in quote.services or []]),
        **(quote.components or StoredValues()).model_dump(exclude_unset=True),
    }
    for field in fields:
        if origins.get(field) in {"Изменено на сайте", "Настройки кабинета", "Сценарий"}:
            continue
        if field == "commission_percent" and not match.valid and reference_percent is not None:
            values[field] = reference_percent
            origins[field] = "API: комиссия категории за неделю"
            continue
        values[field] = components.get(field) if match.valid else None
        origins[field] = "API: тариф за сегодня" if match.valid else "Нет тарифа за сегодня"
    apply_sheet_logistics(values, origins, scenario=scenario_values)
    state.values = StoredValues(**values)
    state.origins = EconomicsOrigins(**origins)
    return state


def current_metrics(
    store: str,
    article: str,
    today: date,
    scheme: str = "FBY",
    *,
    history: CurrentMetricHistory | None = None,
) -> CurrentDayMetrics:
    key = today.isoformat()
    if history is None:
        ads, ads_days = metrics.get_history(store, "advertising", key, key, article=article)
        orders, order_days = metrics.get_history(store, "orders", key, key, article=article)
        ads = [AdvertisingDay.model_validate(row) for row in ads]
        orders = [SalesOrderDay.model_validate(row) for row in orders]
    else:
        ads, ads_days, orders, order_days = history.ads, history.ads_days, history.orders, history.order_days
    issues = []
    if key not in ads_days:
        issues.append("Не загружены расходы на рекламу за сегодня (" + key + ", МСК).")
    orders_known = key in order_days
    if not orders_known:
        issues.append("Не загружены заказы за сегодня (" + key + ", МСК).")
    spend = sum(row.spend or 0.0 for row in ads if row.article == article)
    count = sum(row.orders_count or 0 for row in orders if row.article == article)
    if not orders_known:
        count = None
    if key not in ads_days:
        spend = None
    cancellations = (
        sum(int(row.cancel_count or 0) for row in orders if row.article == article) if orders_known else None
    )
    return CurrentDayMetrics(spend=spend, orders=count, cancel_count=cancellations, issues=issues)


def detail(
    store: str,
    article: str,
    scheme: str = "FBY",
    *,
    today: date | None = None,
    scenario: EconomicsValues | None = None,
    state_cache: EconomicsContext | None = None,
    daily_metrics: CurrentDayMetrics | None = None,
    include_history: bool = True,
    mode: str = "current",
    source_1c: ArticleSourceValues | None = None,
    price: ArticlePrice | None = None,
    buyout_percent: float | None = None,
) -> EconomicsDetail:
    today = today or datetime.now(MOSCOW_TIMEZONE).date()
    cache = (
        state_cache
        if state_cache is not None
        else context(store, articles=(YandexArticle(article),), include_day_inputs=False)
    )
    calculator = effective(
        store,
        article,
        scheme,
        scenario=scenario,
        state_cache=cache,
        estimate_tariff=True,
        source_1c=source_1c,
        price=price,
        buyout_percent=buyout_percent,
    )
    scenario_values = scenario.model_dump(exclude_unset=True) if scenario is not None else {}
    if (
        cache.advertising_week is None
        or cache.advertising_week.period_to != (today - timedelta(days=1)).isoformat()
    ):
        cache.advertising_week = weekly_history(store, today)
    weekly = product_drr(cache.advertising_week, article, calculator.values.buyout_percent)
    values = calculator.values.model_dump(exclude_unset=True)
    origins = calculator.origins.model_dump(exclude_unset=True)
    apply_calculator_drr(values, origins, weekly.model_dump(exclude_unset=True), scenario_values)
    calculator.values = StoredValues(**values)
    calculator.origins = EconomicsOrigins(**origins)
    config = (
        current_inputs(
            store,
            article,
            scheme,
            today=today,
            scenario=scenario,
            state_cache=cache,
            source_1c=source_1c,
            price=price,
            buyout_percent=buyout_percent,
        )
        if mode == "current"
        else calculator
    )
    daily = daily_metrics if daily_metrics is not None else current_metrics(store, article, today, scheme)
    if mode == "current":
        from app.repositories import daily_economics

        ledger = (
            next(iter(article_rows(cache.day_records, article)), None)
            if cache.day_records_day == today.isoformat()
            else daily_economics.get(("YANDEX MARKET", store, article, today.isoformat()))
        )
        if ledger:
            if not isinstance(ledger, LedgerDay):
                ledger = LedgerDay.model_validate({**ledger, "article": article})
            config.values = ledger.values
            overrides = ledger.overrides.model_dump(exclude_unset=True)
            spend = overrides.get("advertising_spend", daily.spend)
            orders = overrides.get("orders_count", daily.orders)
            daily = replace(
                daily,
                spend=spend,
                orders=orders,
                issues=[
                    message
                    for message in daily.issues
                    if not ("расходы на рекламу" in message and spend is not None)
                    and not ("заказы за сегодня" in message and orders is not None)
                ],
            )
    spend, orders = daily.spend, daily.orders
    net_orders = max(orders - (daily.cancel_count or 0), 0) if orders is not None else None
    config.result = EconomicsResult.model_validate(
        calculate(
            config.values.model_dump(exclude_unset=True),
            advertising_spend=spend,
            orders_count=net_orders,
            scenario=scenario_values,
        )
    )
    calculator_result = (
        config.result
        if mode == "calculator"
        else calculate(
            calculator.values.model_dump(exclude_unset=True),
            advertising_spend=spend,
            orders_count=net_orders,
            scenario=scenario_values,
        )
    )
    detail = EconomicsDetail(
        **dict(config),
        scheme=scheme,
        shared_schemes=True,
        advertising_spend=spend,
        orders_count=orders,
        net_orders_count=net_orders,
        advertising_day=today.isoformat(),
        mode=mode,
        calculator_values=calculator.values,
        calculator_origins=calculator.origins,
        calculator_result=calculator_result,
        calculator_pricing=calculator.pricing,
        calculator_tariff=calculator.tariff,
        calculator_advertising=weekly,
    )
    if mode == "current":
        from app.economics.daily_calculation import calculate as calculate_daily

        detail.day_result = EconomicsResult.model_validate(
            calculate_daily(
                "YANDEX MARKET",
                {
                    **config.values.model_dump(exclude_unset=True),
                    "orders_count": orders,
                    "cancel_count": daily.cancel_count,
                    "advertising_spend": spend,
                },
            )[1]
        )
        detail.current_issues = current_issues(config, replace(daily, orders=net_orders))
    if include_history:
        start, end = (today - timedelta(days=7)).isoformat(), (today - timedelta(days=1)).isoformat()
        rows = repository.history(store, start, end, articles=(article,))
        history = resolved_history(store, article, rows, metrics.days_between(start, end))
        detail.period = PeriodResult.model_validate(aggregate(history, metrics.days_between(start, end)))
        detail.history = [EconomicsHistoryDay.model_validate(row) for row in history]
    return detail


def break_even_scenario(
    store: str, article: str, scheme: str, *, scenario: EconomicsValues | None = None
) -> EconomicsDetail:
    cache = context(store, articles=(YandexArticle(article),), include_day_inputs=False)
    state = detail(store, article, scheme, scenario=scenario, state_cache=cache, mode="calculator")
    scenario_values = scenario.model_dump(exclude_unset=True) if scenario is not None else {}
    prices = break_even_prices(state.values.model_dump(exclude_unset=True), scenario=scenario_values)
    # The button keeps the displayed expense basis, like the WB calculator.
    costs = {
        key: getattr(state.values, key)
        for key in (
            "commission_percent",
            "payment_acceptance",
            "acquiring_percent",
            "delivery_cost",
            "delivery_customer",
            "middle_mile",
            "delivery_other",
        )
        if getattr(state.values, key) is not None
    }
    updated = {**scenario_values, **costs, **prices}
    result = detail(
        store,
        article,
        scheme,
        scenario=EconomicsValues.model_construct(**updated),
        state_cache=cache,
        mode="calculator",
    )
    result.break_even_scenario = StoredValues(**updated)
    return result


def attach(
    products: list[YandexLoadedProduct],
    start: date,
    end: date,
    today: date,
    scheme: str = "FBY",
) -> list[YandexLoadedProduct]:
    from app.repositories import daily_economics

    def by_article(rows: list[dict]) -> dict[str, list[dict]]:
        result = defaultdict(list)
        for row in rows:
            result[row["article"]].append(row)
        return result

    histories, contexts, current, period_sources = {}, {}, {}, {}
    for store in {product.store_slug for product in products}:
        articles = tuple(
            YandexArticle(product.article) for product in products if product.store_slug == store
        )
        histories[store] = by_article(
            repository.history(store, start.isoformat(), end.isoformat(), articles=articles)
        )
        contexts[store] = context(store, articles=articles, include_day_inputs=False)
        key = today.isoformat()
        records = daily_economics.day_records("YANDEX MARKET", store, key, articles=articles)
        contexts[store].day_records = [
            LedgerDay.model_validate({**row, "article": sku}) for sku, row in records.items()
        ]
        contexts[store].day_records.sort(key=lambda row: row.article)
        contexts[store].day_records_day = key
        ads, ad_days = metrics.get_history(store, "advertising", key, key)
        orders, order_days = metrics.get_history(store, "orders", key, key)
        current[store] = (by_article(ads), ad_days, by_article(orders), order_days)
        period_orders, period_order_days = metrics.get_history(
            store, "orders", start.isoformat(), end.isoformat()
        )
        period_ads, period_ad_days = metrics.get_history(
            store, "advertising", start.isoformat(), end.isoformat()
        )
        period_sources[store] = (
            by_article(period_orders),
            period_order_days,
            by_article(period_ads),
            period_ad_days,
        )
    expected = metrics.days_between(start.isoformat(), end.isoformat())
    for index, product in enumerate(products):
        store, article = product.store_slug, product.article
        ads, ad_days, orders, order_days = current[store]
        daily = current_metrics(
            store,
            article,
            today,
            scheme,
            history=CurrentMetricHistory(
                [AdvertisingDay.model_validate(row) for row in ads[article]],
                ad_days,
                [SalesOrderDay.model_validate(row) for row in orders[article]],
                order_days,
            ),
        )
        config = detail(
            store,
            article,
            scheme,
            today=today,
            state_cache=contexts[store],
            daily_metrics=daily,
            include_history=False,
        )
        required_inputs = calculate(config.values.model_dump(exclude_unset=True), without_advertising=True)
        data_errors = list(
            dict.fromkeys(
                product.data_errors
                + config.current_issues.margin
                + [
                    issue
                    for issue in config.current_issues.roi
                    if not issue.startswith("Сегодня нет выкупленных товаров")
                ]
                + required_inputs["messages"]
            )
        )
        current_economics = product.current_economics.model_copy(
            update={
                "margin": config.result.margin,
                "day_profit": config.day_result.day_profit,
                "expected_buyouts": config.day_result.expected_buyouts,
                "daily_complete": config.day_result.daily_complete,
                "daily_messages": config.day_result.daily_messages,
                "day_purchase_value": config.day_result.purchase_value,
                "purchase_value": config.values.purchase_price,
                "roi": config.result.roi,
                "orders": config.net_orders_count,
                "buyout_percent": config.values.buyout_percent,
                "advertising_spend": config.advertising_spend,
                "period_to": today.isoformat(),
                "issues": config.current_issues.model_dump(),
                "complete": config.result.complete,
                "status": config.result.status,
                "messages": config.result.messages,
                "missing": config.result.missing,
            }
        )
        orders, order_days, ads, ad_days = period_sources[store]
        daily = resolved_history(
            store,
            article,
            histories[store][article],
            expected,
            sources=((orders[article], order_days), (ads[article], ad_days)),
        )
        period = aggregate(daily, expected)
        economics_7d = product.economics_7d.model_copy(
            update={
                "margin": period["margin"],
                "roi": period["roi"],
                "purchase_value": period["purchase_value"],
                "roi_purchase_value": period["roi_purchase_value"],
                "margin_coverage": period["coverage"],
                "roi_coverage": period["coverage"],
                "complete": period["complete"],
                "messages": period["messages"],
                "unallocated_advertising": period["unallocated_advertising"],
            }
        )
        config.period = PeriodResult.model_validate(period)
        config.history = [EconomicsHistoryDay.model_validate(row) for row in daily]
        products[index] = product.model_copy(
            update={
                "data_errors": data_errors,
                "current_economics": current_economics,
                "economics_7d": economics_7d,
                "ym_economics": config.model_dump(exclude_unset=True),
            }
        )
    return products


def resolved_history(store, article, rows, days, *, sources=None):
    (orders, order_days), (ads, ad_days) = sources or (
        metrics.get_history(store, "orders", days[0], days[-1], article=article),
        metrics.get_history(store, "advertising", days[0], days[-1], article=article),
    )
    saved = {r["day"]: r for r in shared.history(rows, article)}
    return list(resolve_period(days, saved,
        {r["day"]: r for r in orders if r["article"] == article},
        {r["day"]: r for r in ads if r["article"] == article}, order_days, ad_days).values())


def capture_today(stores, *, today=None, only_article=None):
    with hold(YANDEX_ECONOMICS.refresh_lock, wait=True):
        return _capture_today(stores, today=today, only_article=only_article)


def _capture_today(
    stores: Iterable[StoreSlug], *, today: date | None = None, only_article: str | None = None
) -> CapturedEconomics:
    """Save all observed inputs, including incomplete products, for today only."""
    from app.repositories import daily_economics
    from app.repositories.yandex_assortment import active_articles

    actual_today = datetime.now(MOSCOW_TIMEZONE).date()
    today = today or actual_today
    if today != actual_today:
        raise ValueError("Нельзя сохранять сегодняшние настройки задним числом.")
    count = 0
    for store in stores:
        cache = context(store, include_day_inputs=False)
        day = today.isoformat()
        ads, ad_days = metrics.get_history(store, "advertising", day, day)
        orders, order_days = metrics.get_history(store, "orders", day, day)
        history = CurrentMetricHistory(
            [AdvertisingDay.model_validate(row) for row in ads],
            ad_days,
            [SalesOrderDay.model_validate(row) for row in orders],
            order_days,
        )
        for article in active_articles(store):
            if only_article is not None and article != only_article:
                continue
            state = current_inputs(store, article, shared.SCHEME, today=today, state_cache=cache)
            daily = current_metrics(store, article, today, history=history)
            values = {
                **state.values.model_dump(exclude_unset=True),
                "orders_count": daily.orders,
                "cancel_count": daily.cancel_count,
                "advertising_spend": daily.spend,
            }
            source = daily_economics.observation(
                values,
                version=VERSION,
                origins={
                    **state.origins.model_dump(exclude_unset=True),
                    "orders_count": "ЯМ: заказы за день",
                    "advertising_spend": "ЯМ: реклама за день",
                },
                raw={
                    "sources": {
                        row.source: row.model_dump(exclude_unset=True, exclude={"article", "source"})
                        for row in [
                            *article_rows(cache.sources, article),
                            *article_rows(cache.migrations, article),
                        ]
                        if not row.source.startswith("day-input:")
                    },
                    "settings": {
                        str((row.article, row.scheme)): row.model_dump(exclude_unset=True)
                        for sku in ("", article)
                        for row in article_rows(cache.settings, sku)
                    },
                    "source_1c": next(
                        (
                            row.model_dump(exclude_unset=True)
                            for row in article_rows(cache.source_1c, article)
                        ),
                        None,
                    ),
                    "prices": next(
                        (row.model_dump(exclude_unset=True) for row in article_rows(cache.prices, article)),
                        None,
                    ),
                    "orders": [r for r in orders if r["article"] == article],
                    "advertising": [r for r in ads if r["article"] == article],
                },
            )
            daily_economics.capture(("YANDEX MARKET", store, article, day), source)
            # Compatibility baseline, independent of whether margin is calculable.
            repository.save_source(
                store,
                article,
                "day-input:" + day + ":" + shared.SCHEME,
                {
                    "values": values,
                    "origins": source["origins"],
                    "result": calculate(values, without_advertising=True),
                    "version": VERSION,
                    "basis": "today_prices",
                    "pricing": asdict(state.pricing),
                },
            )
            count += 1
    return CapturedEconomics(captured=count)


def close_days(stores, *, today=None):
    from app.repositories import daily_economics

    today = today or datetime.now(MOSCOW_TIMEZONE).date()
    completed = 0
    with hold(YANDEX_ECONOMICS.refresh_lock, wait=True):
        for store in stores:
            for day in daily_economics.completed_yandex_days(store, today):
                completed += _close_store_day(store, day.isoformat())
    return {"closed": completed}


def _close_store_day(store: str, day: str) -> int:
    from app.repositories import daily_economics

    candidates = daily_economics.day_records(
        "YANDEX MARKET",
        store,
        day,
        compact=True,
        inputs_only=True,
        day_input_bases=YANDEX_ECONOMICS.day_input_bases,
    )
    if not candidates:
        return 0
    ads, ad_days = metrics.get_history(store, "advertising", day, day)
    orders, order_days = metrics.get_history(store, "orders", day, day)
    ads_by_article = defaultdict(list)
    orders_by_article = defaultdict(list)
    for row in ads:
        ads_by_article[row["article"]].append(row)
    for row in orders:
        orders_by_article[row["article"]].append(row)
    completed = 0
    for article, saved in candidates.items():
        values = saved["source"]["values"]
        article_orders = orders_by_article[article]
        article_ads = ads_by_article[article]
        count = (
            sum(int(row.get("orders_count") or 0) for row in article_orders)
            if day in order_days
            else values.get("orders_count")
        )
        cancellations = (
            sum(int(row.get("cancel_count") or 0) for row in article_orders)
            if day in order_days
            else values.get("cancel_count")
        )
        spend = (
            sum(float(row.get("spend") or 0) for row in article_ads)
            if day in ad_days
            else values.get("advertising_spend")
        )
        if (
            count == values.get("orders_count")
            and (cancellations or 0) == (values.get("cancel_count") or 0)
            and spend == values.get("advertising_spend")
            and saved["revision"]
        ):
            continue
        daily_economics.refresh_metrics(
            ("YANDEX MARKET", store, article, day),
            {"orders_count": count, "cancel_count": cancellations, "advertising_spend": spend},
            {"received_at": daily_economics.now(), "orders": article_orders, "advertising": article_ads},
        )
        completed += 1
    return completed


def bootstrap_1c(stores):
    """Take ownership of existing costs once; later sheet refreshes cannot replace them."""
    count = 0
    for store in stores:
        for article, row in yandex_source_values.get_values(store).items():
            for scheme in ("FBY", "FBS"):
                repository.save_source(
                    store,
                    article,
                    "initial:" + scheme,
                    {"purchase_price": row.get("purchase_price")},
                    initial_only=True,
                )
                count += 1
    return {"initial_rows": count}
