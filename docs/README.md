# Документация CheckStock

Начните с [LLM wiki](llm-wiki.md), если нужно быстро разобраться в проекте или дать контекст ИИ-ассистенту. Она указывает на исходный код и подробные документы, но не заменяет проверку реализации перед изменением поведения.

## Устройство проекта и эксплуатация

- [Корневые инструкции агента](../AGENTS.md), [Этапы работы в отдельных чатах и маршрут правок документации](../.agents/skills/checkstock-task-guide/SKILL.md#спланировать-новую-задачу), [документы задач по именам веток](tasks/)
- [Инструкции backend](../app/AGENT.md) и [инструкции frontend](../frontend/AGENT.md)
- [Backend-кейсы](test-cases/backend/) и [правила их оформления](test-cases/backend/AGENT.md); [frontend-кейсы](test-cases/frontend/) и [правила их оформления](test-cases/frontend/AGENT.md)
- [React-оболочка, навигация, локальный запуск и проверка](../frontend/README.md) · [Общая вёрстка юнит-экономики](../frontend/README.md#общая-вёрстка-юнит-экономики)
- [Персональные фичи React: регистрация, назначения, API и проверки](feature-toggles.md)
- [Скилл переноса интерфейса на React и разработки REST API](../.agents/skills/checkstock-react-migration/SKILL.md)

- [Обязательные правила нового и изменяемого кода Ozon и затронутой общей инфраструктуры](../.agents/skills/checkstock-backend/SKILL.md#обязательные-правила-разработки-ozon)
- [Краткие контрактные сценарии «условия и вход → ожидаемый выход», постоянные кейсы и правила автотестов](../.agents/skills/checkstock-testing/SKILL.md)
- [Git-хуки · rebase перед push и проверки перед коммитом](../.githooks/README.md)
- [Архитектура и структура](architecture.md)
- [Интерфейс Ozon: действующие JSON-маршруты и границы переноса общих страниц](ozon-web-contracts.md)
- [Склады и заказы Ozon в калькуляторе](ozon-calculator.md#склады-и-заказы)
- [Интерфейс Ozon: React-таблица, карточка и JSON-маршруты](ozon-web-contracts.md)
- [График динамики Ozon за 7/14/30 дней: источники, пропуски и сравнение](ozon-history.md)
- [Загрузка и нормализация заказов маркетплейсов](architecture.md#заказы-маркетплейсов)
- [Учётные записи без матрицы доступа: контракт и миграция](authentication.md) · [Общая сессия FastAPI и React](authentication.md#сессия-react)
- [Ручные и фоновые загрузки](manual-sync.md)
- [Сайт и планировщик: локальный запуск одной командой, повторы и восстановление](background-jobs.md)
- [Каталог задач: метаданные и подписи расписаний](background-jobs.md#метаданные-каталога-задач)
- [Выгрузка Ozon для снабжения в «ОзонRBM», прочерки и дозагрузка](background-jobs.md#выгрузка-ozon-для-снабжения)
- [Восстановление данных снабжения за выбранную дату](background-jobs.md#восстановление-данных-снабжения) и [сверка 1С](ozon-prices.md#себестоимость-и-комиссия-компании)
- [Асинхронная загрузка заказов Ozon: HTTP, БД и жизненный цикл](background-jobs.md#асинхронные-заказы-ozon)
- [DTO заказов Ozon: проверка данных и совместимость](background-jobs.md#контракты-данных-заказов-ozon)
- [Группы констант: неизменяемые датаклассы и Enum](background-jobs.md#константы-и-перечисления-заказов-ozon)
- [Миграция SQLite в PostgreSQL](postgresql-migration.md)
- [Миграции удалённых отчётов и журналов](retired-report-tables.md)
- [Выпуск версии и развёртывание на сервере](releases.md)
- [Ежедневные резервные копии БД в Google Диск](database-backups.md)
- [Локальный просмотр логов: Grafana, Loki и Alloy](local-observability.md)
- [Скачивание журнала ошибок выгрузок по датам](local-observability.md#скачать-журнал-ошибок-выгрузок)
- [Серверный Compose для Grafana, Loki и Alloy](server-observability.md)
- [Скилл агента для логирования приложения](../.agents/skills/checkstock-logging/SKILL.md)
- [Скилл агента для выпуска и диагностики деплоя](../.agents/skills/checkstock-deploy/SKILL.md)
- [Параметры асинхронного PostgreSQL и SSL](postgresql-migration.md#async-order-connections)

## Остатки, поставки и Google Таблицы

- [Складская схема StarUML: 28 таблиц с русскими названиями и полями](stock-schema.mdj) — открыть через File → Open; [структура SQLite без данных](stock-schema.sql).
- [Атомарность складских операций и повторы запросов](f03-stock-transactions.md)
- [ФФ «ДЕТСКИЙ МИР» и «АВИТО»: только поступления](f03-stock-transactions.md#фф-только-для-поступлений)
- [Поставки на склады маркетплейсов](inbound-supplies.md)
- [Поставки FBO: выбор одного ФФ, проверка остатков и ручное проведение](fbo-stock-movements.md)
- [Табло поставок и серверная отметка «Поставлена на сток»](supply-arrivals.md)
- [Общая Google-выгрузка проектов](project-sheet-export.md)
- [Локальная тестовая выгрузка остатков, заказов и возвратов](project-sheet-export.md#тестовая-выгрузка-остатки)
- [Проверка периода заказов перед FBS-выгрузкой](f09-fbs-export.md)
- [Три самостоятельных блока WB, Ozon и Яндекс Маркета: действия, расписания, итоги и подробности по товарам](google-week-update.md)

## Экономика и цены

- [Общий каталог и товарооборот WB, Ozon и Яндекс Маркета в API v2](economics-performance.md#общий-каталог-и-товарооборот-в-api-v2)
- [Профилирование API юнит-экономики Ozon и исходные измерения](ozon-api-profiling.md)
- [Серверный кеш облегчённого списка Ozon, настройки и измерения](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage4.md)
- [Полный кеш отчётов Ozon, карточки и сравнение нагрузки](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage5.md)
- [Чтение каталога Ozon в одной сборке, SQL и парные замеры](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage6.md)
- [Целевая цена Ozon, зависимости, кеш и сравнение нагрузки](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage7.md)
- [Статусы заказов Ozon, повторные SQL и результаты профилирования](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage8.md)
- [Товарооборот Ozon, пакетная локальность FBO и результаты этапа 9](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage9.md)
- [Остатки Ozon, кеш Warehouses и результаты этапа 10](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage10.md)
- [Общий снимок поставок Ozon, версии и результаты этапа 11](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage11.md)
- [Реклама Ozon и инвалидация заказов, этап 12](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage12.md)
- [Маржинальность Ozon, исторические снимки и корректировки, этап 13](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage13.md)
- [Адресные выборки карточки и Target Price Ozon, этап 14](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage14.md)
- [Профиль CPU, память и оптимизация DTO Ozon, этап 15](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage15.md)
- [Настройки кабинетов, тарифы и внешние справочники Ozon, этап 16](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage16.md)
- [Конкурентное выполнение, очереди и ресурсы Ozon, этап 17](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage17.md)
- [Кеширование и ревизии API Ozon, этап 18](https://github.com/UegeneCrabs/CheckStock/blob/7d34afd793cca1e3b99434471bd5b6b23092ed35/docs/task-results/ozon-api-stage18.md)
- [Backend API Ozon для React-разработчика, этап 19](frontend/ozon/README.md)

- [Исходные параметры Ozon из Google Таблицы: product_id, SKU и общие листы](f05-economics-completeness.md#исходные-параметры-ozon-из-google-таблицы)

- [Почасовой коэффициент D кабинетов WB и прогноз анализатора](wb-cabinet-settings.md)

- [Расходы без ИУ · WB](wb-standard-costs.md) — источники, типизированные контракты, транзакционная публикация снимка, общий загрузчик калькулятора, логистика, хранение и сравнение прибыли.


- [Новинки Ozon: возраст по заказам и остаткам, порог 21 день](ozon-newness.md)

- [Редактирование полей калькулятора Ozon, общий ДРР, подбор цены по прибыли и ROI, подсказки](ozon-calculator.md)
- [React-калькулятор Ozon](ozon-calculator.md#react-калькулятор-ozon)
- [Акции товара Ozon: даты, диаграмма Ганта, общие проценты бустинга, локальные цены, маржа и ROI](ozon-promotions.md)
- [Маржа Ozon за сегодня и период: формула и дневные параметры](ozon-margin.md)
- [Отчёты Ozon: юниточная прибыль, целевая цена и настройка ROI](ozon-reports.md)
- [Связанные артикулы Ozon под калькулятором: модели, переходы и кэш](ozon-calculator.md#контракт-и-модули)

- [Категории Ozon, общий с ЯМ выбор категории и тарифы комиссии FBO](ozon-tariffs.md)

- [Логистика Ozon FBO: окно 30 дней, начисления, дневные снимки и калькулятор](ozon-logistics.md)
- [Моделирование объёма Ozon: литры, маршруты и тарифная оценка](ozon-logistics.md#сценарий-объёма-в-подробном-калькуляторе)
- [Хранение Ozon, еженедельные отчёты FBO, ноль FBS и средняя для новинок](ozon-storage.md)
- [Параметры кабинетов Ozon: цели, выкуп, расходы и комиссии категорий](ozon-cabinet-settings.md)

- [Связанные цены Ozon, СПП, кошелёк, комиссия FBO и дневная история](ozon-prices.md) — подтверждённое изменение предельной цены, журнал операций и [восстановление после прерываний](ozon-prices.md#восстановление-изменений-цен).

- [Анализатор ПРО WB, текущий ROI, сток, цвета, колонки и карточка Юнитки](wb-analyzer.md)
- [Эфемериды WB, ручные недельные цели и история комментариев](ephemerides.md)

- [Внешний финансовый отчёт Яндекс Маркета](yandex-finance.md)
- [Полнота расчёта экономики WB и Яндекс Маркета](f05-economics-completeness.md)
- [Отчёт WB «Рейтинг товаров»: план и контракт](wb-product-rating-report-plan.md)
- [Производительность чтения юнит-экономики и отчётов](economics-performance.md)
- [Полнота расчёта экономики WB, Ozon и Яндекс Маркета](f05-economics-completeness.md)
- [Нулевые и неизвестные остатки Ozon в экономике](f05-economics-completeness.md#ozon)
- [Приостановка товаров Ozon с нулевым остатком](f05-economics-completeness.md#приостановка-товаров-ozon-с-нулевым-остатком)
- [Дневные снимки экономики WB, Ozon и ЯМ](daily-economics-calendar.md)
- [Юнит-экономика Яндекс Маркета](unit-economics-yandex.md) и [API v2 таблицы и карточки](unit-economics-yandex.md#api-v2-таблицы-и-карточки)
- [Общие комментарии в юнит-экономике WB, Яндекс Маркета и Ozon](unit-economics-comments.md)
- [Настройки калькулятора Яндекс Маркета](yandex-calculator-settings.md)
- [Категории и комиссии Яндекс Маркета](yandex-category-commissions.md)
- [Доступы к кабинетам Яндекс Маркета](yandex-access.md)
- [Цены витрины Яндекс Маркета](yandex-storefront-prices.md)
- [Цены WB Кошелька](wb-wallet-prices.md)
- [Выкуп и ДРР Ozon: период кабинета, возвраты и недельный калькулятор](ozon-buyout.md)
- [Реклама Ozon: обновления каждые 30 минут, привязка SKU, догрузка пропусков и лимиты API](ozon-performance-api.md)
- [Дневные суммы рекламы по артикулам в основной ручке Ozon](ozon-performance-api.md#чтение-дневных-таблиц-в-основной-ручке)
- [Общие лимиты Seller и Performance API Ozon: Retry-After, частота, квоты ИП/ООО, очереди и восстановление](ozon-api-limits.md)

## Аналитика Ozon и Яндекс Маркета

- [Аналитика Ozon: Анализатор, Эфемериды, Продажи по API](ozon-analytics.md) — источники и полнота данных, почасовой прогноз, записи, история комментариев и загрузки.
- [Аналитика Яндекс Маркета: Анализатор, Эфемериды, Продажи по API](yandex-analytics.md) — исходные даты отчётов, источники, настройки прогноза, комментарии, API и фоновые загрузки.

## API для ИИ-агентов

- [Расходы WB без ИУ — сравнение прибыли и ROI](wb-standard-costs.md#api-для-ии-агентов)

- [Почасовая и дневная история СПП WB](agent-spp-history.md)
- [Рейтинг склейки WB: сравнение и дневная история через API/MCP](agent-wb-rating.md)

- [API аналитики CheckStock](chatgpt-analytics.md) — каталог отчётов и инструкция MCP.
- [Каталог по маркетплейсам](chatgpt-analytics.md#каталог-по-площадкам) и [общие/отдельные правила ИИ](chatgpt-analytics.md#общая-инструкция-ии-агентов) — просмотр WB, Яндекса и Ozon при едином MCP-подключении.
- [Подключение Claude и ChatGPT через MCP](claude-mcp.md)
- [Автоматическое продление MCP](claude-mcp.md#автоматическое-продление-mcp) — refresh token для доступа только на чтение, ротация и переход старых подключений.
- [Развёртывание API агентов](agent-api-deployment.md) — постоянный том API/MCP, перенос файлов и права контейнера.
- [Сводка прибыли](agent-profit-summary.md)
- [Серверный анализ товаров](agent-server-analysis.md)
- [Расширенные отчёты WB](agent-extended-reports.md)
- [Отчёты Яндекс Маркета](agent-yandex-reports.md)
- [API Ozon для ИИ: методы, поля, ограничения и приёмка](agent-ozon-reports.md)
- [Примеры запросов менеджера](agent-manager-queries.md)

Документы с версиями формул и описаниями выпусков содержат историю изменений. Текущий контракт всегда сверяйте с кодом, тестами и, для HTTP API, с OpenAPI работающего приложения.

## История СПП Яндекс Маркета

[Отчёт СПП ЯМ](yandex-spp-report.md): общая страница WB/ЯМ, отдельные таблицы
часов и дней, почасовой сбор в scheduler и закрытие в 00:05 МСК.
