# LLM wiki: карта проекта CheckStock

Этот файл — точка входа для ИИ-ассистента и разработчика. Он описывает, где искать ответ, а не копирует весь код. Состояние сверено с деревом проекта на 7 октября 2026 года. При расхождении приоритет у текущего кода, схемы БД, тестов и конфигурации запуска; документацию затем нужно обновить.

## Что делает приложение

CheckStock — FastAPI-приложение для каталогов, остатков, поставок, продаж и юнит-экономики Wildberries, Ozon и Яндекс Маркета. В нём есть веб-страницы, HTTP API, API аналитики для ИИ-агентов, фоновые загрузки и выгрузки в Google Таблицы/FTP. [Обзор архитектуры](architecture.md) описывает границы слоёв.

## С чего начинать поиск

React-оболочка на TypeScript и Vite находится в `frontend/`. Она проверяет [общую сессию на основном хосте FastAPI](authentication.md#сессия-react) с отдельным состоянием запуска. Яндекс Маркет и Ozon используют [общую вёрстку](../frontend/README.md#общая-вёрстка-юнит-экономики) и передают данные [таблице юнит-экономики](../frontend/src/unit-economics/ProductTable.tsx). Страница и карточка Ozon находятся в `frontend/src/ozon/`, анализатор Ozon — в `frontend/src/ozon-analyzer/`. [Контракт юнит-экономики](ozon-web-contracts.md#страница-react), [контракт анализатора](ozon-analytics.md#страницы-и-api), [локальный запуск](../frontend/README.md) и [настройка поддомена](releases.md#поддомен-react).

Персональные фичи React регистрируются в `app/core/feature_toggles.py`, проверяются через API в `app/web/routers/feature_toggles.py` и читаются в интерфейсе через `useFeatureToggle`. Активный пользователь с ID 1 управляет назначениями на `/admin/feature-toggles`. [Контракт и команды проверок](feature-toggles.md).

Карточка Яндекс Маркета использует [компоновку расчёта](../frontend/src/unit-economics/CalculatorLayout.tsx), [порядок блоков](../frontend/src/unit-economics/useEconomicsBlocks.ts) и [изменение ширины](../frontend/src/unit-economics/useDrawerResize.ts).
Черновой пересчёт и операции с ценой Ozon описаны в [разделе React-калькулятора](ozon-calculator.md#react-калькулятор-ozon).

Общие GET каталога и товарооборота трёх площадок находятся в
`app/web/routers/marketplace_read.py`. React-юнитка Яндекса использует ТО для
состава и начального порядка строк. [Контракт API v2](economics-performance.md#общий-каталог-и-товарооборот-в-api-v2).

Таблица и карточка Яндекс Маркета находятся в `frontend/src/yandex-economics/`. Страница открывается после проверки сессии и персонального флага и читает API v2 из `app/web/api/yandex_unit_economics.py`. [Правила выбора версии](unit-economics-yandex.md#выбор-версии-страницы) · [Контракт API v2](unit-economics-yandex.md#api-v2-таблицы-и-карточки).

| Задача | Сначала открыть |
|---|---|
| Спецификация, проектирование кейсов и реализация в отдельных чатах, маршрут правок документации | [Корневые инструкции](../AGENTS.md), [этапы и передача задачи](../.agents/skills/checkstock-task-guide/SKILL.md#спланировать-новую-задачу), [документы по именам веток](tasks/) |
| Разработка backend | [Инструкции backend](../app/AGENT.md), [проверки SQLAlchemy и типизации перед коммитом](../.githooks/README.md) |
| Разработка frontend | [Инструкции frontend](../frontend/AGENT.md) |
| Краткие сценарии контрактов: условия и вход → ожидаемый выход; подробные тест-кейсы | [Единые правила тестирования](../.agents/skills/checkstock-testing/SKILL.md), [backend-кейсы и правила](test-cases/backend/AGENT.md), [frontend-кейсы и правила](test-cases/frontend/AGENT.md) |
| Перенос интерфейса на React | [Скилл переноса](../.agents/skills/checkstock-react-migration/SKILL.md), `frontend/`, текущая страница в `templates/`, `static/` и `app/web/routers/` |
| Архитектурные правила Ozon | [Новый и изменяемый код Ozon и затронутая общая инфраструктура](../.agents/skills/checkstock-backend/SKILL.md#обязательные-правила-разработки-ozon) |
| Сборка приложения и список подключённых роутеров | `app/main.py`, `app/web/routers/__init__.py` |
| URL, права и обработка запроса | `app/web/routers/`, `app/web/middleware.py`, `app/web/dependencies.py` |
| Пользователи, сессии, ежедневная очистка и прежняя матрица доступа | `app/application/identity.py`, `app/jobs/background.py`, `app/repositories/identity_migration.py`, [контракт и миграция](authentication.md) |
| Прикладной сценарий складского изменения | `app/application/`, `app/infrastructure/stock_repository.py`, [контракт транзакций](f03-stock-transactions.md) |
| ФФ «ДЕТСКИЙ МИР» и «АВИТО»: поступления и запрет списания | `app/stock/fulfillment_policy.py`, `FULFILLMENT_POLICY`, [ограничения и списки отправителей](f03-stock-transactions.md#фф-только-для-поступлений) |
| Поставки FBO: один ФФ, обработка, нехватка и ручное проведение | `app/application/fbo_stock.py`, `app/infrastructure/fbo_stock_repository.py`, `static/stock/transit.js`, [контракт](fbo-stock-movements.md) |
| Расписание поставок и отметка «Поставлена на сток» | `app/application/supply_arrival_stock.py`, `app/infrastructure/supply_arrival_stock_repository.py`, `static/stock/supply-arrivals.js`, [хранение, ID и API](supply-arrivals.md#отметка-поставлена-на-сток) |
| SQL, снимки и старые read-модели | `app/repositories/`, `app/db.py` |
| Схема и подключение БД | `app/repositories/schema.py`, `app/infrastructure/database.py`, `app/config.py` |
| Удаление встроенного отчёта Яндекса, складских пометок и старых журналов | `app/repositories/retired_reports_migration.py`, `app/repositories/analyzer_notes_migration.py`, [список таблиц и порядок миграций](retired-report-tables.md) |
| Загрузка маркетплейса | `app/wb/`, `app/ozon/`, `app/yandex/`, `app/jobs/` |
| Цены Ozon, комиссия за продажу FBO и дневная история | `app/economics/ozon_prices.py`, `app/ozon/async_prices.py`, `app/infrastructure/async_prices_repository.py`, `app/infrastructure/async_commissions_repository.py`, [контракт](ozon-prices.md) |
| Связанные цены калькулятора Ozon, СПП, кошелёк и комиссия | `app/economics/ozon_price_calculator.py`, `app/dto/ozon_price_calculator.py`, `static/economics/ozon/prices.js`, [формулы и источники себестоимости](ozon-prices.md#связь-цен-калькулятора) |
| Связанные артикулы Ozon (варианты одной модели) | `app/application/ozon_related.py`, `app/ozon/async_related.py`, `static/economics/ozon/related.js`, [контракт и кэш](ozon-calculator.md#контракт-и-модули) |
| Акции товара Ozon, доступность, бустинг и расчёт цен | `app/application/ozon_promotions.py`, `app/ozon/async_promotions.py`, `app/economics/ozon_promotion_calculator.py`, `static/economics/ozon/{promotions,promotion-table,settings}.js`, [контракт и таблица акций](ozon-promotions.md) |
| Склады и заказы артикула Ozon | `app/application/ozon_warehouses.py`, `app/infrastructure/ozon_warehouse_repository.py`, `static/economics/ozon/warehouses.js`, [периоды и источники](ozon-calculator.md#склады-и-заказы) |
| График Ozon за 7/14/30 дней и сравнение с прошлой неделей | `app/application/ozon_history.py`, `app/infrastructure/ozon_history_repository.py`, `static/economics/ozon/history.js`, [источники и пропуски](ozon-history.md) |
| Редактирование расходов, выкупа, рекламы и налогов Ozon; общий ДРР, подбор цены по прибыли и ROI, подсказки | `app/economics/ozon_calculator.py`, `app/economics/ozon_roi_calculator.py`, `app/dto/ozon_calculator.py`, `static/economics/ozon/calculator.js`, `static/economics/ozon/calculator-help{,-content}.js`, [локальные сценарии и подсказки](ozon-calculator.md) |
| Маржа Ozon за сегодня и диапазон | `app/economics/ozon_margin.py`, `app/ozon/margin_normalizer.py`, `app/infrastructure/ozon_margin_repository.py`, `app/jobs/ozon_margin.py`, [формула и история](ozon-margin.md) |
| Отчёты Ozon: юниточная прибыль, целевая цена, ROI кабинета и товара | `app/application/ozon_reports.py`, `app/economics/{ozon_reports,ozon_target_prices}.py`, `app/infrastructure/ozon_reports_repository.py`, `app/web/routers/ozon_reports.py`, `static/economics/ozon/reports.js`, [расчёты, источники и HTTP-контракты](ozon-reports.md) |
| Лимиты Seller/Performance API Ozon, Retry-After, квоты организаций и продолжение отчётов | `app/application/ozon_limits.py`, `app/ozon/rate_normalizer.py`, `app/infrastructure/ozon_limits_repository.py`, `app/ozon/performance_limits.py`, [контроль запросов и резервов](ozon-api-limits.md) |
| Загрузка хранения Ozon FBO по понедельникам | `app/jobs/ozon_storage_schedule.py`, `app/jobs/ozon.py`, [расписание и снимки](ozon-storage.md#задача-и-калькулятор) |
| Выбор категории Ozon и тариф FBO по цене | `app/application/ozon_tariffs.py`, `app/ozon/async_categories.py`, `static/economics/ozon/categories.js`, общий с ЯМ выбор `static/economics/shared/categories.{js,css}`, [источник и обновление справочника](ozon-tariffs.md) |
| Каталог задач, названия и подписи расписаний | `app/core/constants.py`, `app/jobs/catalog.py`, [метаданные](background-jobs.md#метаданные-каталога-задач) |
| Автоматическое расписание, повторы и восстановление | `app/jobs/worker.py`, `app/jobs/scheduling.py`, `app/repositories/job_schedules.py`, [контракт планировщика](background-jobs.md) |
| Локальный запуск сайта и загрузчика одной командой | `run.py`, `app/development.py`, `app/infrastructure/process_job.py`, [запуск и остановка](background-jobs.md#запуск) |
| Логирование и просмотр логов FastAPI и планировщика | `app/core/logging_config.py`, `deploy/observability/`, [правила записи логов](../.agents/skills/checkstock-logging/SKILL.md), [локальный стенд](local-observability.md), [серверный Compose](server-observability.md) |
| Загрузка и нормализация заказов | `app/orders/sync.py`, `app/orders/normalizers/`, [устройство модуля](architecture.md#заказы-маркетплейсов), [контракт FBS](f09-fbs-export.md) |
| Скорость таблиц, графиков и отчётов WB и Яндекс Маркета | `app/yandex/economics.py`, `app/web/routers/unit_economics.py`, [область оптимизаций](economics-performance.md) |
| Реклама и продаваемые остатки Яндекс Маркета | `app/yandex/advertising_metrics.py`, `app/economics/yandex/advertising_report.py`, [юнит-экономика ЯМ](unit-economics-yandex.md) |
| Юнит-экономика и цены | `app/economics/`, `app/yandex/economics*.py`, `app/web/routers/unit_economics.py` |
| Общие комментарии к товарам в юнит-экономике | `app/web/routers/product_comments.py`, `app/infrastructure/product_comments_repository.py`, `static/economics/shared/product-comments.js`, `frontend/src/BackgroundProcesses.tsx`, `frontend/src/yandex-economics/useProductComments.ts`, [хранение, React и перенос](unit-economics-comments.md) |
| Дневные снимки экономики WB/Ozon/ЯМ | `app/repositories/daily_economics.py`, `app/infrastructure/{daily_economics_orm,ozon_calendar_repository}.py`, [хранение и потребители](daily-economics-calendar.md) |
| Эфемериды и недельные комментарии WB | `app/analytics/ephemerides.py`, `app/repositories/ephemerides.py`, `app/jobs/wb_transit.py`, [контракт](ephemerides.md) |
| Отчёт WB «Рейтинг товаров» | `app/economics/wb/rating_report.py`, `app/web/routers/rating_report.py`, `app/application/wb_product_rating.py`, [полнота данных](f05-economics-completeness.md) |
| API рейтинга склейки WB: сравнение и история | `app/agents/rating_reports.py`, `app/application/agent_rating.py`, `app/dto/agent_rating.py`, `app/infrastructure/agent_rating_repository.py`, [методы и ограничения](agent-wb-rating.md) |
| API дневных цен Яндекс Маркета | `app/agents/yandex_price_history.py`, `app/agents/yandex_reports.py`, `app/repositories/yandex_economics.py`, [источники и ограничения](agent-yandex-reports.md) |
| Расходы без ИУ WB | `app/application/wb_standard_costs.py`, `app/infrastructure/wb_standard_costs_repository.py`, `app/economics/wb/catalogue.py`, `app/dto/wb_standard_costs.py`, `app/economics/wb/standard_sources.py`, `app/economics/wb/standard_costs.py`, `app/economics/wb/standard_sync.py`, `app/wb/standard_costs.py`, `app/wb/standard_costs_sources.py`, `app/economics/wb/standard_logistics.py`, `app/economics/wb/standard_storage.py`, `app/web/routers/wb_standard_costs.py`, [контракт](wb-standard-costs.md) |
| Коэффициент D по часам для каждого кабинета WB | `app/analytics/analyzer.py`, `app/dto/unit_economics_1c.py`, `static/economics/wb/cabinet-settings.js`, [значения, время и сохранение](wb-cabinet-settings.md) |
| Асинхронные заказы Ozon | `app/economics/ozon_turnover.py`, `app/orders/ozon_async.py`, `app/ozon/async_api.py`, `app/infrastructure/async_*`, `app/jobs/async_*`, [контракт](background-jobs.md#асинхронные-заказы-ozon) |
| Группы констант, датаклассы и Enum | `app/core/constants.py`: `OZON_ORDERS`, `OZON_API`, `JOBS` и общая инфраструктура; [правила использования](background-jobs.md#константы-и-перечисления-заказов-ozon) |
| Типы и проверка заказов Ozon, восстановление артикула по SKU | `app/dto/orders.py`, `app/dto/ozon_orders.py`, `app/infrastructure/async_catalog_repository.py`, `app/orders/normalizers/ozon_legacy.py`, [DTO и совместимость](background-jobs.md#контракты-данных-заказов-ozon) |
| Параметры асинхронного PostgreSQL | `app/dto/database.py`, `app/infrastructure/async_database.py`, [подключение и SSL](postgresql-migration.md#async-order-connections) |
| Частичные ТО и реклама Ozon | `app/infrastructure/async_turnover_repository.py`, `app/ozon/turnover_normalizer.py`, [полнота](f05-economics-completeness.md#то-и-рекламные-расходы-ozon) |
| Нулевые и неизвестные остатки Ozon в экономике | `app/dto/ozon_stock.py`, `app/ozon/stock_normalizer.py`, [подтверждение полного снимка](f05-economics-completeness.md#ozon) |
| Приостановка товаров Ozon с нулевым остатком | `app/infrastructure/ozon_stock_repository.py`, `app/web/ozon_product_access.py`, [критерии и восстановление](f05-economics-completeness.md#приостановка-товаров-ozon-с-нулевым-остатком) |
| Скорость таблиц, графиков и отчётов юнит-экономики | `app/ozon/advertising_read_index.py`, `app/yandex/economics.py`, `app/web/routers/unit_economics.py`, [область оптимизаций и проверки](economics-performance.md) |
| Выкуп и ДРР Ozon, сегодняшние CPC/CPO | `app/ozon/drr.py`, `app/dto/ozon_economics.py`, `app/infrastructure/ozon_economics_repository.py`, [формулы и даты](ozon-buyout.md) |
| Реклама Ozon каждые 30 минут, пропуски, кэш отчётов и лимиты | `app/economics/ozon_advertising_breakdown.py`, `app/ozon/async_performance.py`, `app/infrastructure/async_advertising_repository.py`, `app/infrastructure/ozon_article_reports.py`, [контракт и ограничения](ozon-performance-api.md) |
| Выкуп и ДРР Ozon, недельные CPC/CPO калькулятора | `app/ozon/drr.py`, `app/dto/ozon_economics.py`, `app/infrastructure/ozon_economics_repository.py`, [формулы и даты](ozon-buyout.md) |
| Реклама Ozon каждые 30 минут, пропуски, кэш отчётов и лимиты | `app/economics/ozon_advertising_breakdown.py`, `app/ozon/async_performance.py`, `app/infrastructure/async_advertising_repository.py`, [контракт и ограничения](ozon-performance-api.md) |
| Настройки кабинетов Ozon, цели, выкуп каждые 4 часа, налоги | `app/application/ozon_cabinet.py`, `app/dto/ozon_buyout.py`, `app/ozon/cabinet_normalizer.py`, `app/infrastructure/ozon_cabinet_repository.py`, `static/economics/ozon/settings.js`, [контракт и категории](ozon-cabinet-settings.md) |
| Логистика Ozon FBO, дневные снимки за 30 дней | `app/application/ozon_logistics.py`, `app/ozon/{async_logistics,logistics_normalizer}.py`, `app/infrastructure/async_logistics_repository.py`, `static/economics/ozon/logistics.js`, [формулы и сохранение](ozon-logistics.md) |
| Сценарий объёма Ozon в литрах и тариф маршрута FBO | `app/economics/ozon_logistics_volume.py`, `app/dto/ozon_logistics_volume.py`, `app/infrastructure/ozon_logistics_tariffs.py`, [источник тарифов, границы и ограничения](ozon-logistics.md#сценарий-объёма-в-подробном-калькуляторе) |
| Хранение Ozon FBO, дневные снимки за 30 дней | `app/application/ozon_storage.py`, `app/ozon/{async_storage,storage_normalizer}.py`, `app/infrastructure/async_storage_repository.py`, [источники и формула](ozon-storage.md) |
| Хранение в Юните, марже и истории Ozon | `app/economics/ozon_storage_costs.py`, `app/infrastructure/ozon_storage_costs_repository.py`, [ноль FBS и средняя магазина](ozon-storage.md#ноль-при-заказах-только-fbs) |
| Реклама Ozon каждые 30 минут, пропуски, кэш отчётов, привязка SKU и лимиты | `app/economics/ozon_advertising_breakdown.py`, `app/economics/ozon_advertising_articles.py`, `app/ozon/async_performance.py`, `app/infrastructure/async_advertising_repository.py`, [контракт и ограничения](ozon-performance-api.md) |
| Анализатор ПРО WB | `app/analytics/analyzer.py`, `static/analytics/analyzer-model.js`, `static/analytics/analyzer.js`, `templates/analytics/wb/analyzer.html`, [таблица и карточка Юнитки](wb-analyzer.md) |
| Расписание поставок FBO/FBW/FBY | `app/jobs/inbound_schedule.py`, `INBOUND_SCHEDULE`, [поставки](inbound-supplies.md) |
| Эфемериды, ручные цели и недельные комментарии WB | `app/analytics/ephemerides.py`, `app/infrastructure/ephemerides_goal_repository.py`, `app/repositories/ephemerides.py`, `app/jobs/wb_transit.py`, `app/jobs/wb_ephemerides.py`, [контракт](ephemerides.md) |
| Внешний финансовый отчёт Яндекс Маркета | `app/access/sections.py`, пункт «Финансовые отчёты → Яндекс» в обеих шапках, [инструкция](yandex-finance.md) |
| Новинки Ozon, порог 21 день | `app/ozon/newness.py`, `app/infrastructure/ozon_newness_repository.py`, [источники и контракт](ozon-newness.md) |
| Веб-интерфейс | `templates/`, `static/`, соответствующий файл в `app/web/routers/` |
| Интерфейс Ozon и общие страницы без Python-разметки | `app/web/client_page.py`, `app/dto/{integrations,ui,stock_pages,ozon_economics,google_export}.py`, `app/infrastructure/async_read_models.py`, `static/common/client-page.js`, [контракты и границы переноса](ozon-web-contracts.md) |
| Выгрузки и Google-интеграция | `app/exports/`, `app/integrations/`, [формат выгрузки](project-sheet-export.md) |
| Ozon для снабжения в 05:00 МСК и дополнение пропусков | `app/jobs/ozon_procurement.py`, `app/application/ozon_procurement.py`, `app/infrastructure/ozon_procurement_repository.py`, `app/integrations/ozon_procurement_sheet.py`, [настройка и защита листа](background-jobs.md#выгрузка-ozon-для-снабжения), [восстановление](background-jobs.md#восстановление-данных-снабжения), [сверка 1С](ozon-prices.md#себестоимость-и-комиссия-компании) |
| Локальная тестовая выгрузка остатков, заказов и возвратов | `app/application/google_stock_test.py`, `app/application/google_test_order_report.py`, `app/jobs/google_stock_test.py`, [настройка и запуск](project-sheet-export.md#тестовая-выгрузка-остатки) |
| Журнал ошибок выгрузок | `app/core/export_journal.py`, `app/exports/export_journal.py`, `app/web/routers/export_journal.py`, [скачивание Excel и хранение](local-observability.md#скачать-журнал-ошибок-выгрузок) |
| Три блока WB/Ozon/ЯМ с обычными и недельными действиями, расписаниями и итогами | `app/application/{google_weeks,ozon_google_export}.py`, `app/infrastructure/google_week_repository.py`, `app/integrations/google_week_{client,plans}.py`, `app/web/routers/google_weeks.py`, `static/integrations/google-week-{update,report}.js`, [контракт и перенос настроек](google-week-update.md) |
| Инструкции ИИ: общие правила и разделы WB/Яндекс/Ozon в едином MCP | `static/agents/agent-instructions-full.txt`, `static/agents/instruction-sections.js`, `static/agents/instructions.js`, [правила обновления](chatgpt-analytics.md#общая-инструкция-ии-агентов) |
| Каталог API по маркетплейсам | `templates/agents/catalog.html`, `static/agents/catalog.js`, `app/agents/catalog.py`, [представление и фильтрация](chatgpt-analytics.md#каталог-по-площадкам) |
| Анализатор, эфемериды и Продажи по API Ozon | `app/application/ozon_analytics.py`, `app/infrastructure/ozon_analytics_repository.py`, `app/ozon/analytics_normalizer.py`, `app/web/routers/ozon_analytics.py`, общие `static/analytics/`, [контракт](ozon-analytics.md) |
| Анализатор, эфемериды и Продажи по API Яндекс Маркета | `app/application/yandex_analytics.py`, `app/analytics/yandex_*.py`, `app/infrastructure/yandex_analytics_repository.py`, `app/web/routers/yandex_analytics.py`, общие `static/analytics/`, [контракт](yandex-analytics.md) |
| Закупка, ФФ и теги Ozon из Google Таблицы; сопоставление product_id/SKU | `app/economics/sources/ozon.py`, `app/dto/ozon_source.py`, `app/repositories/unit_economics_1c.py`, [источник и полнота](f05-economics-completeness.md#исходные-параметры-ozon-из-google-таблицы) |
| Восстановление отправки цены и минимума Ozon | `app/application/ozon_price_recovery.py`, `app/infrastructure/ozon_price_changes_repository.py`, `app/jobs/ozon_price_recovery.py`, [срок и блокировки](ozon-prices.md#восстановление-изменений-цен), [диагностика](background-jobs.md#восстановление-изменений-цен-ozon) |
| Сохранение предельной цены Ozon из калькулятора, подтверждение и журнал | `app/application/ozon_price_changes.py`, `app/dto/ozon_price_changes.py`, `app/economics/ozon_price_changes.py`, `app/ozon/async_price_changes.py`, `app/web/routers/ozon_prices.py`, `static/economics/ozon/price-save.js`, [контракт](ozon-prices.md#сохранение-цены-из-калькулятора) |
| API Ozon для ИИ | `app/application/agent_ozon.py`, `app/agents/ozon_*.py`, `app/infrastructure/agent_ozon_repository.py`, [контракт и приёмка](agent-ozon-reports.md) |
| API ИИ-агентов | `app/agents/`, `app/web/routers/agent_*.py`, [контракт API](chatgpt-analytics.md) |
| Продление OAuth MCP без ежечасного согласия | `app/agents/mcp_store.py`, `app/web/routers/agent_mcp.py`, [выдача refresh token и переход](claude-mcp.md#автоматическое-продление-mcp) |
| Постоянные хранилища API/MCP в Docker | `deploy/docker-compose.yml`, `scripts/ops/prepare_agent_storage.py`, [перенос и права](agent-api-deployment.md#переход-с-файлов-в-secrets) |
| Команды обслуживания | `scripts/`, [список команд](../scripts/README.md) |
| Ежедневный бэкап БД в Google Диск, 08:00 МСК | `app/jobs/database_backup.py`, `app/application/database_backup.py`, `app/integrations/database_backup_drive.py`, [хранение, загрузка и восстановление](database-backups.md) |
| Статические проверки | `pyproject.toml`, цели `lint` и `check` в `Makefile` |

## Поток запроса и данных

История СПП WB для ИИ-агентов: `app/application/spp_history.py`, модели `app/dto/spp_history.py`,
репозиторий `app/infrastructure/spp_history_repository.py`, регистрация в
`app/agents/extended_reports.py`; [поля и ограничения](agent-spp-history.md).

`app.main:create_app` создаёт приложение и `ApplicationContainer`, подключает middleware и роутеры. Для части новых сценариев маршрут вызывает сервис из `app/application`, а тот работает через порт и SQLAlchemy Unit of Work в `app/infrastructure`. Часть аналитических чтений и загрузчиков по-прежнему использует `app/repositories` и фасад `app/db.py`; поэтому не следует предполагать, что весь код проходит через один слой. `app/jobs/background.py` содержит общую инициализацию и описания задач. Автоматические задачи запускает отдельный `app/jobs/worker.py`; вебовый `lifespan` их не запускает.

Складские HTTP-изменения требуют `Idempotency-Key`; повтор с тем же ключом не должен повторять начисление. Подробности и границы транзакции — в [F03](f03-stock-transactions.md). Для экономических отчётов различайте отсутствие данных и подтверждённый ноль; источники и полнота описаны в [F05](f05-economics-completeness.md).

## Где живёт состояние

- Локально по умолчанию используется SQLite `data/checkstock.db`; при `CHECKSTOCK_DATABASE_URL` — PostgreSQL. В `deploy/docker-compose.yml` PostgreSQL хранится в томе `postgres-data`.
- Настройки окружения и значения по умолчанию определены в `app/config.py`; образец — `.env.example`. Настройки отдельных фоновых задач дополнительно хранятся в БД через `app/jobs/settings.py`.
- Сроки и попытки автоматических загрузок хранятся в `sync_job_schedules`; история и отображаемые статусы — в `sync_job_runs` и `sync_job_states`. Они переживают перезапуск планировщика.
- Секреты берутся из `secrets/` или путей, заданных переменными окружения. Образцы файлов — в `secrets/example/`; реальные секреты и локальные данные не коммитятся.
- Шаблоны страниц находятся в `templates/`, клиентский код — в `static/`. Состояние браузерных сборщиков хранится в `data/` или Docker volumes.

## Запуск и проверка

- [Профилирование Ozon: маршруты, кеширование, SQL и воспроизводимые измерения](ozon-api-profiling.md)
- [Серверный кеш облегчённого списка Ozon, настройки и измерения](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage4.md)
- [Остатки Ozon и кеш складского блока, этап 10](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage10.md)
- [Поставки Ozon, общий кеш снимков и складской индекс, этап 11](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage11.md)
- [Рекламные источники, согласование версий и инвалидация статуса заказов, этап 12](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage12.md)
- [История маржи Ozon, журнал поправок и ревизии, этап 13](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage13.md)
- [Адресные данные карточки Ozon и магазинные показатели, этап 14](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage14.md)
- [Профиль CPU, память и оптимизация DTO Ozon, этап 15](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage15.md)
- [Источники настроек, тарифы, категории и инвалидация Ozon, этап 16](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage16.md)
- [Адресные и тяжёлые сборки Ozon, пул и измерения HTTP, этап 17](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage17.md)
- [Кеширование и ревизии API Ozon, этап 18](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage18.md)
- [Контракты браузерного API Ozon и план приёмки React, этап 19](frontend/ozon/README.md)
- [Полный кеш отчётов Ozon, карточки и сравнение нагрузки](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage5.md)

Выпуск из `master` через `dev-release`, тег, обязательный дамп PostgreSQL и
обновление сервера описаны в [инструкции по релизам](releases.md). Для работы
агента с выпуском и ошибками Actions применяйте [скилл деплоя](../.agents/skills/checkstock-deploy/SKILL.md).

Из корня проекта установите `requirements-dev.txt`, скопируйте `.env.example` в `.env`, добавьте необходимые файлы в `secrets/` и запустите `python run.py` с активированным окружением. Команда запускает сайт с reload и планировщик в одном терминале; `Ctrl+C` останавливает оба процесса. Для Docker используйте `docker compose --env-file .env -f deploy/docker-compose.yml up --build -d`; Compose запускает отдельный сервис `scheduler` и требует `POSTGRES_PASSWORD` в `.env`. Веб проверяется через `/healthz` и `/readyz`, планировщик — командой `python -m app.jobs.worker --healthcheck`.

Для проверок Ruff запустите `python -m ruff format --check app scripts run.py` и `python -m ruff check app scripts run.py`.
Перед коммитом Git hook сравнивает индекс Git с `HEAD`. Он проверяет правила SQLAlchemy для новых функций. Типизацию изменённых функций и методов проверяет `check_type_policy.py`, а поля и наследование классов — `check_class_policy.py`. В полях действует общий запрет на `dict`, `JsonValue` и другие широкие типы. Режим `--worktree` проверяет рабочую копию. Затем хук запускает `npm --prefix frontend test` и `unittest` для `.githooks/` и `tests/`. Для push и открытия PR используется результат этого прогона. [Настройка pre-commit](../.githooks/README.md).

При отправке текущей рабочей ветки `pre-push` обновляет `origin/master` и при необходимости выполняет rebase. После успешного rebase нужно повторить `git push`. При конфликте хук показывает затронутые файлы и останавливает отправку. [Правила pre-push](../.githooks/README.md#перед-отправкой-ветки).

После объединения локальной ветки и stash 19 октября 2026 года модули Ozon подключены через `app/jobs/ozon.py`, `app/web/ozon_jobs.py` и `app/web/routers/ozon_economics.py`. Страница использует асинхронный JSON API; пять задач обслуживают заказы, цены с комиссией, закрытие дней, рекламу и дневную логистику. Общие складские страницы сохраняют прежние обработчики; [фактические подключения и совместимость](architecture.md#состояние-объединения-19-октября-2026).

`python -m mypy` проверяет типизированный контур асинхронных заказов Ozon;
список файлов и строгие настройки заданы в `pyproject.toml`. Проверка входит
в `make check`, зависимость — в `requirements-dev.txt`.

## Как обновлять wiki

1. Найдите текущую реализацию по таблице выше и проверьте связанные тесты, настройки и схемы.
2. Обновите подробный предметный документ, если изменились контракт, формула, источник данных или порядок запуска.
3. Обновите этот указатель и [индекс документов](README.md), если появились новые модули или инструкции.
4. Для HTTP API сверяйте описание с `/openapi.json` или специализированной схемой `/api/agent/v1/openapi.json` запущенного приложения.

Не помещайте в wiki ключи, содержимое `.env`, реальные данные клиентов и временные результаты выгрузок.

## История СПП Яндекс Маркета

[Отчёт СПП ЯМ](yandex-spp-report.md): общая страница WB/ЯМ, отдельные таблицы
часов и дней, почасовой сбор в scheduler и закрытие в 00:05 МСК.
