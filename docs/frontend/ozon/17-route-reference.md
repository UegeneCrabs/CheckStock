# Методы, параметры и ответы

Организационная карта — [действующие страницы](03-pages-and-api-map.md). Ниже все операции выделенной спецификации. Колонка OpenAPI отражает только декларируемые коды. Фактические статусы middleware и бизнес-ошибки даны в [справочнике](13-errors-and-freshness.md) и [HTTP-проверках](examples/README.md).

| Метод и URL | Группа | Раздел | Тело | Успех по OpenAPI | Коды OpenAPI | Актуальность |
|---|---|---|---|---|---|---|
| [`GET /login`](#login-form-login-get) | Авторизация и оболочка | [Авторизация](02-auth-and-access.md) | — | `string` (text/html) | 200 | Прямой ответ или собственный режим операции |
| [`POST /login`](#login-submit-login-post) | Авторизация и оболочка | [Авторизация](02-auth-and-access.md) | [Credentials](11-dto-field-dictionary.md#credentials) (application/x-www-form-urlencoded) | `string` (text/html) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /logout`](#logout-logout-get) | Авторизация и оболочка | [Авторизация](02-auth-and-access.md) | — | `JSON` (application/json) | 200 | Прямой ответ или собственный режим операции |
| [`POST /api/auth/login`](#login-api-auth-login-post) | Авторизация и оболочка | [Авторизация](02-auth-and-access.md) | [Credentials](11-dto-field-dictionary.md#credentials) (application/json) | [UiSession](11-dto-field-dictionary.md#uisession) (application/json) | 200, 404, 401, 403, 422 | Прямой ответ или собственный режим операции |
| [`GET /api/auth/session`](#session-api-auth-session-get) | Авторизация и оболочка | [Авторизация](02-auth-and-access.md) | — | [UiSession](11-dto-field-dictionary.md#uisession) (application/json) | 200, 404, 401 | Прямой ответ или собственный режим операции |
| [`POST /api/auth/logout`](#logout-api-auth-logout-post) | Авторизация и оболочка | [Авторизация](02-auth-and-access.md) | — | — | 204, 404, 403 | Прямой ответ или собственный режим операции |
| [`GET /api/unit-economics-1c/product-comments/{marketplace}`](#load-comments-api-unit-economics-1c-product-comments--marketplace--get) | Аналитика и комментарии | [Аналитика](10-analytics-and-exports.md) | — | [ProductComments](11-dto-field-dictionary.md#productcomments) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`PUT /api/unit-economics-1c/product-comments/{marketplace}`](#save-comment-api-unit-economics-1c-product-comments--marketplace--put) | Аналитика и комментарии | [Аналитика](10-analytics-and-exports.md) | [ProductComment](11-dto-field-dictionary.md#productcomment) (application/json) | [ProductComment](11-dto-field-dictionary.md#productcomment) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`POST /api/unit-economics-1c/product-comments/{marketplace}/import`](#import-comments-api-unit-economics-1c-product-comments--marketplace--import-post) | Аналитика и комментарии | [Аналитика](10-analytics-and-exports.md) | [ProductCommentImport](11-dto-field-dictionary.md#productcommentimport) (application/json) | [ImportedProductComments](11-dto-field-dictionary.md#importedproductcomments) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`POST /api/unit-economics-1c/ozon/calculator/calculate`](#calculator-scenario-api-unit-economics-1c-ozon-calculator-calculate-post) | Предпросмотр и расчёты | [Калькуляторы и справочники](08-calculators-and-promotions.md) | [OzonCalculatorRequest](11-dto-field-dictionary.md#ozoncalculatorrequest) (application/json) | [OzonCalculatorValues-Output](11-dto-field-dictionary.md#ozoncalculatorvalues-output) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`POST /api/unit-economics-1c/ozon/calculator/roi`](#calculator-roi-api-unit-economics-1c-ozon-calculator-roi-post) | Предпросмотр и расчёты | [Калькуляторы и справочники](08-calculators-and-promotions.md) | [OzonCalculatorRoiRequest](11-dto-field-dictionary.md#ozoncalculatorroirequest) (application/json) | [OzonCalculatorRoiResult](11-dto-field-dictionary.md#ozoncalculatorroiresult) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`POST /api/unit-economics-1c/ozon/calculator/target`](#calculator-target-api-unit-economics-1c-ozon-calculator-target-post) | Предпросмотр и расчёты | [Калькуляторы и справочники](08-calculators-and-promotions.md) | [OzonCalculatorTargetRequest](11-dto-field-dictionary.md#ozoncalculatortargetrequest) (application/json) | [OzonCalculatorPriceResult](11-dto-field-dictionary.md#ozoncalculatorpriceresult) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /api/unit-economics-1c/ozon/tariffs`](#tariffs-api-unit-economics-1c-ozon-tariffs-get) | Экраны экономики | [Настройки](07-settings-and-tariffs.md) | — | [OzonTariffCatalog](11-dto-field-dictionary.md#ozontariffcatalog) (application/json) | 200 | Представление из тарифов процесса |
| [`GET /api/unit-economics-1c/ozon/category`](#category-api-unit-economics-1c-ozon-category-get) | Каталог и Seller API | [Калькуляторы и справочники](08-calculators-and-promotions.md) | — | [OzonCategorySelection](11-dto-field-dictionary.md#ozoncategoryselection) (application/json) | 200, 422 | Справочные данные 3600 с |
| [`GET /api/unit-economics-1c/ozon/cabinets`](#cabinets-api-unit-economics-1c-ozon-cabinets-get) | Экраны экономики | [Настройки](07-settings-and-tariffs.md) | — | [OzonCabinets](11-dto-field-dictionary.md#ozoncabinets) (application/json) | 200 | Прямой ответ или собственный режим операции |
| [`GET /api/unit-economics-1c/ozon/related`](#related-products-api-unit-economics-1c-ozon-related-get) | Каталог и Seller API | [Калькуляторы и справочники](08-calculators-and-promotions.md) | — | [OzonRelatedProducts](11-dto-field-dictionary.md#ozonrelatedproducts) (application/json) | 200, 422 | Справочные данные 3600 с |
| [`GET /api/unit-economics-1c/ozon/warehouses`](#product-warehouses-api-unit-economics-1c-ozon-warehouses-get) | Экраны экономики | [Склады и история](05-warehouses-and-history.md) | — | [OzonWarehouses](11-dto-field-dictionary.md#ozonwarehouses) (application/json) | 200, 422 | 60 с |
| [`GET /api/unit-economics-1c/ozon/history/settings`](#history-settings-api-unit-economics-1c-ozon-history-settings-get) | Экраны экономики | [Склады и история](05-warehouses-and-history.md) | — | [OzonChartSettings](11-dto-field-dictionary.md#ozonchartsettings) / `null` (application/json) | 200 | Прямой ответ или собственный режим операции |
| [`PUT /api/unit-economics-1c/ozon/history/settings`](#save-history-settings-api-unit-economics-1c-ozon-history-settings-put) | Запись настроек и целей | [Склады и история](05-warehouses-and-history.md) | [OzonChartSettings](11-dto-field-dictionary.md#ozonchartsettings) (application/json) | [OzonChartSettings](11-dto-field-dictionary.md#ozonchartsettings) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /api/unit-economics-1c/ozon/history`](#product-history-api-unit-economics-1c-ozon-history-get) | Экраны экономики | [Склады и история](05-warehouses-and-history.md) | — | [OzonHistory](11-dto-field-dictionary.md#ozonhistory) (application/json) | 200, 422 | 90 с для History |
| [`GET /api/unit-economics-1c/ozon/promotions`](#product-promotions-api-unit-economics-1c-ozon-promotions-get) | Каталог и Seller API | [Калькуляторы и справочники](08-calculators-and-promotions.md) | — | [OzonPromotions](11-dto-field-dictionary.md#ozonpromotions) (application/json) | 200, 422 | 300 с, только полный ответ |
| [`POST /api/unit-economics-1c/ozon/promotions/calculate`](#promotion-scenario-api-unit-economics-1c-ozon-promotions-calculate-post) | Предпросмотр и расчёты | [Калькуляторы и справочники](08-calculators-and-promotions.md) | [OzonPromotionCalculationRequest](11-dto-field-dictionary.md#ozonpromotioncalculationrequest) (application/json) | [OzonPromotionCalculation](11-dto-field-dictionary.md#ozonpromotioncalculation) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`POST /api/unit-economics-1c/ozon/promotions/table`](#promotion-table-api-unit-economics-1c-ozon-promotions-table-post) | Предпросмотр и расчёты | [Калькуляторы и справочники](08-calculators-and-promotions.md) | [OzonPromotionTableRequest](11-dto-field-dictionary.md#ozonpromotiontablerequest) (application/json) | массив [OzonPromotionTableRow](11-dto-field-dictionary.md#ozonpromotiontablerow) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /api/unit-economics-1c/ozon/promotions/settings`](#promotion-settings-api-unit-economics-1c-ozon-promotions-settings-get) | Каталог и Seller API | [Калькуляторы и справочники](08-calculators-and-promotions.md) | — | [OzonBoostRecord](11-dto-field-dictionary.md#ozonboostrecord) (application/json) | 200 | Прямой ответ или собственный режим операции |
| [`PUT /api/unit-economics-1c/ozon/promotions/settings`](#save-promotion-settings-api-unit-economics-1c-ozon-promotions-settings-put) | Запись настроек и целей | [Калькуляторы и справочники](08-calculators-and-promotions.md) | [OzonBoostUpdate](11-dto-field-dictionary.md#ozonboostupdate) (application/json) | [OzonBoostRecord](11-dto-field-dictionary.md#ozonboostrecord) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /api/unit-economics-1c/ozon/cabinets/{store}`](#cabinet-api-unit-economics-1c-ozon-cabinets--store--get) | Экраны экономики | [Настройки](07-settings-and-tariffs.md) | — | [OzonCabinetRecord](11-dto-field-dictionary.md#ozoncabinetrecord) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`PUT /api/unit-economics-1c/ozon/cabinets/{store}`](#save-cabinet-api-unit-economics-1c-ozon-cabinets--store--put) | Запись настроек и целей | [Настройки](07-settings-and-tariffs.md) | [OzonCabinetUpdate](11-dto-field-dictionary.md#ozoncabinetupdate) (application/json) | [OzonCabinetRecord](11-dto-field-dictionary.md#ozoncabinetrecord) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`POST /api/unit-economics-1c/ozon/logistics/calculate`](#logistics-calculation-api-unit-economics-1c-ozon-logistics-calculate-post) | Предпросмотр и расчёты | [Калькуляторы и справочники](08-calculators-and-promotions.md) | [LogisticsScenario-Input](11-dto-field-dictionary.md#logisticsscenario-input) (application/json) | [LogisticsCalculation](11-dto-field-dictionary.md#logisticscalculation) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /api/unit-economics-1c/ozon/logistics/tariffs`](#logistics-tariffs-api-unit-economics-1c-ozon-logistics-tariffs-get) | Экраны экономики | [Настройки](07-settings-and-tariffs.md) | — | [LogisticsTariffOptions](11-dto-field-dictionary.md#logisticstariffoptions) (application/json) | 200 | Представление из тарифов процесса |
| [`GET /api/unit-economics-1c/ozon/products`](#product-list-api-unit-economics-1c-ozon-products-get) | Экраны экономики | [Список и карточка](04-products-and-detail.md) | — | [OzonProductList](11-dto-field-dictionary.md#ozonproductlist) (application/json) | 200, 422 | 120 с |
| [`GET /api/unit-economics-1c/ozon`](#products-api-unit-economics-1c-ozon-get) | Экраны экономики | [Список и карточка](04-products-and-detail.md) | — | [OzonProducts](11-dto-field-dictionary.md#ozonproducts) / [OzonProductDetail](11-dto-field-dictionary.md#ozonproductdetail) (application/json) | 200, 422 | Параметры 120 с, карточка 120/10 с, стандарт 1800/3600 с |
| [`GET /sales/unit-economics-1c/ozon`](#page-sales-unit-economics-1c-ozon-get) | Legacy HTML | [Список и карточка](04-products-and-detail.md) | — | `JSON` (application/json) | 200 | Прямой ответ или собственный режим операции |
| [`POST /api/unit-economics-1c/ozon/prices/calculate`](#calculate-prices-api-unit-economics-1c-ozon-prices-calculate-post) | Предпросмотр и расчёты | [Калькуляторы и справочники](08-calculators-and-promotions.md) | [OzonPriceCalculationRequest](11-dto-field-dictionary.md#ozonpricecalculationrequest) (application/json) | [OzonPriceCalculation-Output](11-dto-field-dictionary.md#ozonpricecalculation-output) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`POST /api/unit-economics-1c/ozon/commission/calculate`](#calculate-commission-api-unit-economics-1c-ozon-commission-calculate-post) | Предпросмотр и расчёты | [Калькуляторы и справочники](08-calculators-and-promotions.md) | [OzonCommissionRequest](11-dto-field-dictionary.md#ozoncommissionrequest) (application/json) | [OzonCommissionCalculation](11-dto-field-dictionary.md#ozoncommissioncalculation) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`POST /api/unit-economics-1c/ozon/prices/preview`](#preview-api-unit-economics-1c-ozon-prices-preview-post) | Операции цены | [Цена](09-price-change-workflow.md) | [OzonPriceChangeRequest](11-dto-field-dictionary.md#ozonpricechangerequest) (application/json) | [OzonPriceChangeView](11-dto-field-dictionary.md#ozonpricechangeview) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /api/unit-economics-1c/ozon/prices`](#history-api-unit-economics-1c-ozon-prices-get) | Операции цены | [Цена](09-price-change-workflow.md) | — | [OzonPriceChangeHistory](11-dto-field-dictionary.md#ozonpricechangehistory) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`POST /api/unit-economics-1c/ozon/prices/{operation_id}/confirm`](#confirm-api-unit-economics-1c-ozon-prices--operation-id--confirm-post) | Операции цены | [Цена](09-price-change-workflow.md) | [OzonPriceChangeConfirm](11-dto-field-dictionary.md#ozonpricechangeconfirm) (application/json) | [OzonPriceChangeView](11-dto-field-dictionary.md#ozonpricechangeview) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`POST /api/unit-economics-1c/ozon/prices/{operation_id}/check`](#check-api-unit-economics-1c-ozon-prices--operation-id--check-post) | Операции цены | [Цена](09-price-change-workflow.md) | — | [OzonPriceChangeView](11-dto-field-dictionary.md#ozonpricechangeview) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /api/analytics/ozon/settings/{store}`](#forecast-settings-api-analytics-ozon-settings--store--get) | Аналитика и комментарии | [Аналитика](10-analytics-and-exports.md) | — | [OzonAnalyticsForecastSettings](11-dto-field-dictionary.md#ozonanalyticsforecastsettings) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`PUT /api/analytics/ozon/settings/{store}`](#save-forecast-api-analytics-ozon-settings--store--put) | Аналитика и комментарии | [Аналитика](10-analytics-and-exports.md) | [OzonAnalyticsForecastSettings](11-dto-field-dictionary.md#ozonanalyticsforecastsettings) (application/json) | [OzonAnalyticsForecastSettings](11-dto-field-dictionary.md#ozonanalyticsforecastsettings) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /analytics/ozon/analyzer`](#analyzer-page-analytics-ozon-analyzer-get) | Legacy HTML | [Аналитика](10-analytics-and-exports.md) | — | `string` (text/html) | 200 | Текущий прямой расчёт |
| [`GET /analytics/ozon/ephemerides/comments`](#ephemerides-page-analytics-ozon-ephemerides-comments-get) | Legacy HTML | [Аналитика](10-analytics-and-exports.md) | — | `string` (text/html) | 200 | Прямой ответ или собственный режим операции |
| [`GET /analytics/ozon/ephemerides`](#ephemerides-page-analytics-ozon-ephemerides-get) | Legacy HTML | [Аналитика](10-analytics-and-exports.md) | — | `string` (text/html) | 200 | Прямой ответ или собственный режим операции |
| [`GET /analytics/ozon/sales-api`](#sales-page-analytics-ozon-sales-api-get) | Legacy HTML | [Аналитика](10-analytics-and-exports.md) | — | `string` (text/html) | 200 | Прямой ответ или собственный режим операции |
| [`GET /api/analytics/ozon/analyzer`](#analyzer-api-analytics-ozon-analyzer-get) | Аналитика и комментарии | [Аналитика](10-analytics-and-exports.md) | — | [OzonAnalyticsAnalyzer](11-dto-field-dictionary.md#ozonanalyticsanalyzer) (application/json) | 200, 422 | Текущий прямой расчёт |
| [`GET /api/analytics/ozon/ephemerides`](#ephemerides-api-analytics-ozon-ephemerides-get) | Аналитика и комментарии | [Аналитика](10-analytics-and-exports.md) | — | [OzonAnalyticsEphemerides](11-dto-field-dictionary.md#ozonanalyticsephemerides) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /api/analytics/ozon/ephemerides/comments`](#comment-history-api-analytics-ozon-ephemerides-comments-get) | Аналитика и комментарии | [Аналитика](10-analytics-and-exports.md) | — | [OzonAnalyticsHistory](11-dto-field-dictionary.md#ozonanalyticshistory) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`PUT /api/analytics/ozon/ephemerides/comments`](#save-comment-api-analytics-ozon-ephemerides-comments-put) | Аналитика и комментарии | [Аналитика](10-analytics-and-exports.md) | [OzonAnalyticsCommentChange](11-dto-field-dictionary.md#ozonanalyticscommentchange) (application/json) | [OzonAnalyticsCommentResponse](11-dto-field-dictionary.md#ozonanalyticscommentresponse) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /api/analytics/ozon/sales-api`](#sales-api-analytics-ozon-sales-api-get) | Аналитика и комментарии | [Аналитика](10-analytics-and-exports.md) | — | [OzonAnalyticsSales](11-dto-field-dictionary.md#ozonanalyticssales) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`POST /api/analytics/ozon/analyzer/notes`](#add-note-api-analytics-ozon-analyzer-notes-post) | Аналитика и комментарии | [Аналитика](10-analytics-and-exports.md) | [OzonAnalyticsNoteCreate](11-dto-field-dictionary.md#ozonanalyticsnotecreate) (application/json) | [OzonAnalyticsNoteResponse](11-dto-field-dictionary.md#ozonanalyticsnoteresponse) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`PUT /api/analytics/ozon/analyzer/notes/{note_id}`](#edit-note-api-analytics-ozon-analyzer-notes--note-id--put) | Аналитика и комментарии | [Аналитика](10-analytics-and-exports.md) | [OzonAnalyticsNoteUpdate](11-dto-field-dictionary.md#ozonanalyticsnoteupdate) (application/json) | [OzonAnalyticsNoteResponse](11-dto-field-dictionary.md#ozonanalyticsnoteresponse) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /api/analytics/ozon/ephemerides/comments/revisions`](#comment-revisions-api-analytics-ozon-ephemerides-comments-revisions-get) | Аналитика и комментарии | [Аналитика](10-analytics-and-exports.md) | — | [OzonAnalyticsCommentRevisionsResponse](11-dto-field-dictionary.md#ozonanalyticscommentrevisionsresponse) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /sales/unit-economics-1c/ozon/reports/unit-profit`](#profit-page-sales-unit-economics-1c-ozon-reports-unit-profit-get) | Legacy HTML | [Финансы](06-target-price-and-unit-profit.md) | — | `string` (text/html) | 200 | Прямой ответ или собственный режим операции |
| [`GET /sales/unit-economics-1c/ozon/reports/target-price`](#target-page-sales-unit-economics-1c-ozon-reports-target-price-get) | Legacy HTML | [Финансы](06-target-price-and-unit-profit.md) | — | `string` (text/html) | 200 | Прямой ответ или собственный режим операции |
| [`GET /api/unit-economics-1c/ozon/reports/unit-profit`](#profit-data-api-unit-economics-1c-ozon-reports-unit-profit-get) | Экраны экономики | [Финансы](06-target-price-and-unit-profit.md) | — | [OzonProfitReport](11-dto-field-dictionary.md#ozonprofitreport) (application/json) | 200, 422 | 60 с при полном результате |
| [`GET /api/unit-economics-1c/ozon/reports/unit-profit/filters`](#profit-filters-api-unit-economics-1c-ozon-reports-unit-profit-filters-get) | Экраны экономики | [Финансы](06-target-price-and-unit-profit.md) | — | [OzonFilterResult](11-dto-field-dictionary.md#ozonfilterresult) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /sales/unit-economics-1c/ozon/reports/unit-profit.xlsx`](#profit-export-sales-unit-economics-1c-ozon-reports-unit-profit-xlsx-get) | Бинарный экспорт | [Отчёты и экспорт](10-analytics-and-exports.md) | — | `JSON` (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /api/unit-economics-1c/ozon/reports/target-price`](#target-data-api-unit-economics-1c-ozon-reports-target-price-get) | Экраны экономики | [Финансы](06-target-price-and-unit-profit.md) | — | [OzonTargetReport](11-dto-field-dictionary.md#ozontargetreport) (application/json) | 200, 422 | 120 с |
| [`POST /api/unit-economics-1c/ozon/reports/target-price/{store}/preview`](#target-preview-api-unit-economics-1c-ozon-reports-target-price--store--preview-post) | Предпросмотр и расчёты | [Финансы](06-target-price-and-unit-profit.md) | [OzonTargetPreview](11-dto-field-dictionary.md#ozontargetpreview) (application/json) | [OzonTargetReport](11-dto-field-dictionary.md#ozontargetreport) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`PUT /api/unit-economics-1c/ozon/reports/target-price/{store}/targets`](#target-save-api-unit-economics-1c-ozon-reports-target-price--store--targets-put) | Запись настроек и целей | [Финансы](06-target-price-and-unit-profit.md) | [OzonTargetChange](11-dto-field-dictionary.md#ozontargetchange) (application/json) | [OzonTargetRecord](11-dto-field-dictionary.md#ozontargetrecord) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`DELETE /api/unit-economics-1c/ozon/reports/target-price/{store}/targets`](#target-reset-api-unit-economics-1c-ozon-reports-target-price--store--targets-delete) | Запись настроек и целей | [Финансы](06-target-price-and-unit-profit.md) | — | [OzonTargetRecord](11-dto-field-dictionary.md#ozontargetrecord) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /api/unit-economics-1c/ozon/reports/target-price/settings/{store}`](#goal-settings-api-unit-economics-1c-ozon-reports-target-price-settings--store--get) | Экраны экономики | [Финансы](06-target-price-and-unit-profit.md) | — | [OzonGoalSettings](11-dto-field-dictionary.md#ozongoalsettings) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`PUT /api/unit-economics-1c/ozon/reports/target-price/settings/{store}`](#goal-save-api-unit-economics-1c-ozon-reports-target-price-settings--store--put) | Запись настроек и целей | [Финансы](06-target-price-and-unit-profit.md) | [OzonGoalSettingsChange](11-dto-field-dictionary.md#ozongoalsettingschange) (application/json) | [OzonGoalSettings](11-dto-field-dictionary.md#ozongoalsettings) (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`POST /api/unit-economics-1c/ozon/reports/target-price.xlsx`](#target-export-api-unit-economics-1c-ozon-reports-target-price-xlsx-post) | Бинарный экспорт | [Отчёты и экспорт](10-analytics-and-exports.md) | [OzonTargetExport](11-dto-field-dictionary.md#ozontargetexport) (application/json) | `JSON` (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /api/ui/context`](#context-api-ui-context-get) | Авторизация и оболочка | [Авторизация](02-auth-and-access.md) | — | [UiContext](11-dto-field-dictionary.md#uicontext) (application/json) | 200 | Прямой ответ или собственный режим операции |
| [`GET /api/ui/templates`](#templates-api-ui-templates-get) | Авторизация и оболочка | [Авторизация](02-auth-and-access.md) | — | словарь значений `string` (application/json) | 200, 422 | Прямой ответ или собственный режим операции |
| [`GET /admin/integrations/ozon/cabinets`](#ozon-cabinets-admin-integrations-ozon-cabinets-get) | Legacy HTML | [Настройки](07-settings-and-tariffs.md) | — | `string` (text/html) | 200 | Прямой ответ или собственный режим операции |

<a id="login-form-login-get"></a>
### GET /login

Доступ — Публичный маршрут формы или управление своей сессией. [Авторизация](02-auth-and-access.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | `string` (text/html) |

<a id="login-submit-login-post"></a>
### POST /login

Доступ — Публичный маршрут формы или управление своей сессией. [Авторизация](02-auth-and-access.md).

Параметры path/query в OpenAPI отсутствуют.

Тело — [Credentials](11-dto-field-dictionary.md#credentials) (application/x-www-form-urlencoded). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | `string` (text/html) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="logout-logout-get"></a>
### GET /logout

Доступ — Публичный маршрут формы или управление своей сессией. [Авторизация](02-auth-and-access.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | `JSON` (application/json) |

<a id="login-api-auth-login-post"></a>
### POST /api/auth/login

Доступ — канонический Host, точный Origin React и общая сессия. [Авторизация](02-auth-and-access.md).

Параметры path/query в OpenAPI отсутствуют.

Тело — [Credentials](11-dto-field-dictionary.md#credentials) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [UiSession](11-dto-field-dictionary.md#uisession) (application/json) |
| 404 | [UiSessionError](11-dto-field-dictionary.md#uisessionerror) (application/json) |
| 401 | [UiSessionError](11-dto-field-dictionary.md#uisessionerror) (application/json) |
| 403 | [UiSessionError](11-dto-field-dictionary.md#uisessionerror) (application/json) |
| 422 | [UiSessionError](11-dto-field-dictionary.md#uisessionerror) (application/json) |

<a id="session-api-auth-session-get"></a>
### GET /api/auth/session

Доступ — канонический Host и общая сессия. React читает ответ по точному Origin. [Авторизация](02-auth-and-access.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [UiSession](11-dto-field-dictionary.md#uisession) (application/json) |
| 404 | [UiSessionError](11-dto-field-dictionary.md#uisessionerror) (application/json) |
| 401 | [UiSessionError](11-dto-field-dictionary.md#uisessionerror) (application/json) |

<a id="logout-api-auth-logout-post"></a>
### POST /api/auth/logout

Доступ — канонический Host, точный Origin React и отзыв общей сессии. [Авторизация](02-auth-and-access.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 204 | — |
| 404 | [UiSessionError](11-dto-field-dictionary.md#uisessionerror) (application/json) |
| 403 | [UiSessionError](11-dto-field-dictionary.md#uisessionerror) (application/json) |

<a id="load-comments-api-unit-economics-1c-product-comments--marketplace--get"></a>
### GET /api/unit-economics-1c/product-comments/{marketplace}

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Аналитика](10-analytics-and-exports.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `marketplace` | path | да | [Marketplace](11-dto-field-dictionary.md#marketplace) | — | — |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [ProductComments](11-dto-field-dictionary.md#productcomments) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="save-comment-api-unit-economics-1c-product-comments--marketplace--put"></a>
### PUT /api/unit-economics-1c/product-comments/{marketplace}

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Аналитика](10-analytics-and-exports.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `marketplace` | path | да | [Marketplace](11-dto-field-dictionary.md#marketplace) | — | — |

Тело — [ProductComment](11-dto-field-dictionary.md#productcomment) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [ProductComment](11-dto-field-dictionary.md#productcomment) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="import-comments-api-unit-economics-1c-product-comments--marketplace--import-post"></a>
### POST /api/unit-economics-1c/product-comments/{marketplace}/import

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Аналитика](10-analytics-and-exports.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `marketplace` | path | да | [Marketplace](11-dto-field-dictionary.md#marketplace) | — | — |

Тело — [ProductCommentImport](11-dto-field-dictionary.md#productcommentimport) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [ImportedProductComments](11-dto-field-dictionary.md#importedproductcomments) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="calculator-scenario-api-unit-economics-1c-ozon-calculator-calculate-post"></a>
### POST /api/unit-economics-1c/ozon/calculator/calculate

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Калькуляторы и справочники](08-calculators-and-promotions.md).

Параметры path/query в OpenAPI отсутствуют.

Тело — [OzonCalculatorRequest](11-dto-field-dictionary.md#ozoncalculatorrequest) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonCalculatorValues-Output](11-dto-field-dictionary.md#ozoncalculatorvalues-output) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="calculator-roi-api-unit-economics-1c-ozon-calculator-roi-post"></a>
### POST /api/unit-economics-1c/ozon/calculator/roi

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Калькуляторы и справочники](08-calculators-and-promotions.md).

Параметры path/query в OpenAPI отсутствуют.

Тело — [OzonCalculatorRoiRequest](11-dto-field-dictionary.md#ozoncalculatorroirequest) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonCalculatorRoiResult](11-dto-field-dictionary.md#ozoncalculatorroiresult) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="calculator-target-api-unit-economics-1c-ozon-calculator-target-post"></a>
### POST /api/unit-economics-1c/ozon/calculator/target

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Калькуляторы и справочники](08-calculators-and-promotions.md).

Параметры path/query в OpenAPI отсутствуют.

Тело — [OzonCalculatorTargetRequest](11-dto-field-dictionary.md#ozoncalculatortargetrequest) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonCalculatorPriceResult](11-dto-field-dictionary.md#ozoncalculatorpriceresult) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="tariffs-api-unit-economics-1c-ozon-tariffs-get"></a>
### GET /api/unit-economics-1c/ozon/tariffs

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Настройки](07-settings-and-tariffs.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonTariffCatalog](11-dto-field-dictionary.md#ozontariffcatalog) (application/json) |

<a id="category-api-unit-economics-1c-ozon-category-get"></a>
### GET /api/unit-economics-1c/ozon/category

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Калькуляторы и справочники](08-calculators-and-promotions.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | query | да | `string` | — | длина ≥ 1 |
| `article` | query | да | `string` | — | длина ≥ 1 |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonCategorySelection](11-dto-field-dictionary.md#ozoncategoryselection) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="cabinets-api-unit-economics-1c-ozon-cabinets-get"></a>
### GET /api/unit-economics-1c/ozon/cabinets

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Настройки](07-settings-and-tariffs.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonCabinets](11-dto-field-dictionary.md#ozoncabinets) (application/json) |

<a id="related-products-api-unit-economics-1c-ozon-related-get"></a>
### GET /api/unit-economics-1c/ozon/related

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Калькуляторы и справочники](08-calculators-and-promotions.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | query | да | `string` | — | длина ≥ 1 |
| `article` | query | да | `string` | — | длина ≥ 1 |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonRelatedProducts](11-dto-field-dictionary.md#ozonrelatedproducts) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="product-warehouses-api-unit-economics-1c-ozon-warehouses-get"></a>
### GET /api/unit-economics-1c/ozon/warehouses

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Склады и история](05-warehouses-and-history.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | query | да | `string` | — | длина ≥ 1 |
| `article` | query | да | `string` | — | длина ≥ 1 |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonWarehouses](11-dto-field-dictionary.md#ozonwarehouses) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="history-settings-api-unit-economics-1c-ozon-history-settings-get"></a>
### GET /api/unit-economics-1c/ozon/history/settings

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Склады и история](05-warehouses-and-history.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonChartSettings](11-dto-field-dictionary.md#ozonchartsettings) / `null` (application/json) |

<a id="save-history-settings-api-unit-economics-1c-ozon-history-settings-put"></a>
### PUT /api/unit-economics-1c/ozon/history/settings

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Склады и история](05-warehouses-and-history.md).

Параметры path/query в OpenAPI отсутствуют.

Тело — [OzonChartSettings](11-dto-field-dictionary.md#ozonchartsettings) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonChartSettings](11-dto-field-dictionary.md#ozonchartsettings) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="product-history-api-unit-economics-1c-ozon-history-get"></a>
### GET /api/unit-economics-1c/ozon/history

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Склады и история](05-warehouses-and-history.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | query | да | `string` | — | длина ≥ 1 |
| `article` | query | да | `string` | — | длина ≥ 1 |
| `days` | query | нет | [OzonHistoryPeriod](11-dto-field-dictionary.md#ozonhistoryperiod) | `14` | — |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonHistory](11-dto-field-dictionary.md#ozonhistory) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="product-promotions-api-unit-economics-1c-ozon-promotions-get"></a>
### GET /api/unit-economics-1c/ozon/promotions

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Калькуляторы и справочники](08-calculators-and-promotions.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | query | да | `string` | — | длина ≥ 1 |
| `article` | query | да | `string` | — | длина ≥ 1 |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonPromotions](11-dto-field-dictionary.md#ozonpromotions) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="promotion-scenario-api-unit-economics-1c-ozon-promotions-calculate-post"></a>
### POST /api/unit-economics-1c/ozon/promotions/calculate

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Калькуляторы и справочники](08-calculators-and-promotions.md).

Параметры path/query в OpenAPI отсутствуют.

Тело — [OzonPromotionCalculationRequest](11-dto-field-dictionary.md#ozonpromotioncalculationrequest) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonPromotionCalculation](11-dto-field-dictionary.md#ozonpromotioncalculation) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="promotion-table-api-unit-economics-1c-ozon-promotions-table-post"></a>
### POST /api/unit-economics-1c/ozon/promotions/table

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Калькуляторы и справочники](08-calculators-and-promotions.md).

Параметры path/query в OpenAPI отсутствуют.

Тело — [OzonPromotionTableRequest](11-dto-field-dictionary.md#ozonpromotiontablerequest) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | массив [OzonPromotionTableRow](11-dto-field-dictionary.md#ozonpromotiontablerow) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="promotion-settings-api-unit-economics-1c-ozon-promotions-settings-get"></a>
### GET /api/unit-economics-1c/ozon/promotions/settings

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Калькуляторы и справочники](08-calculators-and-promotions.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonBoostRecord](11-dto-field-dictionary.md#ozonboostrecord) (application/json) |

<a id="save-promotion-settings-api-unit-economics-1c-ozon-promotions-settings-put"></a>
### PUT /api/unit-economics-1c/ozon/promotions/settings

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Калькуляторы и справочники](08-calculators-and-promotions.md).

Параметры path/query в OpenAPI отсутствуют.

Тело — [OzonBoostUpdate](11-dto-field-dictionary.md#ozonboostupdate) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonBoostRecord](11-dto-field-dictionary.md#ozonboostrecord) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="cabinet-api-unit-economics-1c-ozon-cabinets--store--get"></a>
### GET /api/unit-economics-1c/ozon/cabinets/{store}

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Настройки](07-settings-and-tariffs.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | path | да | `string` | — | — |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonCabinetRecord](11-dto-field-dictionary.md#ozoncabinetrecord) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="save-cabinet-api-unit-economics-1c-ozon-cabinets--store--put"></a>
### PUT /api/unit-economics-1c/ozon/cabinets/{store}

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Настройки](07-settings-and-tariffs.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | path | да | `string` | — | — |

Тело — [OzonCabinetUpdate](11-dto-field-dictionary.md#ozoncabinetupdate) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonCabinetRecord](11-dto-field-dictionary.md#ozoncabinetrecord) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="logistics-calculation-api-unit-economics-1c-ozon-logistics-calculate-post"></a>
### POST /api/unit-economics-1c/ozon/logistics/calculate

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Калькуляторы и справочники](08-calculators-and-promotions.md).

Параметры path/query в OpenAPI отсутствуют.

Тело — [LogisticsScenario-Input](11-dto-field-dictionary.md#logisticsscenario-input) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [LogisticsCalculation](11-dto-field-dictionary.md#logisticscalculation) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="logistics-tariffs-api-unit-economics-1c-ozon-logistics-tariffs-get"></a>
### GET /api/unit-economics-1c/ozon/logistics/tariffs

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Настройки](07-settings-and-tariffs.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [LogisticsTariffOptions](11-dto-field-dictionary.md#logisticstariffoptions) (application/json) |

<a id="product-list-api-unit-economics-1c-ozon-products-get"></a>
### GET /api/unit-economics-1c/ozon/products

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Список и карточка](04-products-and-detail.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `period_days` | query | нет | `integer` | `7` | ≥ 1, ≤ 366 |
| `date_from` | query | нет | `string (date)` / `null` | — | — |
| `date_to` | query | нет | `string (date)` / `null` | — | — |
| `store` | query | нет | `string` | `""` | — |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonProductList](11-dto-field-dictionary.md#ozonproductlist) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="products-api-unit-economics-1c-ozon-get"></a>
### GET /api/unit-economics-1c/ozon

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Список и карточка](04-products-and-detail.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `period_days` | query | нет | `integer` | `7` | ≥ 1, ≤ 366 |
| `date_from` | query | нет | `string (date)` / `null` | — | — |
| `date_to` | query | нет | `string (date)` / `null` | — | — |
| `store` | query | нет | `string` | `""` | — |
| `article` | query | нет | `string` | `""` | — |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonProducts](11-dto-field-dictionary.md#ozonproducts) / [OzonProductDetail](11-dto-field-dictionary.md#ozonproductdetail) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="page-sales-unit-economics-1c-ozon-get"></a>
### GET /sales/unit-economics-1c/ozon

Доступ — Действующая браузерная сессия на странице, вход публичный. [Список и карточка](04-products-and-detail.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | `JSON` (application/json) |

<a id="calculate-prices-api-unit-economics-1c-ozon-prices-calculate-post"></a>
### POST /api/unit-economics-1c/ozon/prices/calculate

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Калькуляторы и справочники](08-calculators-and-promotions.md).

Параметры path/query в OpenAPI отсутствуют.

Тело — [OzonPriceCalculationRequest](11-dto-field-dictionary.md#ozonpricecalculationrequest) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonPriceCalculation-Output](11-dto-field-dictionary.md#ozonpricecalculation-output) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="calculate-commission-api-unit-economics-1c-ozon-commission-calculate-post"></a>
### POST /api/unit-economics-1c/ozon/commission/calculate

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Калькуляторы и справочники](08-calculators-and-promotions.md).

Параметры path/query в OpenAPI отсутствуют.

Тело — [OzonCommissionRequest](11-dto-field-dictionary.md#ozoncommissionrequest) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonCommissionCalculation](11-dto-field-dictionary.md#ozoncommissioncalculation) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="preview-api-unit-economics-1c-ozon-prices-preview-post"></a>
### POST /api/unit-economics-1c/ozon/prices/preview

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Цена](09-price-change-workflow.md).

Параметры path/query в OpenAPI отсутствуют.

Тело — [OzonPriceChangeRequest](11-dto-field-dictionary.md#ozonpricechangerequest) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonPriceChangeView](11-dto-field-dictionary.md#ozonpricechangeview) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="history-api-unit-economics-1c-ozon-prices-get"></a>
### GET /api/unit-economics-1c/ozon/prices

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Цена](09-price-change-workflow.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | query | да | `string` | — | длина ≥ 1 |
| `article` | query | да | `string` | — | длина ≥ 1 |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonPriceChangeHistory](11-dto-field-dictionary.md#ozonpricechangehistory) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="confirm-api-unit-economics-1c-ozon-prices--operation-id--confirm-post"></a>
### POST /api/unit-economics-1c/ozon/prices/{operation_id}/confirm

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Цена](09-price-change-workflow.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `operation_id` | path | да | `string (uuid)` | — | — |
| `store` | query | да | `string` | — | — |

Тело — [OzonPriceChangeConfirm](11-dto-field-dictionary.md#ozonpricechangeconfirm) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonPriceChangeView](11-dto-field-dictionary.md#ozonpricechangeview) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="check-api-unit-economics-1c-ozon-prices--operation-id--check-post"></a>
### POST /api/unit-economics-1c/ozon/prices/{operation_id}/check

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Цена](09-price-change-workflow.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `operation_id` | path | да | `string (uuid)` | — | — |
| `store` | query | да | `string` | — | — |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonPriceChangeView](11-dto-field-dictionary.md#ozonpricechangeview) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="forecast-settings-api-analytics-ozon-settings--store--get"></a>
### GET /api/analytics/ozon/settings/{store}

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Аналитика](10-analytics-and-exports.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | path | да | `string` | — | — |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonAnalyticsForecastSettings](11-dto-field-dictionary.md#ozonanalyticsforecastsettings) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="save-forecast-api-analytics-ozon-settings--store--put"></a>
### PUT /api/analytics/ozon/settings/{store}

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Аналитика](10-analytics-and-exports.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | path | да | `string` | — | — |

Тело — [OzonAnalyticsForecastSettings](11-dto-field-dictionary.md#ozonanalyticsforecastsettings) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonAnalyticsForecastSettings](11-dto-field-dictionary.md#ozonanalyticsforecastsettings) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="analyzer-page-analytics-ozon-analyzer-get"></a>
### GET /analytics/ozon/analyzer

Доступ — Действующая браузерная сессия на странице, вход публичный. [Аналитика](10-analytics-and-exports.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | `string` (text/html) |

<a id="ephemerides-page-analytics-ozon-ephemerides-comments-get"></a>
### GET /analytics/ozon/ephemerides/comments

Доступ — Действующая браузерная сессия на странице, вход публичный. [Аналитика](10-analytics-and-exports.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | `string` (text/html) |

<a id="ephemerides-page-analytics-ozon-ephemerides-get"></a>
### GET /analytics/ozon/ephemerides

Доступ — Действующая браузерная сессия на странице, вход публичный. [Аналитика](10-analytics-and-exports.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | `string` (text/html) |

<a id="sales-page-analytics-ozon-sales-api-get"></a>
### GET /analytics/ozon/sales-api

Доступ — Действующая браузерная сессия на странице, вход публичный. [Аналитика](10-analytics-and-exports.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | `string` (text/html) |

<a id="analyzer-api-analytics-ozon-analyzer-get"></a>
### GET /api/analytics/ozon/analyzer

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Аналитика](10-analytics-and-exports.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `week` | query | нет | `string (date)` / `null` | — | — |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonAnalyticsAnalyzer](11-dto-field-dictionary.md#ozonanalyticsanalyzer) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="ephemerides-api-analytics-ozon-ephemerides-get"></a>
### GET /api/analytics/ozon/ephemerides

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Аналитика](10-analytics-and-exports.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `week` | query | нет | `string (date)` / `null` | — | — |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonAnalyticsEphemerides](11-dto-field-dictionary.md#ozonanalyticsephemerides) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="comment-history-api-analytics-ozon-ephemerides-comments-get"></a>
### GET /api/analytics/ozon/ephemerides/comments

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Аналитика](10-analytics-and-exports.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `week` | query | нет | `string (date)` / `null` | — | — |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonAnalyticsHistory](11-dto-field-dictionary.md#ozonanalyticshistory) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="save-comment-api-analytics-ozon-ephemerides-comments-put"></a>
### PUT /api/analytics/ozon/ephemerides/comments

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Аналитика](10-analytics-and-exports.md).

Параметры path/query в OpenAPI отсутствуют.

Тело — [OzonAnalyticsCommentChange](11-dto-field-dictionary.md#ozonanalyticscommentchange) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonAnalyticsCommentResponse](11-dto-field-dictionary.md#ozonanalyticscommentresponse) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="sales-api-analytics-ozon-sales-api-get"></a>
### GET /api/analytics/ozon/sales-api

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Аналитика](10-analytics-and-exports.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `date_from` | query | нет | `string (date)` / `null` | — | — |
| `date_to` | query | нет | `string (date)` / `null` | — | — |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonAnalyticsSales](11-dto-field-dictionary.md#ozonanalyticssales) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="add-note-api-analytics-ozon-analyzer-notes-post"></a>
### POST /api/analytics/ozon/analyzer/notes

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Аналитика](10-analytics-and-exports.md).

Параметры path/query в OpenAPI отсутствуют.

Тело — [OzonAnalyticsNoteCreate](11-dto-field-dictionary.md#ozonanalyticsnotecreate) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonAnalyticsNoteResponse](11-dto-field-dictionary.md#ozonanalyticsnoteresponse) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="edit-note-api-analytics-ozon-analyzer-notes--note-id--put"></a>
### PUT /api/analytics/ozon/analyzer/notes/{note_id}

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Аналитика](10-analytics-and-exports.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `note_id` | path | да | `integer` | — | > 0 |

Тело — [OzonAnalyticsNoteUpdate](11-dto-field-dictionary.md#ozonanalyticsnoteupdate) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonAnalyticsNoteResponse](11-dto-field-dictionary.md#ozonanalyticsnoteresponse) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="comment-revisions-api-analytics-ozon-ephemerides-comments-revisions-get"></a>
### GET /api/analytics/ozon/ephemerides/comments/revisions

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Аналитика](10-analytics-and-exports.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | query | да | `string` | — | длина ≥ 1, длина ≤ 100 |
| `article` | query | да | `string` | — | длина ≥ 1, длина ≤ 200 |
| `week` | query | да | `string (date)` | — | — |
| `kind` | query | да | [OzonAnalyticsCommentKind](11-dto-field-dictionary.md#ozonanalyticscommentkind) | — | — |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonAnalyticsCommentRevisionsResponse](11-dto-field-dictionary.md#ozonanalyticscommentrevisionsresponse) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="profit-page-sales-unit-economics-1c-ozon-reports-unit-profit-get"></a>
### GET /sales/unit-economics-1c/ozon/reports/unit-profit

Доступ — Действующая браузерная сессия на странице, вход публичный. [Финансы](06-target-price-and-unit-profit.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | `string` (text/html) |

<a id="target-page-sales-unit-economics-1c-ozon-reports-target-price-get"></a>
### GET /sales/unit-economics-1c/ozon/reports/target-price

Доступ — Действующая браузерная сессия на странице, вход публичный. [Финансы](06-target-price-and-unit-profit.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | `string` (text/html) |

<a id="profit-data-api-unit-economics-1c-ozon-reports-unit-profit-get"></a>
### GET /api/unit-economics-1c/ozon/reports/unit-profit

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Финансы](06-target-price-and-unit-profit.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `date_from` | query | нет | `string (date)` | — | — |
| `date_to` | query | нет | `string (date)` | — | — |
| `store` | query | нет | массив `string` | `[]` | — |
| `subject` | query | нет | массив `string` | `[]` | — |
| `manager` | query | нет | массив `string` | `[]` | — |
| `article` | query | нет | массив `string` | `[]` | — |
| `group_by` | query | нет | [OzonReportGroup](11-dto-field-dictionary.md#ozonreportgroup) | `"product"` | — |
| `daily_details` | query | нет | `boolean` | `false` | — |
| `page` | query | нет | `integer` | `1` | ≥ 1 |
| `page_size` | query | нет | `integer` | `50` | ≥ 1, ≤ 100 |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonProfitReport](11-dto-field-dictionary.md#ozonprofitreport) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="profit-filters-api-unit-economics-1c-ozon-reports-unit-profit-filters-get"></a>
### GET /api/unit-economics-1c/ozon/reports/unit-profit/filters

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Финансы](06-target-price-and-unit-profit.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `date_from` | query | нет | `string (date)` | — | — |
| `date_to` | query | нет | `string (date)` | — | — |
| `store` | query | нет | массив `string` | `[]` | — |
| `subject` | query | нет | массив `string` | `[]` | — |
| `manager` | query | нет | массив `string` | `[]` | — |
| `article` | query | нет | массив `string` | `[]` | — |
| `group_by` | query | нет | [OzonReportGroup](11-dto-field-dictionary.md#ozonreportgroup) | `"product"` | — |
| `daily_details` | query | нет | `boolean` | `false` | — |
| `page` | query | нет | `integer` | `1` | ≥ 1 |
| `page_size` | query | нет | `integer` | `50` | ≥ 1, ≤ 100 |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonFilterResult](11-dto-field-dictionary.md#ozonfilterresult) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="profit-export-sales-unit-economics-1c-ozon-reports-unit-profit-xlsx-get"></a>
### GET /sales/unit-economics-1c/ozon/reports/unit-profit.xlsx

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Отчёты и экспорт](10-analytics-and-exports.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `date_from` | query | нет | `string (date)` | — | — |
| `date_to` | query | нет | `string (date)` | — | — |
| `store` | query | нет | массив `string` | `[]` | — |
| `subject` | query | нет | массив `string` | `[]` | — |
| `manager` | query | нет | массив `string` | `[]` | — |
| `article` | query | нет | массив `string` | `[]` | — |
| `group_by` | query | нет | [OzonReportGroup](11-dto-field-dictionary.md#ozonreportgroup) | `"product"` | — |
| `daily_details` | query | нет | `boolean` | `false` | — |
| `page` | query | нет | `integer` | `1` | ≥ 1 |
| `page_size` | query | нет | `integer` | `50` | ≥ 1, ≤ 100 |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | `JSON` (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="target-data-api-unit-economics-1c-ozon-reports-target-price-get"></a>
### GET /api/unit-economics-1c/ozon/reports/target-price

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Финансы](06-target-price-and-unit-profit.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | query | нет | `string` | `""` | — |
| `article` | query | нет | `string` | `""` | — |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonTargetReport](11-dto-field-dictionary.md#ozontargetreport) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="target-preview-api-unit-economics-1c-ozon-reports-target-price--store--preview-post"></a>
### POST /api/unit-economics-1c/ozon/reports/target-price/{store}/preview

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Финансы](06-target-price-and-unit-profit.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | path | да | `string` | — | — |

Тело — [OzonTargetPreview](11-dto-field-dictionary.md#ozontargetpreview) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonTargetReport](11-dto-field-dictionary.md#ozontargetreport) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="target-save-api-unit-economics-1c-ozon-reports-target-price--store--targets-put"></a>
### PUT /api/unit-economics-1c/ozon/reports/target-price/{store}/targets

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Финансы](06-target-price-and-unit-profit.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | path | да | `string` | — | — |

Тело — [OzonTargetChange](11-dto-field-dictionary.md#ozontargetchange) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonTargetRecord](11-dto-field-dictionary.md#ozontargetrecord) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="target-reset-api-unit-economics-1c-ozon-reports-target-price--store--targets-delete"></a>
### DELETE /api/unit-economics-1c/ozon/reports/target-price/{store}/targets

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Финансы](06-target-price-and-unit-profit.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | path | да | `string` | — | — |
| `article` | query | да | `string` | — | длина ≥ 1 |
| `revision` | query | нет | `string` | `""` | — |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonTargetRecord](11-dto-field-dictionary.md#ozontargetrecord) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="goal-settings-api-unit-economics-1c-ozon-reports-target-price-settings--store--get"></a>
### GET /api/unit-economics-1c/ozon/reports/target-price/settings/{store}

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Финансы](06-target-price-and-unit-profit.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | path | да | `string` | — | — |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonGoalSettings](11-dto-field-dictionary.md#ozongoalsettings) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="goal-save-api-unit-economics-1c-ozon-reports-target-price-settings--store--put"></a>
### PUT /api/unit-economics-1c/ozon/reports/target-price/settings/{store}

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Финансы](06-target-price-and-unit-profit.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `store` | path | да | `string` | — | — |

Тело — [OzonGoalSettingsChange](11-dto-field-dictionary.md#ozongoalsettingschange) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [OzonGoalSettings](11-dto-field-dictionary.md#ozongoalsettings) (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="target-export-api-unit-economics-1c-ozon-reports-target-price-xlsx-post"></a>
### POST /api/unit-economics-1c/ozon/reports/target-price.xlsx

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Отчёты и экспорт](10-analytics-and-exports.md).

Параметры path/query в OpenAPI отсутствуют.

Тело — [OzonTargetExport](11-dto-field-dictionary.md#ozontargetexport) (application/json). Обязательно.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | `JSON` (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="context-api-ui-context-get"></a>
### GET /api/ui/context

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Авторизация](02-auth-and-access.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | [UiContext](11-dto-field-dictionary.md#uicontext) (application/json) |

<a id="templates-api-ui-templates-get"></a>
### GET /api/ui/templates

Доступ — Действующая сессия экономики; для Ozon API также preview и область запроса. [Авторизация](02-auth-and-access.md).

| Параметр | Откуда | Обяз. | Схема | По умолчанию | Валидация |
|---|---|---|---|---|---|
| `modules` | query | да | массив `string` | — | — |

| Код | Ответ по OpenAPI |
|---|---|
| 200 | словарь значений `string` (application/json) |
| 422 | [HTTPValidationError](11-dto-field-dictionary.md#httpvalidationerror) (application/json) |

<a id="ozon-cabinets-admin-integrations-ozon-cabinets-get"></a>
### GET /admin/integrations/ozon/cabinets

Доступ — Действующая браузерная сессия на странице, вход публичный. [Настройки](07-settings-and-tariffs.md).

Параметры path/query в OpenAPI отсутствуют.

| Код | Ответ по OpenAPI |
|---|---|
| 200 | `string` (text/html) |
