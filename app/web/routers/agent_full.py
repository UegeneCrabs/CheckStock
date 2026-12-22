"""Read-only employee API for the site's implemented business sections."""

import json
import threading
import time
from dataclasses import asdict
from typing import Annotated, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.datastructures import QueryParams

from app import db
from app.access.resources import has_store_marketplace, store_marketplace_pairs
from app.agents import reports as reports
from app.agents import yandex_reports
from app.agents.extended_reports import EXTRA_SPECS
from app.agents.marketplaces import supports
from app.agents.ozon_reports import SPECS as OZON_SPECS
from app.agents.rating_reports import SPECS as RATING_SPECS
from app.agents.wb_margin_diagnostics import margin_diagnostics
from app.core.constants import AGENT_ANALYZER_PRO, AGENT_WB_RATING, AGENT_YANDEX_PRICE_HISTORY
from app.core.domain import MARKETPLACES, MOSCOW_TIMEZONE
from app.core.logging_config import tagged_logger
from app.core.stores import STORES
from app.dto.agent_query import ReportQuery, ReportResponse
from app.dto.identity import SectionName, User
from app.dto.unit_economics_1c import WbEconomicsPageQuery
from app.stock import supply_planning
from app.web.routers.agent_analytics import Employee
from app.web.routers.agent_product_analysis import AnalysisQuery
from app.web.routers.agent_product_analysis import router as product_analysis_router
from app.web.routers.agent_profit_summary import SummaryQuery
from app.web.routers.agent_profit_summary import router as profit_summary_router
from app.web.routers.target_prices import target_price_data
from app.web.routers.unit_economics import _unit_economics_1c_unit_profit_report_data

router = APIRouter()
logger = tagged_logger(__name__, "web", "agent_full")
SUPPLY_CACHE = {}
SUPPLY_LOCK = threading.Lock()


class ArticleLookupQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    article: str = Field(min_length=1, max_length=100)
    marketplace: Literal["WB", "OZON", "YANDEX MARKET"] | None = None


class ArticleStoreMatch(BaseModel):
    store: str
    marketplace: str
    article: str


class ArticleLookupResponse(BaseModel):
    article: str
    status: Literal["found", "ambiguous", "not_found"]
    matches: list[ArticleStoreMatch]
    warnings: list[str]


S = SectionName
SPECS = {
    AGENT_ANALYZER_PRO: (
        S.ANALYZER,
        True,
        "week article search",
        "Read the website's Analyzer Pro for WB or Yandex Market. Returns carts and advertising CTR for four displayed days, weighted CTR for the selected week, today's Moscow-time order turnover forecast, and stock days based on the previous complete week's demand. Yandex carts are preliminary. Treat missing values as unknown. For Ozon use getAnalyticsOzonAnalyzer.",
    ),
    "product-newness": (
        S.UNIT_ECONOMICS_WB,
        True,
        "article search manager is_new",
        "Read table newness flag and observed sales_days. Filter is_new; sort sales_days. Unknown age is not proof of an old product.",
    ),
    "product-reputation": (
        S.UNIT_ECONOMICS_WB,
        True,
        "article search manager",
        "Read table product rating and reviews_count. Sort by rating or reviews_count. Missing values remain null.",
    ),
    "product-tags": (
        S.UNIT_ECONOMICS_WB,
        True,
        "article search manager tag_column tag_value tag_operator",
        "Read TAG: goal_week, goal_day, status, ends, code, fact, plan. Filter tag_column/tag_value; eq for all, gte/lte numeric only. Sort by any column. ends is week text, not a confirmed date.",
    ),
    "current-economics": (
        S.UNIT_ECONOMICS_WB,
        True,
        "article search manager",
        "Read table Current economics: margin per unit, ROI and SPP. Not sidebar calculator or period profit. Sort by margin_per_unit_rub, roi_percent, spp_percent.",
    ),
    "profit-calculator": (
        S.UNIT_ECONOMICS_WB,
        True,
        "article",
        "Read ALL saved-state net-profit calculator inputs, current unit profit, ROI and target price. Requires exact article. Not period profit or unsaved browser edits.",
    ),
    "products": (
        S.STOCK_BALANCES,
        False,
        "search article",
        "Search catalog by name, barcode or article. No costs.",
    ),
    "product-details": (S.STOCK_BALANCES, False, "article", "Read one catalog item and its warehouse stock."),
    "advertising": (
        S.UNIT_ECONOMICS_WB,
        True,
        "date_from date_to article manager group_by",
        "WB advertising spend, impressions, clicks, CTR and CPC. No invented attribution.",
    ),
    "advertising-campaigns": (
        S.UNIT_ECONOMICS_WB,
        True,
        "date_from date_to article manager active_only ctr_below",
        "Campaign/product CTR. active_only=true: observed status 9 and membership; ctr_below: strict percent filter. Check loaded period/status freshness in context. Advertising impressions only.",
    ),
    "stocks": (
        S.STOCK_BALANCES,
        False,
        "article search warehouse scheme view fulfillment",
        "Stock: view=summary for table total, FF, transit, FBS/FBO/rFBS; fulfillment optional. Default details supports warehouse and scheme, including fbs_* variants.",
    ),
    "stock-value": (
        S.UNIT_ECONOMICS_WB,
        True,
        "article warehouse scheme manager",
        "Value observed current stock using known purchase costs. Disclose missing costs.",
    ),
    "stock-operations": (
        S.STOCK_OPERATIONS,
        False,
        "date_from date_to article kind",
        "Read warehouse operation items in scope, without employee identities or costs.",
    ),
    "supplies": (
        S.STOCK_SUPPLIES,
        True,
        "date_from date_to",
        "Read WB planned supplies with a five-minute cache and scoped manual plans. No writes.",
    ),
    "prices": (
        S.UNIT_ECONOMICS_WB,
        True,
        "date_from date_to article manager",
        "Read latest prices, or recorded price snapshots for explicit dates. Never changes prices.",
    ),
    AGENT_YANDEX_PRICE_HISTORY: (
        S.UNIT_ECONOMICS_WB,
        True,
        "date_from date_to article manager",
        "Yandex Market daily saved economic snapshots: seller, buyer with SPP and Yandex Pay prices with origins. captured_at is when the snapshot was saved, not when each price was observed; prices may be older or estimated. Not daily averages or guaranteed end-of-day observations. Missing days and values are unknown, not zero.",
    ),
    "costs": (
        S.UNIT_ECONOMICS_WB,
        True,
        "article manager search",
        "Read current purchase costs, expenses, manager and ABC data. No historical backdating.",
    ),
    "profit": (
        S.REPORT_UNIT_PROFIT,
        True,
        "date_from date_to article manager",
        "Юниточная прибыль: website report source for ТО (orders_amount), orders, cancellations and margin. WB margin_diagnostics explains unknown inputs by day when available. Unknown is not a confirmed loading error or zero. Orders are not confirmed sales.",
    ),
    "target-prices": (
        S.REPORT_TARGET_PRICE,
        True,
        "article manager",
        "Read website target-price recommendations for its closed week. No price updates.",
    ),
}
PERIOD_REPORTS = {"advertising-campaigns", "advertising", "stock-operations", "supplies", "profit"}
SPECS.update(EXTRA_SPECS)
SPECS.update(OZON_SPECS)
SPECS.update(RATING_SPECS)
PERIOD_REPORTS.update({"stock-history", "orders", "stock-cost-report"})
PERIOD_REPORTS.update(
    {"spp-hourly", "spp-daily", "ozon-advertising-breakdown", "ozon-profit-details", "ozon-sales"}
)
PERIOD_REPORTS.update(RATING_SPECS)
PERIOD_REPORTS.add(AGENT_YANDEX_PRICE_HISTORY)
ECONOMIC = {
    name
    for name, spec in SPECS.items()
    if spec[0] in {S.UNIT_ECONOMICS_WB, S.REPORT_UNIT_PROFIT, S.REPORT_TARGET_PRICE}
}
COMMON = {"store", "marketplace", "limit", "offset", "sort_by", "order"}


def permitted(user, section, store, marketplace):
    return has_store_marketplace(user, store, marketplace)


def guard(user, section, query):
    if not permitted(user, section, query.store, query.marketplace):
        raise HTTPException(403, "Нет доступа к разделу, магазину или площадке")


def allowed_fields(name):
    if name == "profit-calculator":
        return {"store", "marketplace", "article"}
    return COMMON | set(SPECS[name][2].split()) | ({"days"} if name == "economics-history" else set())


def report_permitted(user, name, store, mp):
    section, wb_only, _, _ = SPECS[name]
    section = yandex_reports.section_for(section, mp)
    supported = supports(name, mp)
    if not supported or not permitted(user, section, store, mp):
        return False
    if name == "supply-arrivals" and (
        not all((store, p) in store_marketplace_pairs(user) for p in MARKETPLACES)
    ):
        return False
    if name == "stock-cost-report" and not permitted(user, section, store, mp):
        return False
    if name == "stock-value" and not permitted(user, S.STOCK_BALANCES, store, mp):
        return False
    if name == "stock-operations" and not permitted(user, S.STOCK_OPERATIONS, store, mp):
        return False
    return True


def validate(name, query, supplied):
    section, wb_only, fields, _ = SPECS[name]
    if name == "stocks" and (
        (query.view == "summary" and (query.warehouse or query.scheme))
        or (query.fulfillment and query.view != "summary")
    ):
        raise HTTPException(
            422, "summary поддерживает fulfillment; warehouse и scheme используйте с view=details"
        )
    if not supports(name, query.marketplace):
        raise HTTPException(422, "Метод не поддерживает выбранную площадку")
    if (
        name == "prices"
        and query.marketplace == yandex_reports.MARKETPLACE
        and (query.date_from or query.date_to)
    ):
        raise HTTPException(
            422, "Для Яндекс Маркета доступны текущие цены; история цен этим методом не предоставляется"
        )
    if query.marketplace != "OZON" and "days" in supplied:
        raise HTTPException(422, "Параметр days доступен только для истории Ozon")
    if set(supplied) - allowed_fields(name):
        raise HTTPException(422, "Фильтр не поддерживается этим отчётом; см. capabilities")
    if bool(query.date_from) != bool(query.date_to):
        raise HTTPException(422, "Укажите обе даты")
    if name in PERIOD_REPORTS and query.date_from is None:
        raise HTTPException(422, "Укажите date_from и date_to")
    if query.date_from:
        from datetime import datetime

        if query.date_to < query.date_from or (query.date_to - query.date_from).days >= 90:
            raise HTTPException(422, "Допустим период от 1 до 90 дней")
        if (
            name not in {"supplies", "supply-arrivals"}
            and query.date_to > datetime.now(MOSCOW_TIMEZONE).date()
        ):
            raise HTTPException(422, "Будущие даты недоступны")
    if (
        name in {"product-details", "profit-calculator", "economics-history", "rating-history"}
        and not query.article
    ):
        raise HTTPException(422, "Укажите article")
    return yandex_reports.section_for(section, query.marketplace)


@router.get("/article-stores", operation_id="findArticleStores", response_model=ArticleLookupResponse)
async def article_stores(user: Employee, query: Annotated[ArticleLookupQuery, Query()]):
    """Find accessible stores by exact article when store is omitted. One match: use its store and marketplace for the requested report. Multiple matches: ask which one. No matches: report unavailable local catalog data, never guess."""
    matches = []
    for store, mp in sorted(set(store_marketplace_pairs(user))):
        if query.marketplace is not None and query.marketplace != mp:
            continue
        catalog_access = any(permitted(user, section, store, mp) for section in (S.STOCK_BALANCES, S.SALES))
        economic_access = mp in {"WB", yandex_reports.MARKETPLACE} and permitted(
            user, yandex_reports.section_for(S.UNIT_ECONOMICS_WB, mp), store, mp
        )
        if not catalog_access and not economic_access:
            continue
        if not catalog_access:
            allowed = await run_in_threadpool(
                yandex_reports.economic_filter
                if mp == yandex_reports.MARKETPLACE
                else reports.economic_filter,
                [{"article": query.article}],
                user,
                store,
            )
            if not allowed:
                continue
        if mp == "OZON":
            from app.infrastructure.async_database import AsyncDatabase
            from app.infrastructure.async_read_models import AsyncReadModels

            database = AsyncDatabase()
            try:
                rows = await AsyncReadModels(database).read(
                    lambda store=store, mp=mp: reports.catalog(store, mp)
                )
            finally:
                await database.close()
        else:
            rows = await run_in_threadpool(reports.catalog, store, mp)
        if any(
            str(row["article"]) == query.article
            or (
                mp != "OZON"
                and " / " not in query.article
                and str(row["article"]).partition(" / ")[0] == query.article
            )
            for row in rows
        ):
            matches.append(ArticleStoreMatch(store=store, marketplace=mp, article=query.article))
    status = "found" if len(matches) == 1 else "ambiguous" if matches else "not_found"
    return ArticleLookupResponse(
        article=query.article,
        status=status,
        matches=matches,
        warnings=[
            "Поиск выполняется только по доступным локальным каталогам. Отсутствие совпадений не доказывает отсутствие товара.",
            "Доступ к показателям выбранного отчёта проверяется отдельно.",
        ],
    )


@router.get("/capabilities", operation_id="getAnalyticsCapabilities")
async def capabilities(user: Employee):
    """Discover allowed reports, supported filters and marketplace scopes before requesting data."""
    from app.web.routers.agent_analytics import LossQuery, accessible_stores

    loss_scopes = [
        {"store": store, "marketplace": mp}
        for mp in ("WB", yandex_reports.MARKETPLACE, "OZON")
        for store in accessible_stores(user, mp)
        if permitted(user, yandex_reports.section_for(S.UNIT_ECONOMICS_WB, mp), store, mp)
    ]
    return {
        "read_only": True,
        "reports": [
            {
                "report": name,
                "path": "/api/agent/v1/" + name,
                "description": description
                + (
                    " Yandex Market is also supported with marketplace=YANDEX MARKET; see x-marketplace-guides for its field contract."
                    if name in yandex_reports.SUPPORTED
                    else ""
                ),
                "filters": sorted(allowed_fields(name)),
                "marketplace_filters": {
                    "OZON": sorted(
                        allowed_fields(name) - ({"warehouse", "scheme"} if name == "stock-value" else set())
                    )
                }
                if supports(name, "OZON")
                else {},
                "scopes": [
                    {"store": store, "marketplace": mp}
                    for store, mp in store_marketplace_pairs(user)
                    if report_permitted(user, name, store, mp)
                ],
            }
            for name, (section, wb_only, fields, description) in SPECS.items()
            if any((report_permitted(user, name, store, mp) for store, mp in store_marketplace_pairs(user)))
        ]
        + [
            {
                "report": "profit-summary",
                "path": "/api/agent/v1/profit-summary",
                "description": "Server totals and equal-period comparison without product pagination.",
                "filters": sorted(SummaryQuery.model_fields),
                "scopes": [
                    {"store": store, "marketplace": mp}
                    for store in STORES
                    for mp in ("WB", "OZON")
                    if permitted(user, S.REPORT_UNIT_PROFIT, store, mp)
                ],
            }
        ]
        + [
            {
                "report": "product-analysis",
                "path": "/api/agent/v1/product-analysis",
                "description": "Complete server-side product joins, filters and turnover ranking for six common questions.",
                "filters": sorted(AnalysisQuery.model_fields),
                "scopes": [
                    {"store": store, "marketplace": mp}
                    for store in STORES
                    for mp in ("WB", "OZON")
                    if permitted(user, S.REPORT_UNIT_PROFIT, store, mp)
                ],
            }
        ]
        + (
            [
                {
                    "report": "loss-products",
                    "path": "/api/agent/v1/loss-products",
                    "description": "Rank WB or Yandex Market products by estimated period loss. Incomplete calculations are excluded; empty rows do not prove no losses.",
                    "filters": sorted(LossQuery.model_fields),
                    "scopes": loss_scopes,
                }
            ]
            if loss_scopes
            else []
        ),
        "unavailable": [
            "Для Ozon: standard-costs, spp-hourly, spp-daily, supplies; акции и связанные товары без постоянного источника",
            "Для Яндекс Маркета: advertising-campaigns, supplies, profit-summary, product-analysis",
        ],
        "notes": [
            "Права не означают наличие загруженных данных. Проверяйте data-status.",
            "Объединяйте магазины только из разрешённых scopes, запросив каждый отдельно.",
        ],
    }


@router.get("/data-status", operation_id="getAnalyticsDataStatus")
async def data_status(request: Request, user: Employee, query: Annotated[ReportQuery, Query()]):
    if not query.store:
        raise HTTPException(422, "Укажите store для проверки источников")
    """Read scoped source counts and observed dates. These dates do not prove complete coverage."""
    if set(request.query_params) - {"store", "marketplace"}:
        raise HTTPException(422, "Поддерживаются только store и marketplace")
    if (query.store, query.marketplace) not in store_marketplace_pairs(user):
        raise HTTPException(403, "Нет доступа к магазину или площадке")
    sections = [
        yandex_reports.section_for(s, query.marketplace)
        for s in (S.STOCK_BALANCES, S.UNIT_ECONOMICS_WB)
        if permitted(user, yandex_reports.section_for(s, query.marketplace), query.store, query.marketplace)
    ]
    if not sections:
        raise HTTPException(403, "Нет доступа к данным")
    if query.marketplace == "OZON":
        from app.container import agent_ozon_service

        data = await agent_ozon_service(request.app.state.async_resources).load("data-status", query, user)
        return {"sources": data.rows, "warnings": ["Счётчики и крайние даты не гарантируют полноту периода."]}
    rows = []
    for section in sections:
        if section is S.UNIT_ECONOMICS_YANDEX:
            rows.extend(await run_in_threadpool(yandex_reports.source_status, query.store))
            continue
        if section is S.UNIT_ECONOMICS_WB and query.marketplace != "WB":
            continue
        rows.extend(
            await run_in_threadpool(
                reports.status,
                query.store,
                query.marketplace,
                ("stock" if section is S.STOCK_BALANCES else "unit_economics_1c"),
            )
        )
    return {
        "sources": rows,
        "warnings": [
            "Число строк и крайние даты не гарантируют полноту периода.",
            "Для пользователя с ограничением по менеджеру общие счётчики экономики скрыты.",
        ],
    }


def planned(query):
    key = (query.store, query.date_from, query.date_to)
    with SUPPLY_LOCK:
        cached = SUPPLY_CACHE.get(key)
        if cached and time.monotonic() - cached[0] < 300:
            return cached[1]
        data = supply_planning.load_wb_planned_supplies(
            (query.store,), date_from=query.date_from, date_to=query.date_to
        )
        if len(SUPPLY_CACHE) >= 100:
            SUPPLY_CACHE.clear()
        SUPPLY_CACHE[key] = (time.monotonic(), data)
        return data


async def execute(
    name: str, request: Request, user: User, query: ReportQuery, *, paginate: bool = True
) -> ReportResponse | JSONResponse:
    supplied = QueryParams(request.scope.get("query_string", b"")).keys()
    section = validate(name, query, supplied)
    if query.store is None:
        if not query.article:
            raise HTTPException(422, "Укажите store или точный article")
        lookup = await article_stores(
            user,
            ArticleLookupQuery(
                article=query.article,
                marketplace=query.marketplace if SPECS[name][1] or "marketplace" in supplied else None,
            ),
        )
        if lookup.status != "found":
            return ReportResponse.model_validate(
                reports.envelope(
                    query,
                    {
                        "rows": [],
                        "total_rows": 0,
                        "next_offset": None,
                        "totals": {},
                        "context": {"store_resolution": lookup.model_dump()},
                    },
                    lookup.warnings
                    + [
                        "Уточните магазин из context.store_resolution.matches."
                        if lookup.matches
                        else "Артикул не найден в доступных локальных каталогах."
                    ],
                )
            )
        match = lookup.matches[0]
        query = query.model_copy(update={"store": match.store, "marketplace": match.marketplace})
    guard(user, section, query)
    if name in RATING_SPECS:
        from app.agents.rating_reports import execute as execute_rating

        return ReportResponse.model_validate(await execute_rating(name, request, query, paginate=paginate))
    if name == AGENT_ANALYZER_PRO:
        from app.agents.analyzer_pro import execute as execute_analyzer

        return ReportResponse.model_validate(await execute_analyzer(request, query, user, paginate=paginate))
    if query.marketplace == "OZON":
        from app.agents.ozon_reports import execute as execute_ozon

        if not report_permitted(user, name, query.store, query.marketplace):
            raise HTTPException(403, "Нет доступа к данным отчёта")
        return ReportResponse.model_validate(
            await execute_ozon(name, request, user, query, paginate=paginate)
        )
    if query.marketplace == yandex_reports.MARKETPLACE and name in yandex_reports.ECONOMIC:
        if not report_permitted(user, name, query.store, query.marketplace):
            raise HTTPException(403, "Нет доступа к данным отчёта")
        return ReportResponse.model_validate(
            await yandex_reports.execute(name, query, user, paginate=paginate)
        )
    if name in EXTRA_SPECS:
        from app.agents.extended_reports import execute_extra

        if not report_permitted(user, name, query.store, query.marketplace):
            raise HTTPException(
                403, "Нет доступа к данным отчёта; расписание требует доступа ко всем площадкам магазина"
            )
        return await execute_extra(name, request, user, query, paginate=paginate)
    if name in {"stock-value", "product-details"}:
        guard(user, S.STOCK_BALANCES, query)
    if name == "stock-operations":
        guard(user, S.STOCK_BALANCES, query)
    warnings = [
        "Отсутствующие значения не являются нулями. Время ответа не является временем загрузки источников."
    ]
    context = {}
    metrics = ()
    rows = []
    if name in {"current-economics", "product-tags", "product-newness", "product-reputation"}:
        from app.web.routers.unit_economics import sales_unit_economics_1c

        if query.article:
            allowed = await run_in_threadpool(
                reports.economic_filter, [{"article": query.article}], user, query.store
            )
            if not allowed:
                raise HTTPException(404, "Товар не найден или недоступен")
        response = await sales_unit_economics_1c(
            WbEconomicsPageQuery(data="1", store=query.store or "", article=query.article or ""), user=user
        )
        if response.status_code != 200:
            raise HTTPException(response.status_code, "Источник текущей экономики недоступен")
        data = json.loads(response.body)
        products = [data["product"]] if "product" in data else data.get("products", [])
        products = [p for p in products if p.get("store_slug") == query.store]
        products = reports.filtered(products, query)
        products = await run_in_threadpool(
            reports.economic_filter, products, user, query.store, query.manager
        )
        for product in products:
            if name in {"product-newness", "product-reputation"}:
                fields = (
                    ("is_new", "sales_days") if name == "product-newness" else ("rating", "reviews_count")
                )
                row = {
                    "article": product["article"],
                    "name": product.get("name"),
                    **{key: product.get(key) for key in fields},
                }
                if name == "product-newness":
                    row["age_known"] = product.get("sales_days") is not None
                    if query.is_new is not None and row["is_new"] is not query.is_new:
                        continue
                rows.append(row)
                continue
            if name == "product-tags":
                tag = product.get("tag_data") or {}
                rows.append(
                    {
                        "article": product["article"],
                        "name": product.get("name"),
                        **{key: tag.get(key) for key in reports.TAG_LABELS},
                    }
                )
                continue
            current = product.get("current_economics") or {}
            price = product.get("price") or {}
            retail, client = price.get("current"), price.get("with_spp")
            spp = (
                (retail - client) / retail * 100
                if retail is not None and retail > 0 and client is not None
                else None
            )
            rows.append(
                {
                    "article": product["article"],
                    "name": product.get("name"),
                    "margin_per_unit_rub": current.get("margin"),
                    "roi_percent": current.get("roi"),
                    "spp_percent": spp,
                    "as_of_date": current.get("period_to"),
                    "calculation_available": current.get("margin") is not None,
                    "has_source_errors": bool(product.get("data_errors")),
                }
            )
        context = {
            "block": "Текущая экономика",
            "basis": "one_unit",
            "labels": {
                "margin_per_unit_rub": "Маржа на шт., ₽",
                "roi_percent": "ROI, %",
                "spp_percent": "СПП, %",
            },
        }
        warnings.append(
            "Показатели блока «Текущая экономика» таблицы. Это не расчёт бокового калькулятора и не прибыль за исторический период. Наличие расчёта не гарантирует полноту источников; могут применяться значения по умолчанию сайта."
        )
        if name == "product-tags":
            rows = reports.filter_tags(rows, query)
            context = {"block": "ТЕГ", "labels": reports.TAG_LABELS, "period_verified": False}
            warnings = [
                "Сохранённые значения блока «ТЕГ». Даты обновления и календарная привязка прошлой недели не подтверждены. ends — исходная строка срока окончания стока, не гарантированная дата. Текстовые колонки сортируются как текст. null не является нулём; код товара не является артикулом."
            ]
        if name == "product-newness":
            context = {"block": "Новинка", "new_sales_days_threshold": 28}
            warnings = [
                "Признак совпадает с сайтом. sales_days — календарные дни от первой загруженной продажи, не число дней с продажами и не подтверждённый возраст товара. При отсутствии продаж сайт использует дату создания карточки (sales_days=0). При неизвестном возрасте is_new=false не доказывает, что товар старый."
            ]
        elif name == "product-reputation":
            context = {
                "block": "Товар",
                "labels": {"rating": AGENT_WB_RATING.label, "reviews_count": "Количество отзывов"},
                "rating_scope": AGENT_WB_RATING.scope,
                "individual_rating_available": False,
            }
            warnings = [
                "Рейтинг склейки WB. Индивидуальный рейтинг товара без склейки может отличаться; таких данных в БД нет. null означает отсутствие данных, а не ноль. Количество отдельных оценок без отзывов этим полем не подтверждается."
            ]
    elif name == "profit-calculator":
        from app.agents.calculator import calculator
        from app.web.routers.unit_economics import sales_unit_economics_1c

        allowed = await run_in_threadpool(
            reports.economic_filter, [{"article": query.article}], user, query.store
        )
        if not allowed:
            raise HTTPException(404, "Товар не найден или недоступен")
        response = await sales_unit_economics_1c(
            WbEconomicsPageQuery(data="1", store=query.store or "", article=query.article or ""), user=user
        )
        if response.status_code != 200:
            raise HTTPException(response.status_code, "Товар не найден или недоступен")
        product = json.loads(response.body)["product"]
        row = calculator(product)
        scoped = Request(
            {
                **request.scope,
                "query_string": urlencode(
                    {"data": "1", "store": query.store, "article": query.article}
                ).encode(),
            }
        )
        target = await target_price_data(scoped)
        candidates = target.get("rows", []) if isinstance(target, dict) else []
        target_row = next(
            (
                r
                for r in candidates
                if r.get("article") == query.article and r.get("store_slug") == query.store
            ),
            {},
        )
        row["results"]["target_price"] = target_row.get("target_price")
        row["target_warnings"] = target_row.get("target_warnings", [])
        rows = [row]
        context = {
            "mode": "saved_calculator",
            "basis": "one_unit",
            "input_rounding_decimals": 2,
            "target_price_period": {k: target.get(k) for k in ("period_from", "period_to")}
            if isinstance(target, dict)
            else {},
            "price_updated_at": (product.get("price") or {}).get("updated_at"),
        }
        warnings += [
            "Расчёт блока «Расчёт чистой прибыли» по сохранённым данным, с округлением полей как на сайте. Несохранённые изменения браузера не включены.",
            "ROI — прибыль на единицу / закупочная стоимость × 100, не ROI отчёта за период. Значения по умолчанию сайта не подтверждают полноту источников.",
        ]
    elif name in {"products", "product-details"}:
        rows = await run_in_threadpool(reports.catalog, query.store, query.marketplace)
        rows = reports.filtered(rows, query)
        if name == "product-details":
            if not rows:
                raise HTTPException(404, "Товар не найден")
            stock = await run_in_threadpool(reports.stocks, query)
            context["stock"] = reports.filtered(stock, query)
            warnings.append(
                "warehouse_breakdown — отдельный снимок остатков по складам со своими датами обновления; его не нужно прибавлять к quantity."
            )
    elif name == "advertising-campaigns":
        from app.economics.wb import campaigns as advertising_campaigns

        rows, context = await run_in_threadpool(advertising_campaigns.report, query)
        rows = reports.filtered(rows, query)
        rows = await run_in_threadpool(reports.economic_filter, rows, user, query.store, query.manager)
        names = {
            r["article"]: r.get("name") for r in await run_in_threadpool(reports.catalog, query.store, "WB")
        }
        for row in rows:
            row["name"] = names.get(row["article"])
        if query.ctr_below is not None:
            rows = [r for r in rows if r["ctr_percent"] is not None and r["ctr_percent"] < query.ctr_below]
        metrics = ("spend", "impressions", "clicks")
        warnings.append(
            "Одна строка — товар в кампании. Статус и состав кампании на момент обновления, не в реальном времени и не за исторический период. CTR только этой кампании за выбранные даты. Без показов CTR неизвестен. Показы только рекламные."
        )
        if not context["available"]:
            warnings.append(
                "Снимок кампаний отсутствует, старше 24 часов, не обновлён или не покрывает весь период. Выборка не подтверждает отсутствие активной рекламы."
            )
    elif name == "advertising":
        rows = await run_in_threadpool(reports.advertising, query)
        rows = reports.filtered(rows, query)
        rows = await run_in_threadpool(reports.economic_filter, rows, user, query.store, query.manager)
        metrics = ("spend", "impressions", "clicks")
        rows = reports.grouped(rows, query.group_by, metrics)
        for row in rows:
            row["ctr_percent"] = row["clicks"] / row["impressions"] * 100 if row["impressions"] else None
            row["cpc_rub"] = row["spend"] / row["clicks"] if row["clicks"] else None
        warnings.append("Рекламная атрибуция заказов этим источником не предоставляется.")
        context["impressions_basis"] = "advertising_only"
        warnings.append(
            "Показы — рекламные, как в блоке «Реклама» отчёта «Юниточная прибыль», не все показы поиска/каталога. Для сравнения дней используйте одинаковые даты и источник."
        )
    elif name in {"stocks", "stock-value"}:
        rows = reports.filtered(await run_in_threadpool(reports.stocks, query), query)
        metrics = ("quantity",)
        warnings.append("Текущие наблюдаемые остатки. Пустой источник не подтверждает нулевые остатки.")
        warnings.append(
            "warehouse_breakdown — отдельный снимок остатков по складам со своими датами обновления; его не нужно прибавлять к quantity."
        )
        if name == "stocks" and query.view == "summary":
            rows, labels = await run_in_threadpool(reports.stock_summary, query)
            rows = reports.filtered(rows, query)
            metrics = tuple(labels)
            context = {
                "view": "summary",
                "labels": labels,
                "fulfillment": query.fulfillment,
                "total_includes_transit": True,
            }
            warnings = [
                "Сводка колонок сайта. total — сумма наблюдаемых значений, включая товар в пути; это не весь доступный к продаже остаток. null в компоненте не подтверждает ноль. При выборе fulfillment FBO/rFBS остаются общими по площадке, как на сайте. Даты снимков могут различаться."
            ]
        if name == "stock-value":
            refs = await run_in_threadpool(reports.references, user, query.store, query.manager)
            costs = {r["article"]: r.get("purchase_price") for r in refs}
            rows = await run_in_threadpool(reports.economic_filter, rows, user, query.store, query.manager)
            for row in rows:
                row["purchase_price"] = costs.get(row["article"])
                row["stock_value_rub"] = (
                    row["quantity"] * row["purchase_price"] if row["purchase_price"] is not None else None
                )
            metrics = ("quantity", "stock_value_rub")
    elif name == "costs":
        refs = await run_in_threadpool(reports.references, user, query.store, query.manager)
        names = {r["article"]: r["name"] for r in await run_in_threadpool(reports.catalog, query.store, "WB")}
        refs = [{**r, "name": names.get(r["article"])} for r in refs]
        rows = reports.select(
            refs,
            "article name manager purchase_price fulfillment_cost team_commission_percent abc_code goal_week goal_day fact_sales plan_sales",
        )
        rows = reports.filtered(rows, query)
        warnings.append(
            "Текущий импорт Google Sheets. Эти значения не подтверждают себестоимость прошлых дат."
        )
    elif name == "prices":
        rows = reports.filtered(await run_in_threadpool(reports.prices, query), query)
        rows = await run_in_threadpool(reports.economic_filter, rows, user, query.store, query.manager)
    elif name == "stock-operations":
        rows = reports.filtered(
            await run_in_threadpool(reports.operations, query, store_marketplace_pairs(user)), query
        )
        metrics = ("quantity",)
        warnings.append("Операции без площадки и межплощадочные операции вне полного доступа исключены.")
    elif name == "supplies":
        data = await run_in_threadpool(planned, query)
        rows = reports.select(
            data.get("supplies", []),
            "supply_id preorder_id supply_date warehouse_name status supply_type is_urgent",
        )
        context["cache_ttl_seconds"] = 300
        context["fetched_at"] = data.get("fetched_at")
        if data.get("errors"):
            warnings.append("Не удалось получить часть данных WB о поставках. Повторите позже.")
        if all((query.store, mp) in store_marketplace_pairs(user) for mp in MARKETPLACES):
            manual = await run_in_threadpool(db.list_manual_supplies, (query.store,))
            rows += [
                {**r, "source": "manual"}
                for r in reports.select(
                    [
                        r
                        for r in manual
                        if query.date_from.isoformat()
                        <= str(r.get("delivery_at") or "")[:10]
                        <= query.date_to.isoformat()
                    ],
                    "id delivery_at origin destination supply_type ready",
                )
            ]
        else:
            warnings.append("Ручные планы без площадки скрыты при ограничении доступа по площадкам.")
    elif name in {"profit", "target-prices"}:
        params = {"store": query.store}
        for field in ("date_from", "date_to", "article", "manager"):
            value = getattr(query, field)
            if value is not None:
                params[field] = str(value)
        scoped = Request({**request.scope, "query_string": urlencode(params).encode()})
        data = await (
            _unit_economics_1c_unit_profit_report_data(scoped)
            if name == "profit"
            else target_price_data(scoped)
        )
        if isinstance(data, JSONResponse):
            return data
        rows = data["rows"]
        rows = reports.filtered(rows, query)
        rows = await run_in_threadpool(reports.economic_filter, rows, user, query.store, query.manager)
        if name == "profit":
            for row in rows:
                row["margin_diagnostics"] = [
                    asdict(item) for item in margin_diagnostics(row.get("missing_parameters"))
                ]
            rows = reports.select(
                rows,
                "store_slug store_name article name subject manager "
                "orders_count orders_amount cancel_count cancel_amount net_orders_count net_orders_amount "
                "buyout_count buyout_amount buyout_percent buyout_period_from buyout_period_to "
                "buyout_updated_at funnel_updated_at funnel_period_from funnel_period_to "
                "advertising_spend impressions clicks ctr cpc drr margin margin_complete margin_missing_days roi margin_diagnostics",
            )
            for row in rows:
                row["report_margin"] = row["margin"]
                row["report_roi"] = row["roi"]
                if row["margin_complete"] is not True:
                    row["margin"] = row["roi"] = None
            metrics = (
                "orders_count",
                "orders_amount",
                "cancel_count",
                "cancel_amount",
                "net_orders_count",
                "net_orders_amount",
                "advertising_spend",
                "margin",
            )
            context = {
                "report": "unit-profit",
                "report_name": "Юниточная прибыль",
                "period_from": data.get("period_from"),
                "period_to": data.get("period_to"),
                "basis": "website_unit_profit_report",
                "impressions_basis": "advertising_only",
                "field_labels": {
                    "orders_amount": "ТО заказов, ₽",
                    "net_orders_amount": "ТО после отмен, ₽",
                    "drr": "ДРР с выкупом, %",
                    "report_margin": "Маржа отчёта, ₽ (может быть неполной)",
                    "report_roi": "ROI отчёта, % (может быть неполным)",
                },
            }
            warnings.append(
                "Источник — тот же расчёт, что в отчёте «Юниточная прибыль». "
                "ТО заказов не является подтверждённой выручкой. report_margin/report_roi "
                "сохраняют значения сайта; при margin_complete=false они неполные. "
                "Пропуски маржи не означают отсутствие заказов за эти даты."
            )
        else:
            context = {k: data.get(k) for k in ("period_from", "period_to")}
        warnings.append(
            "Расчётные показатели по методике сайта. Не подтверждённый финансовый результат; полнота источников обязательна."
        )
    sort_fields = (
        tuple(reports.TAG_LABELS)
        if name == "product-tags"
        else ("margin_per_unit_rub", "roi_percent", "spp_percent")
        if name == "current-economics"
        else ()
    )
    if name == "product-newness":
        sort_fields = ("sales_days", "is_new")
    elif name == "profit":
        sort_fields = ("drr", "ctr", "cpc", "roi")
    elif name == "product-reputation":
        sort_fields = ("rating", "reviews_count")
    elif name in {"advertising", "advertising-campaigns"}:
        sort_fields = ("ctr_percent", "cpc_rub")
    page_query = query if paginate else query.model_copy(update={"offset": 0, "limit": max(1, len(rows))})
    payload = reports.page(rows, page_query, metrics, sort_fields=sort_fields)
    if name == "stocks" and query.view == "summary":
        payload["totals"] = {key: sum(row.get(key) or 0 for row in rows) for key in metrics}
        context["totals_basis"] = "observed_values_like_table"
        context["missing_rows_by_component"] = {
            key: sum(row.get(key) is None for row in rows) for key in metrics
        }
    payload["context"] = context
    if not rows:
        warnings.append("Нет строк по выбранным условиям. Это не доказывает отсутствие событий или убытков.")
    sources = []
    if name in {"stocks", "stock-operations"}:
        sources = await run_in_threadpool(reports.status, query.store, query.marketplace, "stock")
    return ReportResponse.model_validate(reports.envelope(query, payload, warnings, sources))


def endpoint(name):
    async def handle(request: Request, user: Employee, query: Annotated[ReportQuery, Query()]):
        try:
            return await execute(name, request, user, query)
        except HTTPException:
            raise
        except ValueError as error:
            raise HTTPException(422, "Некорректные параметры отчёта") from error
        except Exception as error:
            logger.error("agent_report_failed report=%s type=%s", name, type(error).__name__)
            raise HTTPException(503, "Источник отчёта временно недоступен") from error

    return handle


for report_name, spec in SPECS.items():
    router.add_api_route(
        "/" + report_name,
        endpoint(report_name),
        methods=["GET"],
        operation_id="getAnalytics" + "".join(part.title() for part in report_name.split("-")),
        description=spec[3]
        + (" Yandex: see x-marketplace-guides." if report_name in yandex_reports.SUPPORTED else ""),
        response_model=ReportResponse,
    )

router.include_router(profit_summary_router)

router.include_router(product_analysis_router)
