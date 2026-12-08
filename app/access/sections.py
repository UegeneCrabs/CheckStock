from __future__ import annotations

from app.access.resources import accessible_stores
from app.core.constants import OZON_ANALYTICS, Marketplace
from app.dto.identity import SectionName, User

S = SectionName

STOCK_SECTIONS = (
    S.STOCK_BALANCES,
    S.STOCK_TOTAL,
    S.STOCK_SUPPLIES,
    S.STOCK_INBOUND,
    S.STOCK_COST_REPORT,
    S.STOCK_OPERATIONS,
)
UNIT_ECONOMICS_SECTIONS = (S.UNIT_ECONOMICS_WB, S.UNIT_ECONOMICS_OZON, S.UNIT_ECONOMICS_YANDEX)
ANALYTICS_SECTIONS = (
    S.ANALYZER,
    S.ANALYTICS_SALES_API,
    S.EPHEMERIDES,
    S.YANDEX_ANALYZER,
    S.YANDEX_EPHEMERIDES,
    S.YANDEX_SALES_API,
    S.OZON_ANALYZER,
    S.OZON_EPHEMERIDES,
    S.OZON_SALES_API,
)
REPORT_SECTIONS = (
    S.REPORT_UNIT_PROFIT,
    S.REPORT_SPP,
    S.REPORT_RATING,
    S.REPORT_TARGET_PRICE,
    S.REPORT_WB_CONDITIONS,
    S.REPORT_UNIT_PROFIT_YANDEX,
    S.REPORT_TARGET_PRICE_YANDEX,
    S.REPORT_SPP_YANDEX,
    S.REPORT_ADVERTISING_YANDEX,
)
SECTION_GROUPS = (
    ("Сток", STOCK_SECTIONS),
    ("Расписание поставок", (S.STOCK_ARRIVALS,)),
    ("Аналитика", ANALYTICS_SECTIONS),
    ("Юнит-экономика 1С", UNIT_ECONOMICS_SECTIONS),
    ("Отчёты", REPORT_SECTIONS),
    ("Финансовые отчёты", (S.FINANCE_YANDEX,)),
    ("API и интеграции", (S.AI_AGENTS,)),
    ("Администрирование", (S.ADMIN_USERS, S.ADMIN_GOOGLE_EXPORT, S.ADMIN_INTEGRATIONS)),
)
SECTION_LABELS = {
    S.YANDEX_ANALYZER: "Аналитика · Анализатор ЯМ",
    S.YANDEX_EPHEMERIDES: "Аналитика · Эфемериды ЯМ",
    S.YANDEX_SALES_API: "Аналитика · Продажи по API ЯМ",
    S.REPORT_WB_CONDITIONS: "Расходы без ИУ · WB",
    S.EPHEMERIDES: "Аналитика · Эфемериды WB",
    S.FINANCE_YANDEX: "Финансовые отчёты · Яндекс Маркет",
    S.ANALYTICS_SALES_API: "Аналитика · Продажи по API WB",
    S.ANALYZER: "Аналитика · Анализатор WB",
    S.STOCK_BALANCES: "Остатки и склады",
    S.UNIT_ECONOMICS_WB: "Юнит-экономика 1С · Wildberries",
    S.STOCK: "Сток · Остатки и склады",
    S.STOCK_TOTAL: "Остатки Тотал",
    S.STOCK_SUPPLIES: "Поставки",
    S.STOCK_INBOUND: "Поставки FBO",
    S.STOCK_ARRIVALS: "Расписание поставок",
    S.STOCK_COST_REPORT: "Движение и ЗЦ",
    S.STOCK_OPERATIONS: "История операций в кабинете",
    S.UNIT_ECONOMICS_1C: "Юнит-экономика 1С · Wildberries",
    S.UNIT_ECONOMICS_OZON: "Юнит-экономика 1С · Ozon",
    S.UNIT_ECONOMICS_YANDEX: "Юнит-экономика 1С · Яндекс Маркет",
    S.REPORT_UNIT_PROFIT: "Юниточная прибыль · WB",
    S.REPORT_SPP: "Отчёт по СПП · WB",
    S.REPORT_SPP_YANDEX: "Отчёт по СПП · ЯМ",
    S.REPORT_ADVERTISING_YANDEX: "Рекламный отчёт · ЯМ",
    S.REPORT_RATING: "Рейтинг товаров · WB",
    S.REPORT_UNIT_PROFIT_YANDEX: "Юниточная прибыль · ЯМ",
    S.REPORT_TARGET_PRICE: "Целевая цена · WB",
    S.REPORT_TARGET_PRICE_YANDEX: "Целевая цена · ЯМ",
    S.AI_AGENTS: "API и интеграции",
    S.ADMIN_USERS: "Админ-панель · Сотрудники и журнал",
    S.ADMIN_GOOGLE_EXPORT: "Выгрузка в Google Таблицы",
    S.ADMIN_INTEGRATIONS: "API-ключи и фоновые выгрузки",
}
SECTION_PATHS = {
    S.OZON_ANALYZER: OZON_ANALYTICS.pages + "/analyzer",
    S.OZON_EPHEMERIDES: OZON_ANALYTICS.pages + "/ephemerides",
    S.OZON_SALES_API: OZON_ANALYTICS.pages + "/sales-api",
    S.YANDEX_ANALYZER: "/analytics/yandex-market/analyzer",
    S.YANDEX_EPHEMERIDES: "/analytics/yandex-market/ephemerides",
    S.YANDEX_SALES_API: "/analytics/yandex-market/sales-api",
    S.REPORT_WB_CONDITIONS: "/sales/unit-economics-1c/reports/standard-costs",
    S.EPHEMERIDES: "/analytics/ephemerides",
    S.FINANCE_YANDEX: "https://153.76.164.196",
    S.ANALYTICS_SALES_API: "/analytics/sales-api",
    S.ANALYZER: "/analytics/analyzer",
    S.REPORT_UNIT_PROFIT_YANDEX: "/sales/unit-economics-1c/yandex-market/reports/unit-profit",
    S.REPORT_TARGET_PRICE_YANDEX: "/sales/unit-economics-1c/yandex-market/reports/target-price",
    S.STOCK_BALANCES: "/stock",
    S.UNIT_ECONOMICS_WB: "/sales/unit-economics-1c",
    S.STOCK: "/stock",
    S.STOCK_TOTAL: "/stock/total",
    S.STOCK_SUPPLIES: "/stock/supplies",
    S.STOCK_INBOUND: "/stock/inbound",
    S.STOCK_ARRIVALS: "/supply-schedule",
    S.STOCK_COST_REPORT: "/stock/cost-report",
    S.STOCK_OPERATIONS: "/stock",
    S.UNIT_ECONOMICS_1C: "/sales/unit-economics-1c",
    S.UNIT_ECONOMICS_OZON: "/sales/unit-economics-1c/ozon",
    S.UNIT_ECONOMICS_YANDEX: "/sales/unit-economics-1c/yandex-market",
    S.REPORT_UNIT_PROFIT: "/sales/unit-economics-1c/reports/unit-profit",
    S.REPORT_SPP: "/sales/unit-economics-1c/reports/spp",
    S.REPORT_SPP_YANDEX: "/sales/unit-economics-1c/yandex-market/reports/spp",
    S.REPORT_ADVERTISING_YANDEX: "/sales/unit-economics-1c/yandex-market/reports/advertising",
    S.REPORT_RATING: "/sales/unit-economics-1c/reports/rating",
    S.REPORT_TARGET_PRICE: "/sales/unit-economics-1c/reports/target-price",
    S.AI_AGENTS: "/ai-agents",
    S.ADMIN_USERS: "/admin",
    S.ADMIN_GOOGLE_EXPORT: "/admin/google-export",
    S.ADMIN_INTEGRATIONS: "/admin/integrations",
}
SECTION_DESCRIPTIONS = {
    S.YANDEX_ANALYZER: "Каталог, недельные заказы, эффективность и записи Яндекс Маркета.",
    S.YANDEX_EPHEMERIDES: "Недели, снимки остатков и комментарии Яндекс Маркета.",
    S.YANDEX_SALES_API: "Заказы и отмены Яндекс Маркета по датам.",
    S.REPORT_WB_CONDITIONS: "Сравнение калькулятора с тарифами WB по складским остаткам.",
    S.EPHEMERIDES: "Сравнение недель WB, оборот и комментарии с историей изменений.",
    S.FINANCE_YANDEX: "Финансовые отчёты Яндекс Маркета во внешнем сервисе.",
    S.ANALYTICS_SALES_API: "Заказы и отмены из воронки WB: период, дни, фильтры и экспорт.",
    S.ANALYZER: "Товары WB, воронка, эффективность, недельные заказы и рабочие записи.",
    S.REPORT_UNIT_PROFIT_YANDEX: "Прибыль ЯМ за период, дневная история и Excel.",
    S.REPORT_TARGET_PRICE_YANDEX: "Целевые цены ЯМ; изменение разрешает задавать цели товара.",
    S.STOCK_BALANCES: "Остатки по кабинетам, склады, приёмка, перемещения и отгрузки.",
    S.UNIT_ECONOMICS_WB: "Таблица WB, расчёты, цены и параметры товаров.",
    S.STOCK: "Остатки по кабинетам, склады, приёмка, перемещения и отгрузки.",
    S.STOCK_TOTAL: "Общий остаток по кабинетам и выгрузка в Excel.",
    S.STOCK_SUPPLIES: "План поставок: просмотр, добавление и изменение ручных записей.",
    S.STOCK_INBOUND: "Входящие поставки маркетплейсов; изменение разрешает ручное обновление.",
    S.STOCK_ARRIVALS: "Расписание грузов по доступным кабинетам. Просмотр и обновление разрешает ручную загрузку из Google Таблицы.",
    S.STOCK_COST_REPORT: "Движение товаров, закупочная стоимость и отметки перевода на FBS.",
    S.STOCK_OPERATIONS: "История движений внутри кабинета и выгрузка операций.",
    S.UNIT_ECONOMICS_1C: "Таблица WB, расчёты, цены и параметры товаров.",
    S.UNIT_ECONOMICS_OZON: "Товары Ozon, калькулятор, история показателей и настройки кабинета.",
    S.UNIT_ECONOMICS_YANDEX: "Товары Яндекс Маркета, калькулятор и настройки выкупа.",
    S.REPORT_UNIT_PROFIT: "Прибыль за выбранный период и выгрузка в Excel.",
    S.REPORT_SPP: "Сравнение СПП с предшествующим периодом той же длины.",
    S.REPORT_SPP_YANDEX: "Сравнение СПП с предшествующим периодом той же длины.",
    S.REPORT_ADVERTISING_YANDEX: "Буст продаж, буст показов и полки по кабинетам за выбранный период.",
    S.REPORT_RATING: "Рейтинг товаров WB и сравнение равных периодов.",
    S.REPORT_TARGET_PRICE: "Рекомендованные цены; изменение разрешает задавать цели товара.",
    S.AI_AGENTS: "Просмотр, выпуск и отзыв собственных API-ключей.",
    S.ADMIN_USERS: "Создание сотрудников, блокировка, смена паролей и журнал действий.",
    S.ADMIN_GOOGLE_EXPORT: "Настройки и запуск выгрузки.",
    S.ADMIN_INTEGRATIONS: "Ключи маркетплейсов и фоновые задания.",
}
SECTION_PARENTS = {
    **{section: S.STOCK for section in STOCK_SECTIONS},
    # Keep existing defaults when moving the schedule to its own navigation group.
    S.STOCK_ARRIVALS: S.STOCK,
    **{
        section: S.UNIT_ECONOMICS_1C
        for section in (
            S.UNIT_ECONOMICS_WB,
            S.UNIT_ECONOMICS_OZON,
            S.UNIT_ECONOMICS_YANDEX,
            S.REPORT_UNIT_PROFIT,
            S.REPORT_SPP,
            S.REPORT_SPP_YANDEX,
            S.REPORT_ADVERTISING_YANDEX,
            S.REPORT_RATING,
            S.REPORT_TARGET_PRICE,
            S.REPORT_WB_CONDITIONS,
            S.REPORT_UNIT_PROFIT_YANDEX,
            S.REPORT_TARGET_PRICE_YANDEX,
        )
    },
}
SECTION_MARKETPLACES = {
    S.OZON_ANALYZER: Marketplace.OZON,
    S.OZON_EPHEMERIDES: Marketplace.OZON,
    S.OZON_SALES_API: Marketplace.OZON,
    S.YANDEX_ANALYZER: "YANDEX MARKET",
    S.YANDEX_EPHEMERIDES: "YANDEX MARKET",
    S.YANDEX_SALES_API: "YANDEX MARKET",
    S.REPORT_WB_CONDITIONS: "WB",
    S.EPHEMERIDES: "WB",
    S.FINANCE_YANDEX: "YANDEX MARKET",
    S.ANALYTICS_SALES_API: "WB",
    S.ANALYZER: "WB",
    S.REPORT_UNIT_PROFIT_YANDEX: "YANDEX MARKET",
    S.REPORT_TARGET_PRICE_YANDEX: "YANDEX MARKET",
    S.UNIT_ECONOMICS_WB: "WB",
    S.UNIT_ECONOMICS_OZON: "OZON",
    S.UNIT_ECONOMICS_YANDEX: "YANDEX MARKET",
    S.REPORT_UNIT_PROFIT: "WB",
    S.REPORT_SPP: "WB",
    S.REPORT_SPP_YANDEX: "YANDEX MARKET",
    S.REPORT_ADVERTISING_YANDEX: "YANDEX MARKET",
    S.REPORT_RATING: "WB",
    S.REPORT_TARGET_PRICE: "WB",
}


def _under(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix + "/") or path == prefix + ".xlsx"


def section_for_path(path: str) -> SectionName | None:
    path = path.rstrip("/") or "/"
    for prefix, section in (
        (OZON_ANALYTICS.pages + "/analyzer", S.OZON_ANALYZER),
        (OZON_ANALYTICS.api + "/analyzer", S.OZON_ANALYZER),
        (OZON_ANALYTICS.api + "/settings", S.OZON_ANALYZER),
        (OZON_ANALYTICS.pages + "/ephemerides", S.OZON_EPHEMERIDES),
        (OZON_ANALYTICS.api + "/ephemerides", S.OZON_EPHEMERIDES),
        (OZON_ANALYTICS.pages + "/sales-api", S.OZON_SALES_API),
        (OZON_ANALYTICS.api + "/sales-api", S.OZON_SALES_API),
        ("/analytics/yandex-market/analyzer", S.YANDEX_ANALYZER),
        ("/api/analytics/yandex-market/analyzer", S.YANDEX_ANALYZER),
        ("/api/analytics/yandex-market/settings", S.YANDEX_ANALYZER),
        ("/analytics/yandex-market/ephemerides", S.YANDEX_EPHEMERIDES),
        ("/api/analytics/yandex-market/ephemerides", S.YANDEX_EPHEMERIDES),
        ("/analytics/yandex-market/sales-api", S.YANDEX_SALES_API),
        ("/api/analytics/yandex-market/sales-api", S.YANDEX_SALES_API),
        ("/sales/unit-economics-1c/reports/standard-costs", S.REPORT_WB_CONDITIONS),
        ("/api/unit-economics-1c/reports/standard-costs", S.REPORT_WB_CONDITIONS),
        ("/analytics/sales-api", S.ANALYTICS_SALES_API),
        ("/api/analytics/sales-api", S.ANALYTICS_SALES_API),
        ("/analytics/analyzer", S.ANALYZER),
        ("/analytics/ephemerides", S.EPHEMERIDES),
        ("/api/analytics/ephemerides", S.EPHEMERIDES),
        ("/api/analytics/analyzer", S.ANALYZER),
        ("/sales/unit-economics-1c/yandex-market/reports/unit-profit", S.REPORT_UNIT_PROFIT_YANDEX),
        ("/api/unit-economics-1c/yandex-market/reports/unit-profit", S.REPORT_UNIT_PROFIT_YANDEX),
        ("/sales/unit-economics-1c/yandex-market/reports/target-price", S.REPORT_TARGET_PRICE_YANDEX),
        ("/api/unit-economics-1c/yandex-market/reports/target-price", S.REPORT_TARGET_PRICE_YANDEX),
        ("/sales/unit-economics-1c/yandex-market/reports/advertising", S.REPORT_ADVERTISING_YANDEX),
        ("/api/unit-economics-1c/yandex-market/reports/advertising", S.REPORT_ADVERTISING_YANDEX),
        ("/stock/total", S.STOCK_TOTAL),
        ("/stock/supplies", S.STOCK_SUPPLIES),
        ("/stock/planning", S.STOCK_SUPPLIES),
        ("/stock/inbound", S.STOCK_INBOUND),
        ("/stock/arrivals", S.STOCK_ARRIVALS),
        ("/supply-schedule", S.STOCK_ARRIVALS),
        ("/stock/cost-report", S.STOCK_COST_REPORT),
        ("/sales/unit-economics-1c/reports/unit-profit", S.REPORT_UNIT_PROFIT),
        ("/api/unit-economics-1c/reports/unit-profit", S.REPORT_UNIT_PROFIT),
        ("/sales/unit-economics-1c/reports/spp", S.REPORT_SPP),
        ("/sales/unit-economics-1c/yandex-market/reports/spp", S.REPORT_SPP_YANDEX),
        ("/api/unit-economics-1c/reports/spp", S.REPORT_SPP),
        ("/api/unit-economics-1c/yandex-market/reports/spp", S.REPORT_SPP_YANDEX),
        ("/sales/unit-economics-1c/reports/rating", S.REPORT_RATING),
        ("/api/unit-economics-1c/reports/rating", S.REPORT_RATING),
        ("/sales/unit-economics-1c/reports/target-price", S.REPORT_TARGET_PRICE),
        ("/api/unit-economics-1c/reports/target-price", S.REPORT_TARGET_PRICE),
        ("/sales/unit-economics-1c/ozon", S.UNIT_ECONOMICS_OZON),
        ("/api/unit-economics-1c/ozon", S.UNIT_ECONOMICS_OZON),
        ("/sales/unit-economics-1c/yandex-market", S.UNIT_ECONOMICS_YANDEX),
        ("/api/unit-economics-1c/yandex-market", S.UNIT_ECONOMICS_YANDEX),
        ("/ai-agents", S.AI_AGENTS),
        ("/api/ai-agents", S.AI_AGENTS),
        ("/admin/google-export", S.ADMIN_GOOGLE_EXPORT),
        ("/admin/integrations", S.ADMIN_INTEGRATIONS),
        ("/api/admin/integrations", S.ADMIN_INTEGRATIONS),
        ("/admin/sync-stock", S.STOCK_BALANCES),
        ("/admin", S.ADMIN_USERS),
    ):
        if _under(path, prefix):
            return section
    if _under(path, "/sales/unit-economics-1c") or _under(path, "/api/unit-economics-1c"):
        return S.UNIT_ECONOMICS_WB
    if _under(path, "/stock"):
        parts = path.strip("/").split("/")
        if len(parts) >= 3 and parts[2] in {"operations", "operations.xlsx"}:
            return S.STOCK_OPERATIONS
        return S.STOCK_BALANCES
    return None


def section_path(user: User | None, section: SectionName) -> str:
    if section is S.STOCK_OPERATIONS:
        stores = accessible_stores(user)
        return f"/stock/{stores[0]}/operations" if stores else "/access-denied"
    return SECTION_PATHS[section]


def landing_path(user: User | None) -> str:
    return "/stock"


def active_section(active: str) -> SectionName | None:
    return {
        "yandex_analyzer": S.YANDEX_ANALYZER,
        "yandex_ephemerides": S.YANDEX_EPHEMERIDES,
        "yandex_sales_api": S.YANDEX_SALES_API,
        "analytics_sales_api": S.ANALYTICS_SALES_API,
        "analyzer": S.ANALYZER,
        "ephemerides": S.EPHEMERIDES,
        "unit_1c_settings": S.UNIT_ECONOMICS_WB,
        "unit_1c_wb": S.UNIT_ECONOMICS_WB,
        "unit_1c_ozon": S.UNIT_ECONOMICS_OZON,
        "unit_1c_yandex": S.UNIT_ECONOMICS_YANDEX,
        "unit_1c_reports_yandex": S.REPORT_UNIT_PROFIT_YANDEX,
        "unit_1c_target_price_yandex": S.REPORT_TARGET_PRICE_YANDEX,
        "unit_1c_reports": S.REPORT_UNIT_PROFIT,
        "unit_1c_spp_report": S.REPORT_SPP,
        "unit_1c_yandex_spp_report": S.REPORT_SPP_YANDEX,
        "unit_1c_yandex_advertising_report": S.REPORT_ADVERTISING_YANDEX,
        "unit_1c_rating_report": S.REPORT_RATING,
        "unit_1c_target_price": S.REPORT_TARGET_PRICE,
        "wb_standard_costs": S.REPORT_WB_CONDITIONS,
        "stock": S.STOCK_BALANCES,
        "stock_total": S.STOCK_TOTAL,
        "stock_supplies": S.STOCK_SUPPLIES,
        "stock_inbound": S.STOCK_INBOUND,
        "stock_arrivals": S.STOCK_ARRIVALS,
        "stock_cost_report": S.STOCK_COST_REPORT,
        "stock_operations": S.STOCK_OPERATIONS,
        "ai_agents": S.AI_AGENTS,
        "admin": S.ADMIN_USERS,
        "admin_google_export": S.ADMIN_GOOGLE_EXPORT,
        "admin_integrations": S.ADMIN_INTEGRATIONS,
    }.get(active)
