# Маршруты и независимые блоки Ozon

Карта составлена по OpenAPI приложения и реализациям роутеров. Метод и URL определяют HTTP-вход. Для базового GET ветвь выбирается по магазину, артикулу и датам. Аутентификация и проверка прав выполняются при каждом запросе, включая HIT. Политики A–H расшифрованы в [карте кеширования](ozon-cache-policy-stage18.md).

| Метод | URL | Назначение | DTO тела → ответа | Авторизация и область | Источники | Стоимость | Политика |
|---|---|---|---|---|---|---|---|
| GET | `/api/unit-economics-1c/ozon` | Стандартный или параметризованный полный отчёт, по одному артикулу карточка | OzonProducts / OzonProductDetail | Сессия, доступ к экономике и выбранным магазинам | Каталог, оборот, цены, финансы, реклама, настройки, остатки и поставки | Тяжёлый полный, короткая адресная карточка | A, 3 пространства ключей. Полный гибрид JSON/gzip |
| GET | `/api/unit-economics-1c/ozon/products` | Первичный облегчённый список | OzonProductList | Сессия, доступ к экономике и выбранным магазинам | Те же агрегаты с отдельной проекцией | Тяжёлый | A, компактные DTO |
| GET | `/api/unit-economics-1c/ozon/warehouses` | Склады товара | OzonWarehouses | Сессия, доступ к экономике и выбранным магазинам | FBO/FBS, ФФ, адресные заказы, поставки | Короткий, отдельный допуск | A, отдельно переиспользуются снимок и индекс |
| GET | `/api/unit-economics-1c/ozon/history` | Дни товара и сравнение периодов | OzonHistory | Сессия, доступ к экономике и выбранным магазинам | Снимки цен, остатки, заказы, продажи, выкупы, воронка, реклама, маржа и журнал | Адресный или тяжёлый по длине | A, 90 с, независимые версии |
| GET | `/api/unit-economics-1c/ozon/history/settings` | Настройки графика | OzonChartSettings / null | Сессия и личная область | Запись по user_id | Короткое чтение | D, личная версия |
| PUT | `/api/unit-economics-1c/ozon/history/settings` | Сохранение графика | OzonChartSettings → OzonChartSettings | Сессия и личная область | Запись по user_id | Короткая транзакция | G, только личные данные |
| GET | `/api/unit-economics-1c/ozon/reports/target-price` | Целевые цены | OzonTargetReport | Сессия, доступ к экономике и выбранным магазинам | Адресная или полная экономика, цели, остатки, цены | От адресной до тяжёлой | A, отдельный ключ |
| GET | `/api/unit-economics-1c/ozon/reports/unit-profit` | Детали прибыли и фильтры результата | OzonProfitReport | Сессия, доступ к экономике и выбранным магазинам | Экономика, история остатков, категории Seller, журнал маржи | Тяжёлый | A, 60 с при полных категориях |
| GET | `/api/unit-economics-1c/ozon/reports/unit-profit/filters` | Поля фильтров | OzonFilterResult | Сессия, доступ к экономике и выбранным магазинам | Каталог, менеджеры, внешние категории | Чтение с сетевой подкачкой | B, категории. Свежий каталог без готового тела |
| GET | `/api/unit-economics-1c/ozon/cabinets` | Сводка доступных кабинетов | OzonCabinets | Сессия, доступ к экономике и выбранным магазинам | Настройки и командные комиссии 1С | Короткий агрегат | D, прямое чтение |
| GET | `/api/unit-economics-1c/ozon/cabinets/{store}` | Настройки кабинета | OzonCabinetRecord | Сессия, доступ к экономике и выбранным магазинам | Запись кабинета | Короткое чтение | D, прямое чтение |
| PUT | `/api/unit-economics-1c/ozon/cabinets/{store}` | Сохранение раздела кабинета | OzonCabinetUpdate → OzonCabinetRecord | Сессия, доступ к экономике и выбранным магазинам | Ревизия настроек и ledger в транзакции | Короткая транзакция | G, отчёты кабинета |
| GET | `/api/unit-economics-1c/ozon/reports/target-price/settings/{store}` | Текущие цели кабинета | OzonGoalSettings | Сессия, доступ к экономике и выбранным магазинам | Запись кабинета | Короткое чтение | D |
| PUT | `/api/unit-economics-1c/ozon/reports/target-price/settings/{store}` | Установка общих целей | OzonGoalSettingsChange → OzonGoalSettings | Сессия, доступ к экономике и выбранным магазинам | Сохранение кабинета | Короткая транзакция | G, финансовая ревизия |
| PUT | `/api/unit-economics-1c/ozon/reports/target-price/{store}/targets` | Индивидуальная цель | OzonTargetChange → OzonTargetRecord | Сессия, доступ к экономике и выбранным магазинам | Настройки артикула и ревизии | Короткая транзакция | G |
| DELETE | `/api/unit-economics-1c/ozon/reports/target-price/{store}/targets` | Удаление индивидуальной цели | OzonTargetRecord | Сессия, доступ к экономике и выбранным магазинам | Настройки артикула и ревизии | Короткая транзакция | G |
| POST | `/api/unit-economics-1c/ozon/reports/target-price/{store}/preview` | Предпросмотр цены с параметрами | OzonTargetPreview → OzonTargetReport | Сессия, доступ к экономике и выбранным магазинам | Адресная экономика и цели | Адресный с расчётом | F, общий допуск для тяжёлых вариантов |
| GET | `/api/unit-economics-1c/ozon/tariffs` | Тарифы комиссий | OzonTariffCatalog | Сессия, доступ к экономике и выбранным магазинам | Загруженный неизменяемый каталог | Готовые байты | E |
| GET | `/api/unit-economics-1c/ozon/logistics/tariffs` | Тарифы логистики | LogisticsTariffOptions | Сессия, доступ к экономике и выбранным магазинам | Локальный каталог и московская дата | Готовые байты | E |
| GET | `/api/unit-economics-1c/ozon/category` | Категория артикула | OzonCategorySelection | Сессия, доступ к экономике и выбранным магазинам | Seller API и дерево | Сетевой | B, индексы и TTL |
| GET | `/api/unit-economics-1c/ozon/related` | Связанные товары | OzonRelatedProducts | Сессия, доступ к экономике и выбранным магазинам | Локальный каталог и модели Seller API | Сетевой с коротким локальным запросом | B, данные связей |
| GET | `/api/unit-economics-1c/ozon/promotions` | Акции товара | OzonPromotions | Сессия, доступ к экономике и выбранным магазинам | Видимый артикул и Seller API | Сетевой | B, ограниченный DTO |
| GET | `/api/unit-economics-1c/ozon/promotions/settings` | Настройка буста | OzonBoostRecord | Сессия и личная область | Текущая настройка пользователя | Короткое чтение | D |
| PUT | `/api/unit-economics-1c/ozon/promotions/settings` | Сохранение буста | OzonBoostUpdate → OzonBoostRecord | Сессия и личная область | Настройка пользователя | Короткая транзакция | G, личная версия |
| POST | `/api/unit-economics-1c/ozon/calculator/calculate` | Расчёт экономики сценария | OzonCalculatorRequest → OzonCalculatorValues-Output | Сессия, доступ к экономике и выбранным магазинам | Параметры запроса | Расчёт на запрос | F |
| POST | `/api/unit-economics-1c/ozon/calculator/roi` | Расчёт ROI | OzonCalculatorRoiRequest → OzonCalculatorRoiResult | Сессия, доступ к экономике и выбранным магазинам | Параметры запроса | Расчёт на запрос | F |
| POST | `/api/unit-economics-1c/ozon/calculator/target` | Расчёт цены по целевому ROI | OzonCalculatorTargetRequest → OzonCalculatorPriceResult | Сессия, доступ к экономике и выбранным магазинам | Параметры запроса | Расчёт на запрос | F |
| POST | `/api/unit-economics-1c/ozon/logistics/calculate` | Сценарий логистики | LogisticsScenario-Input → LogisticsCalculation | Сессия, доступ к экономике и выбранным магазинам | Действующие тарифы, вход пользователя | Расчёт на запрос | F |
| POST | `/api/unit-economics-1c/ozon/commission/calculate` | Расчёт комиссии | OzonCommissionRequest → OzonCommissionCalculation | Сессия, доступ к экономике и выбранным магазинам | Тарифы, категория и вход пользователя | Расчёт на запрос | F |
| POST | `/api/unit-economics-1c/ozon/prices/calculate` | Расчёт цен | OzonPriceCalculationRequest → OzonPriceCalculation-Output | Сессия, доступ к экономике и выбранным магазинам | Пользовательские цены и коэффициенты | Расчёт на запрос | F |
| POST | `/api/unit-economics-1c/ozon/promotions/calculate` | Расчёт сценария акции | OzonPromotionCalculationRequest → OzonPromotionCalculation | Сессия, доступ к экономике и выбранным магазинам | Параметры действия и вход пользователя | Расчёт на запрос | F |
| POST | `/api/unit-economics-1c/ozon/promotions/table` | Таблица сценариев акций | OzonPromotionTableRequest → OzonPromotionTableRow[] | Сессия, доступ к экономике и выбранным магазинам | Вход пользователя и ставки | Расчёт на запрос | F |
| GET | `/api/unit-economics-1c/ozon/prices` | Журнал операций изменения цен | OzonPriceChangeHistory | Сессия, доступ к экономике и выбранным магазинам | Записи операций и магазины | Прямой диапазон | D, актуальный статус операции |
| POST | `/api/unit-economics-1c/ozon/prices/preview` | Подготовка операции изменения цены | OzonPriceChangeRequest → OzonPriceChangeView | Сессия, доступ к экономике и выбранным магазинам | Seller API, цены, акции, регистрация операции | Сетевой с записью | G, новый снимок статуса |
| POST | `/api/unit-economics-1c/ozon/prices/{operation_id}/confirm` | Подтверждение записи цены | OzonPriceChangeConfirm → OzonPriceChangeView | Сессия, доступ к экономике и выбранным магазинам | Операция, Seller API, цены и акции | Сетевой с записью | G, точечная инвалидация |
| POST | `/api/unit-economics-1c/ozon/prices/{operation_id}/check` | Проверка применения цены | OzonPriceChangeView | Сессия, доступ к экономике и выбранным магазинам | Seller API и состояние отдельной операции | Сетевой с записью | G |
| POST | `/api/unit-economics-1c/ozon/reports/target-price.xlsx` | Выгрузка выбранных целей | OzonTargetExport → XLSX | Сессия, доступ к экономике и выбранным магазинам | Расчёт по переданному набору, ZIP XLSX | Тяжёлый / бинарный | H, ограниченный поток OpenPyXL |
| GET | `/sales/unit-economics-1c/ozon/reports/unit-profit.xlsx` | Выгрузка всех строк Unit Profit | XLSX | Сессия, доступ к экономике и выбранным магазинам | Unit Profit в режиме export, OpenPyXL | Тяжёлый / бинарный | H, готовое тело GET непригодно для экспорта |
| GET | `/api/analytics/ozon/settings/{store}` | Настройки прогноза | OzonAnalyticsForecastSettings | Сессия, права Ozon и магазины пользователя | Запись кабинета | Короткий | D |
| PUT | `/api/analytics/ozon/settings/{store}` | Установка прогноза | OzonAnalyticsForecastSettings → OzonAnalyticsForecastSettings | Сессия, права Ozon и магазины пользователя | Запись кабинета | Короткий | G |
| GET | `/api/analytics/ozon/analyzer` | Анализ недели | OzonAnalyticsAnalyzer | Сессия, права Ozon и магазины пользователя | Факты заказов, воронка, кабинет, заметки | Тяжёлый | C, прямой тяжёлый отчёт |
| GET | `/api/analytics/ozon/ephemerides` | Эфемериды | OzonAnalyticsEphemerides | Сессия, права Ozon и магазины пользователя | Недельное покрытие, остатки и комментарии | Тяжёлый | C, прямой независимый блок |
| GET | `/api/analytics/ozon/sales-api` | Продажи | OzonAnalyticsSales | Сессия, права Ozon и магазины пользователя | Заказы, продажи, отмены и срезы по окну | Тяжёлый | C, прямой отчёт по окну |
| GET | `/api/analytics/ozon/ephemerides/comments` | История комментариев | OzonAnalyticsHistory | Сессия, права Ozon и магазины пользователя | Актуальные записи по магазину и периоду | Короткий | D |
| PUT | `/api/analytics/ozon/ephemerides/comments` | Запись комментария | OzonAnalyticsCommentChange → OzonAnalyticsCommentResponse | Сессия, права Ozon и магазины пользователя | Запись комментария и журнал ревизий | Короткий | G |
| GET | `/api/analytics/ozon/ephemerides/comments/revisions` | Ревизии комментария | OzonAnalyticsCommentRevisionsResponse | Сессия, права Ozon и магазины пользователя | Журнал ревизий | Короткий | D |
| POST | `/api/analytics/ozon/analyzer/notes` | Заметка к анализу | OzonAnalyticsNoteCreate → OzonAnalyticsNoteResponse | Сессия, права Ozon и магазины пользователя | Заметки магазина | Короткий | G |
| PUT | `/api/analytics/ozon/analyzer/notes/{note_id}` | Изменение заметки | OzonAnalyticsNoteUpdate → OzonAnalyticsNoteResponse | Сессия, права Ozon и магазины пользователя | Заметка магазина и версия | Короткий | G |
| GET | `/api/unit-economics-1c/product-comments/{marketplace}` | Список комментариев | ProductComments | Сессия, права Ozon и магазины пользователя | Записи товара, область marketplace | Короткое чтение или запись | D |
| PUT | `/api/unit-economics-1c/product-comments/{marketplace}` | Обновление комментария | ProductComment → ProductComment | Сессия, права Ozon и магазины пользователя | Записи товара, область marketplace | Короткое чтение или запись | G |
| POST | `/api/unit-economics-1c/product-comments/{marketplace}/import` | Импорт комментариев | ProductCommentImport → ImportedProductComments | Сессия, права Ozon и магазины пользователя | Записи товара, область marketplace | Короткое чтение или запись | G |
| GET | `/api/agent/v1/inbound-supplies` | Поставки агента | ReportResponse | Bearer/сессия агента и область магазинов | Снимки и их метаданные | По типу отчёта, независимый вызов | B, общие снимки |
| GET | `/api/agent/v1/ozon-buyout` | Выкупы агента | ReportResponse | Bearer/сессия агента и область магазинов | Снимки выкупа и покрытие | По типу отчёта, независимый вызов | C/D, прямой отчёт и допуск по стоимости |
| GET | `/api/agent/v1/ozon-logistics` | Логистика агента | ReportResponse | Bearer/сессия агента и область магазинов | Дневные наблюдения и наличие | По типу отчёта, независимый вызов | C/D, прямой отчёт и допуск по стоимости |
| GET | `/api/agent/v1/ozon-storage` | Хранение агента | ReportResponse | Bearer/сессия агента и область магазинов | Дневные отчёты и состояния | По типу отчёта, независимый вызов | C/D, прямой отчёт и допуск по стоимости |
| GET | `/api/agent/v1/ozon-advertising-breakdown` | Реклама агента | ReportResponse | Bearer/сессия агента и область магазинов | Источники и факты кампаний | По типу отчёта, независимый вызов | C/D, прямой отчёт и допуск по стоимости |
| GET | `/api/agent/v1/ozon-commissions` | Комиссии агента | ReportResponse | Bearer/сессия агента и область магазинов | Тарифы и наблюдения | По типу отчёта, независимый вызов | C/D, прямой отчёт и допуск по стоимости |
| GET | `/api/agent/v1/ozon-profit-details` | Прибыль агента | ReportResponse | Bearer/сессия агента и область магазинов | Финансовые дневные результаты | По типу отчёта, независимый вызов | C/D, прямой отчёт и допуск по стоимости |
| GET | `/api/agent/v1/ozon-analyzer` | Анализ агента | ReportResponse | Bearer/сессия агента и область магазинов | Заказы, воронка и заметки | По типу отчёта, независимый вызов | C/D, прямой отчёт и допуск по стоимости |
| GET | `/api/agent/v1/ozon-ephemerides` | Эфемериды агента | ReportResponse | Bearer/сессия агента и область магазинов | Недельные агрегаты | По типу отчёта, независимый вызов | C/D, прямой отчёт и допуск по стоимости |
| GET | `/api/agent/v1/ozon-sales` | Продажи агента | ReportResponse | Bearer/сессия агента и область магазинов | Сырые строки и агрегаты продажи | По типу отчёта, независимый вызов | C/D, прямой отчёт и допуск по стоимости |
| GET | `/api/agent/v1/ozon-analytics-comments` | Комментарии агента | ReportResponse | Bearer/сессия агента и область магазинов | Недельный журнал | По типу отчёта, независимый вызов | C/D, прямой отчёт и допуск по стоимости |

## Legacy HTML и совместные потребители

| GET | Поведение и область |
|---|---|
| /sales/unit-economics-1c/ozon | Страница экономики. При data=1 вызывает JSON-ветвь основного GET с той же авторизацией |
| /sales/unit-economics-1c/ozon/reports/unit-profit | HTML Unit Profit, данные запрашиваются через отдельный JSON API |
| /sales/unit-economics-1c/ozon/reports/target-price | HTML Target Price, данные запрашиваются через отдельный JSON API |
| /analytics/ozon/analyzer | HTML анализатора с теми же правами |
| /analytics/ozon/ephemerides | HTML эфемерид |
| /analytics/ozon/ephemerides/comments | Представление комментариев в том же интерфейсе |
| /analytics/ozon/sales-api | HTML продаж |
| /admin/integrations/ozon/cabinets | Переход администратора к настройкам доступов |

Склады и общий агентский MCP используют те же инфраструктурные чтения. Задачи синхронизации, выгрузки и импорт 1С являются писателями или внутренними потребителями из матрицы ревизий. Выгрузка XLSX и POST предпросмотра принимают явные параметры, поэтому запросы браузера не требуют предварительно прогревать GET.

## Независимость блоков

1. Список можно получать первым запросом с выбранным периодом. Карточка нужна при выборе товара.
2. Карточка, Warehouses, History и Target Price принимают идентификаторы магазина и артикула. История не читает пользовательские настройки графика, которые отдельно определяют отображение.
3. Справочник тарифов загружается независимо. Категория, Related и акции имеют отдельные сетевые ошибки. Ошибка Seller API при категории Unit Profit отражается в его признаке частичных данных.
4. Unit Profit и аналитика используют отдельные запросы и параметры. Их допуск ограничивает фактические сборки независимо от показа других блоков.
5. Перед записью параметра или подтверждением цены клиенту нужна соответствующая версия настроек или идентификатор операции. Повторный GET после коммита работает через прежний контракт.

Файлы страниц и вызывающие запросы сохранены. Эта карта определяет входные зависимости для этапа 19.
