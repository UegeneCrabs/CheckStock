from app.agents.ozon_catalog import TITLES as OZON_TITLES
from app.agents.ozon_reports import SPECS as OZON_SPECS
from app.core.constants import AGENT_ANALYZER_PRO, AGENT_YANDEX_PRICE_HISTORY

# Fields describe the main response fields, not an exhaustive schema for every view.
DOCS = {
    AGENT_ANALYZER_PRO: (
        "Анализатор ПРО",
        "Корзины и рекламный CTR по дням, CTR выбранного периода, прогноз ТО на сегодня и запас в днях. Показатели совпадают с серверным расчётом Анализатора на сайте. Неделя выбирает период трафика.",
        "article:Точный артикул товара:str|name:Название товара:str|"
        "metric_article:Артикул для учёта рекламы и корзин внутри магазина. Для WB общий для размеров карточки:str|"
        "traffic:Дневные показатели за четыре даты Анализатора:array|"
        "traffic[].day:Дата показателя:date|traffic[].carts:Все добавления в корзину, шт.:integer|null|"
        "traffic[].impressions:Рекламные показы:number|null|traffic[].clicks:Рекламные клики:number|null|"
        "traffic[].ctr_percent:Рекламный CTR за день, %:number|null|"
        "period_ctr_percent:Рекламный CTR выбранного периода, %:number|null|"
        "period_impressions:Показы, учтённые в накопительном CTR:number|null|"
        "period_clicks:Клики, учтённые в накопительном CTR:number|null|"
        "turnover_today_rub:Валовой ТО заказов на сегодня, ₽:number|null|"
        "turnover_forecast_rub:Прогноз валового ТО заказов на сегодня, ₽:number|null|"
        "forecast_coefficient:Действующий почасовой коэффициент D:number|null|"
        "stock_units:Текущий сток на схемах площадки, шт.:number|null|"
        "stock_partial:Остаток по одной из схем неизвестен:bool|"
        "average_daily_orders:Средний дневной спрос предыдущей завершённой недели, шт.:number|null|"
        "demand_period_complete:Данных о спросе достаточно для расчёта:bool|"
        "stock_days:Оценка запаса в днях:number|null|"
        "context.week:Понедельник выбранной недели:date|"
        "context.ctr_period_from:Начало периода накопительного CTR:date|"
        "context.ctr_period_to:Конец периода накопительного CTR:date|"
        "context.demand_period_from:Начало окна спроса для расчёта запаса:date|"
        "context.demand_period_to:Конец окна спроса для расчёта запаса:date|"
        "context.turnover_day:Московская дата факта и прогноза ТО:date|"
        "context.coefficient_hour:Час МСК коэффициента D:integer|"
        "context.coefficient_valid_until:Время смены расчётного часа:datetime|null|"
        "context.metric_identity:Как учитывать рекламу и корзины внутри магазина, по карточке WB или полному артикулу:str",
    ),
    AGENT_YANDEX_PRICE_HISTORY: (
        "Яндекс Маркет — история цен по дням",
        "Сохранённые дневные снимки экономики: цена продавца, покупателя с СПП и с Яндекс Пэй. Это не средние за день и не обязательно цены на конец дня.",
        "article:Артикул:str|name:Название товара:str|null|day:Дата снимка:date|captured_at:Время сохранения снимка, не время наблюдения каждой цены:datetime|null|seller_price:Цена продавца, ₽:number|null|buyer_price:Цена покупателя с СПП, ₽:number|null|pay_price:Цена с Яндекс Пэй, ₽:number|null|seller_price_origin:Источник цены продавца:str|null|buyer_price_origin:Источник цены покупателя:str|null|pay_price_origin:Источник цены с Яндекс Пэй:str|null",
    ),
    "rating-comparison": (
        "Рейтинг склейки WB — сравнение периодов",
        "Последний сохранённый рейтинг склейки WB в выбранном и предыдущем равном периоде, изменение в пунктах. Индивидуальный рейтинг без склейки в БД отсутствует. Итоги считаются по всей отфильтрованной выборке до пагинации, по карточкам, не по уникальным склейкам.",
        "store_slug:Магазин:str|nm_id:Артикул карточки WB, не идентификатор склейки:str|article:Артикул товара:str|name:Название товара:str|brand:Бренд:str|null|manager:Менеджер:str|null|subject:Категория:str|null|latest_rating:Свежий рейтинг склейки WB, отдельно от периода:number|null|reviews_count:Свежий счётчик отзывов:integer|null|latest_observed_at:Время обновления текущего кэша:datetime|null|current_rating:Последний рейтинг склейки WB внутри выбранного периода:number|null|current_observed_day:Фактический день замера выбранного периода:date|null|current_observed_at:Фактическое время замера выбранного периода:datetime|null|previous_rating:Последний рейтинг склейки WB предыдущего равного периода:number|null|previous_observed_day:Фактический день замера предыдущего периода:date|null|previous_observed_at:Фактическое время замера предыдущего периода:datetime|null|change:Изменение рейтинга склейки WB в пунктах, не процентах:number|null|status:Состояние сравнения problem / healthy / no_data:str|context.previous_from:Начало предыдущего равного периода:date|context.previous_to:Конец предыдущего равного периода:date|context.rating_label:Обязательная подпись показателя:str|context.individual_rating_available:Рейтинг без склейки отсутствует в БД:bool|totals.checked:Карточек во всей отфильтрованной выборке:integer|totals.problem:Карточек с падением больше tolerance:integer|totals.healthy:Карточек без падения больше tolerance:integer|totals.no_data:Карточек с недостаточными данными для сравнения:integer",
    ),
    "rating-history": (
        "Рейтинг склейки WB — дневная история",
        "Рейтинг склейки WB и отзывы за каждый день выбранного периода для одной карточки. Пропуски остаются null; индивидуальный рейтинг без склейки неизвестен. Сохранённые данные, без запуска синхронизации.",
        "store_slug:Магазин:str|nm_id:Артикул карточки WB, не идентификатор склейки:str|article:Артикул товара:str|name:Название товара:str|brand:Бренд:str|null|manager:Менеджер:str|null|subject:Категория:str|null|day:День по Москве:date|rating:Сохранённый дневной рейтинг склейки WB:number|null|reviews_count:Число отзывов в дневном замере:integer|null|observed_at:Фактическое время дневного замера:datetime|null|context.rating_label:Обязательная подпись показателя:str|context.individual_rating_available:Рейтинг без склейки отсутствует в БД:bool|context.coverage_complete:Все дни имеют сохранённый замер:bool|totals.expected_days:Всего дней периода:integer|totals.observed_days:Дней с замером:integer|totals.missing_days:Дней без замера:integer",
    ),
    "standard-costs": (
        "Расходы WB без ИУ",
        "Последний сохранённый отчёт магазина: прибыль и ROI без ИУ и с ИУ, разница и состояние отчёта. Значения на единицу товара; это не фактическая прибыль за неделю. Произвольный период не поддерживается.",
        "article:Артикул:str|scheme:Схема FBW/FBS:str|name:Название товара:str|profit:Сценарий без ИУ:object|current_profit:Сценарий с ИУ:object|delta:Без ИУ минус с ИУ:object",
    ),
    "spp-hourly": (
        "СПП WB — почасовые данные",
        "Сохранённые наблюдения. Даты отбираются по МСК. После закрытия дня часы удаляются; отсутствие записи не означает ноль.",
        "article:Артикул:str|observed_at:Точное время наблюдения:datetime|customer_price_with_spp:Цена покупателя с СПП, ₽:number|spp_percent:СПП, %:number|null|customer_price_with_wallet:Цена с WB Кошельком, ₽:number|null",
    ),
    "spp-daily": (
        "СПП WB — дневные средние",
        "Сохранённые средние закрытых дней. Веса — положительный накопленный оборот в момент наблюдения; без весов — обычное среднее. Пропуски не заменяются нулём.",
        "article:Артикул:str|day:Дата дня по МСК:date|observed_at:Время последнего наблюдения:datetime|average_customer_price_with_spp:Средняя цена покупателя с СПП, ₽:number|average_spp_percent:Средний СПП, %:number|null|average_customer_price_with_wallet:Средняя цена с WB Кошельком, ₽:number|null",
    ),
    "stores": (
        "Магазины",
        "Доступные магазины и площадки.",
        "slug:Код магазина:str|name:Название:str|marketplaces:Доступные площадки:array",
    ),
    "capabilities": (
        "Доступные возможности",
        "Методы, фильтры и разрешённые области доступа.",
        "reports:Методы:array|reports[].scopes:Магазины и площадки:array|notes:Ограничения:array",
    ),
    "article-stores": (
        "Поиск магазина по артикулу",
        "Помогает определить магазин; при нескольких совпадениях нужно выбрать магазин.",
        "status:Результат поиска:str|matches:Совпадения:array|warnings:Предупреждения:array",
    ),
    "data-status": (
        "Состояние данных",
        "Время обновления и охват сохранённых источников. Не гарантирует полноту данных.",
        "sources:Источники:array|warnings:Ограничения:array",
    ),
    "products": (
        "Каталог товаров",
        "Артикулы, названия и штрихкоды товаров магазина.",
        "article:Артикул:str|name:Название:str|barcode:Штрихкод:str|mp_sku:Идентификатор площадки:str",
    ),
    "product-details": (
        "Карточка товара",
        "Один товар и его текущие остатки. Требуется точный артикул.",
        "article:Артикул:str|name:Название:str|barcode:Штрихкод:str|context.stock:Остатки в контексте ответа:array",
    ),
    "product-newness": (
        "Новинки",
        "Признак новинки и наблюдаемый возраст продаж; это не гарантированный возраст карточки.",
        "article:Артикул:str|is_new:Новинка:bool|sales_days:Календарные дни от первой загруженной продажи:number|null|age_known:Возраст известен:bool",
    ),
    "product-reputation": (
        "Рейтинг и отзывы",
        "Сохранённый рейтинг товара и число отзывов.",
        "article:Артикул:str|rating:Рейтинг:number|null|reviews_count:Количество отзывов:number|null",
    ),
    "product-tags": (
        "ТЕГи и цели",
        "Текущие цели и метки сайта. Историческая привязка целей не подтверждается.",
        "article:Артикул:str|goal_week:Цель на неделю:number|null|goal_day:Цель на день:number|null|code:Код товара:str|null|status:Статус стока:str|null|ends:Когда закончится сток, исходный текст:str|null|fact:Факт прошлой недели:number|null|plan:План прошлой недели:number|null",
    ),
    "current-economics": (
        "Текущая экономика",
        "Расчёт на единицу товара из таблицы сайта, не прибыль за период.",
        "article:Артикул:str|margin_per_unit_rub:Маржа на единицу, ₽:number|null|roi_percent:ROI, %:number|null|spp_percent:СПП, %:number|null|as_of_date:Дата расчёта:date|null|has_source_errors:Ошибки источников:bool",
    ),
    "profit-calculator": (
        "Калькулятор прибыли",
        "Сохранённые параметры и расчёт калькулятора конкретного товара.",
        "article:Артикул:str|inputs:Параметры калькулятора:object|results:Результаты расчёта:object|labels:Подписи полей:object",
    ),
    "advertising": (
        "Реклама",
        "Расходы, показы и клики. group_by=day даёт разбивку по дням. Показы только рекламные.",
        "article:Артикул при группировке по товару:str|day:Дата при группировке по дням:date|spend:Расход, ₽:number|null|impressions:Показы:number|null|clicks:Клики:number|null|ctr_percent:CTR, %:number|null|cpc_rub:Цена клика, ₽:number|null",
    ),
    "advertising-campaigns": (
        "Рекламные кампании",
        "Товар в кампании и показатели рекламы. Статус кампании на момент обновления.",
        "article:Артикул:str|spend:Расход, ₽:number|null|impressions:Показы:number|null|clicks:Клики:number|null|ctr_percent:CTR, %:number|null|cpc_rub:Цена клика, ₽:number|null",
    ),
    "stocks": (
        "Текущие остатки",
        "Детальные остатки; view=summary возвращает сводку сайта. Общий остаток включает транзит.",
        "article:Артикул:str|scheme:Схема в details:str|quantity:Количество в details:number|null|warehouse_breakdown:Разбивка по складам в details:array|total:Общий остаток в summary:number|null|ff_available:Доступно на ФФ в summary:number|null|transit:В пути в summary:number|null",
    ),
    "stock-value": (
        "Стоимость остатков",
        "Оценка текущих остатков по известной закупочной цене.",
        "article:Артикул:str|quantity:Количество:number|null|purchase_price:Закупочная цена, ₽:number|null|stock_value_rub:Стоимость остатка, ₽:number|null",
    ),
    "stock-operations": (
        "Складские операции",
        "Движения склада за период без имён сотрудников и закупочных цен.",
        "id:Идентификатор операции:number|kind:Тип операции:str|created_at:Дата и время:datetime|article:Артикул:str|quantity:Количество:number",
    ),
    "supplies": (
        "План поставок",
        "Планируемые поставки WB и разрешённые ручные планы. Формат строк зависит от источника.",
        "supply_id:Номер поставки WB:str|supply_date:Дата поставки WB:date|warehouse_name:Склад WB:str|status:Статус WB:str|delivery_at:Дата ручного плана:datetime",
    ),
    "prices": (
        "Цены",
        "Последние цены либо сохранённые дневные снимки при указании периода.",
        "article:Артикул:str|day:Дата:date|seller_base_price:Базовая цена, ₽:number|null|retail_price:Розничная цена, ₽:number|null|customer_price_with_spp:Цена с СПП, ₽:number|null|customer_price_with_wallet:Цена с кошельком, ₽:number|null",
    ),
    "costs": (
        "Себестоимость и затраты",
        "Текущие справочные данные; не подтверждают закупочную цену прошлых дат.",
        "article:Артикул:str|manager:Менеджер:str|null|purchase_price:Закупочная цена, ₽:number|null|fulfillment_cost:Затраты ФФ, ₽:number|null|team_commission_percent:Комиссия компании, %:number|null|abc_code:ABC-класс:str|null",
    ),
    "profit": (
        "Юниточная прибыль",
        "Заказы, отмены, реклама и расчётная маржа за период. Оборот заказов не равен выручке от выкупов.",
        "article:Артикул:str|orders_count:Количество заказов:number|null|orders_amount:ТО заказов, ₽:number|null|cancel_amount:Сумма отмен, ₽:number|null|net_orders_amount:ТО после отмен, ₽:number|null|advertising_spend:Расходы рекламы, ₽:number|null|margin:Маржа при полном расчёте, ₽:number|null|roi:ROI при полном расчёте, %:number|null|margin_complete:Полнота маржи:bool|report_margin:Маржа сайта, может быть неполной:number|null",
    ),
    "target-prices": (
        "Целевые цены",
        "Рекомендации цены по закрытой неделе, без изменения цен на площадке.",
        "article:Артикул:str|target_price:Рекомендованная цена, ₽:number|null|target_warnings:Ограничения расчёта:array",
    ),
    "loss-products": (
        "Убыточные товары",
        "Расчётные убытки за период. Неполные расчёты исключаются.",
        "article:Артикул:str|estimated_profit_rub:Расчётная прибыль, ₽:number|orders_count:Заказы:number|null|roi_percent:ROI, %:number|null|excluded_incomplete_products:Число исключённых товаров, в корне ответа:number",
    ),
    "profit-summary": (
        "Сводка прибыли",
        "Сводные суммы по магазинам и сравнение равных периодов. Каждая строка содержит текущий и предыдущий периоды.",
        "rows:Результаты магазинов:array|warnings:Ограничения:array",
    ),
    "product-analysis": (
        "Анализ товаров",
        "Проверки стока без заказов, падения оборота, ДРР/ROI и целей. Нужные права зависят от сценария.",
        "rows:Найденные товары и метрики сценария:array|warnings:Ограничения:array",
    ),
    "stock-history": (
        "История остатков",
        "Дневные снимки FBO, FBS и ФФ без транзита. Отсутствие снимка не означает ноль.",
        "article:Артикул:str|day:Дата снимка:date|scheme:Схема fbo/fbs/ff:str|warehouse:Склад ФФ:str|null|quantity:Остаток:number|null|updated_at:Время снимка:datetime",
    ),
    "orders": (
        "Отдельные заказы",
        "Строки заказов по дате создания в МСК. Статус последний сохранённый, а не история его изменений.",
        "external_order_id:Номер заказа:str|article:Артикул:str|ordered_at:Время заказа:datetime|status:Статус:str|quantity:Заказанное количество:number|order_amount:Сумма заказа, ₽:number|cancelled_quantity:Отменённое количество:number|sold_quantity:Проданное количество:number|return_quantity:Возвращённое количество:number",
    ),
    "inbound-supplies": (
        "Состав поставок FBO",
        "Товары в поставках, приёмка и расхождения. status фильтрует нормализованный этап. Проверяйте свежесть источника.",
        "supply_id:Номер поставки:str|article:Артикул:str|null|stage:Этап поставки:str|quantity:Заявлено:number|null|accepted_quantity:Принято:number|null|ready_quantity:Готово к продаже:number|null|shortage_quantity:Недостача:number|null|items_missing:Состав неизвестен, если true:bool",
    ),
    "supply-arrivals": (
        "Расписание поступлений",
        "Общий реестр магазина, не только WB. Нужен доступ ко всем площадкам. Даты фильтруют фактический приход.",
        "order:Номер заказа поставки:str|warehouse:Склад ФФ:str|status:Статус:str|arrival:Фактический приход:date|null|volume:Объём:number|null|weight:Вес:number|null|boxes:Коробки:number|null",
    ),
    "stock-cost-report": (
        "Движение и закупочные цены",
        "Отчёт склада. cost_view выбирает сводку или детали. Формульные продажи FBS отличаются от фактических.",
        "article:Артикул в деталях:str|quantity:Количество в деталях:number|purchase_price:Закупочная цена в деталях, ₽:number|null|purchase_cost:Стоимость в деталях, ₽:number|null|context.reconciliation:Доступность расчёта FBS:array",
    ),
    "economics-history": (
        "Дневная история экономики",
        "Последний 21 день графика товара. Текущий день неполный; произвольный период не поддерживается.",
        "article:Артикул:str|day:Дата:date|margin_rub:Маржа, ₽:number|null|margin_complete:Полнота расчёта:bool|turnover_rub:ТО заказов, ₽:number|null|advertising_rub:Расходы рекламы, ₽:number|null|stock_units:Остаток:number|null",
    ),
}


DOCS.update(
    {
        name: (title, OZON_SPECS[name].description, "article:Точный offer_id Ozon:str")
        for name, title in OZON_TITLES.items()
    }
)


def documentation(name):
    from app.agents.catalog_fields import enrich

    title, description, fields = DOCS[name]
    # Split on | only when followed by a new field (nullable types contain |null).
    import re

    entries = re.split(r"\|(?=[\w.\[\]]+:)", fields)
    result = {
        "title": title,
        "description": description,
        "fields": enrich(
            name,
            [
                dict(zip(("name", "description", "type"), entry.split(":", 2), strict=True))
                for entry in entries
            ],
        ),
    }
    from app.agents.yandex_catalog import guide

    yandex = guide(name, result)
    if yandex:
        result["marketplace_guides"] = {"YANDEX MARKET": yandex}
    from app.agents.marketplaces import supports
    from app.agents.ozon_catalog import guide as ozon_guide

    if supports(name, "OZON"):
        result.setdefault("marketplace_guides", {})["OZON"] = ozon_guide(name, result)
    return result


async def employee_catalog(user):
    from app.access.resources import store_marketplace_pairs
    from app.agents.catalog_fields import ENVELOPE
    from app.agents.marketplaces import supports
    from app.web.routers.agent_analytics import analytics_schema
    from app.web.routers.agent_full import SPECS, capabilities

    schema = await analytics_schema()
    available = await capabilities(user)
    scopes = {item["report"]: item["scopes"] for item in available["reports"]}
    common = [{"store": store, "marketplace": mp} for store, mp in store_marketplace_pairs(user)]
    result = []
    for path, methods in schema["paths"].items():
        name = path.rsplit("/", 1)[-1]
        allowed = scopes.get(
            name, common if name in {"stores", "capabilities", "article-stores", "data-status"} else []
        )
        if not allowed:
            continue
        operation = methods["get"]
        result.append(
            {
                "name": name,
                "path": path,
                "operation_id": operation["operationId"],
                **documentation(name),
                "marketplace_support": {mp: supports(name, mp) for mp in ("WB", "YANDEX MARKET", "OZON")},
                "scopes": allowed,
                "parameters": operation.get("parameters", []),
                "response_schema": operation.get("responses", {}).get("200", {}),
                "envelope_fields": [
                    {"path": key, "description": label, "type": kind} for key, label, kind in ENVELOPE
                ]
                if name in SPECS
                else [],
            }
        )
    return {"methods": result}
