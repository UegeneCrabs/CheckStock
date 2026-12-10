# Словарь DTO текущего Ozon API

Сгенерировано из фактической схемы. `DTO.field` — путь от корня указанного DTO. Вложение читается по ссылке, например `OzonProductList.products[].article`. Запись через массив обозначена `[]`, значения словаря — `{ключ}`. Input и Output описывают разные схемы JSON там, где их развёл Pydantic.

«Обяз.» относится к наличию свойства в соответствующей схеме. FastAPI может сериализовать поле с умолчанием, даже если схема помечает его необязательным. Тире в колонке умолчания означает его отсутствие в OpenAPI. Динамические и межполевые ограничения приведены в профильных разделах. Для неизвестных значений сохраняйте `null`; шкалы и происхождение финансовых величин описаны отдельно. [Финансовая семантика](12-financial-semantics.md)

## Индекс моделей

[AdvertisingAllocation](#advertisingallocation) · [AdvertisingBreakdown](#advertisingbreakdown) · [AdvertisingCorrection](#advertisingcorrection) · [AdvertisingDailyExpense](#advertisingdailyexpense) · [AdvertisingDay](#advertisingday) · [AdvertisingKind](#advertisingkind) · [AdvertisingPeriod](#advertisingperiod) · [AdvertisingSource](#advertisingsource) · [AdvertisingSpendDay](#advertisingspendday) · [AdvertisingSpendSummary](#advertisingspendsummary) · [AdvertisingState](#advertisingstate) · [AdvertisingWindowAdjustment](#advertisingwindowadjustment) · [Credentials](#credentials) · [HTTPValidationError](#httpvalidationerror) · [ImportedProductComments](#importedproductcomments) · [InboundAvailability](#inboundavailability) · [LogisticsCalculation](#logisticscalculation) · [LogisticsCharge](#logisticscharge) · [LogisticsData](#logisticsdata) · [LogisticsInputs-Input](#logisticsinputs-input) · [LogisticsInputs-Output](#logisticsinputs-output) · [LogisticsPeriod](#logisticsperiod) · [LogisticsScenario-Input](#logisticsscenario-input) · [LogisticsScenario-Output](#logisticsscenario-output) · [LogisticsSnapshot](#logisticssnapshot) · [LogisticsTariffOptions](#logisticstariffoptions) · [LogisticsVolumeEstimate](#logisticsvolumeestimate) · [LogisticsVolumeScenario-Input](#logisticsvolumescenario-input) · [LogisticsVolumeScenario-Output](#logisticsvolumescenario-output) · [Marketplace](#marketplace) · [OrderScheme](#orderscheme) · [OzonAction](#ozonaction) · [OzonActionProduct-Input](#ozonactionproduct-input) · [OzonActionProduct-Output](#ozonactionproduct-output) · [OzonAdvertisingMetrics](#ozonadvertisingmetrics) · [OzonAnalyticsAnalyzer](#ozonanalyticsanalyzer) · [OzonAnalyticsComment](#ozonanalyticscomment) · [OzonAnalyticsCommentChange](#ozonanalyticscommentchange) · [OzonAnalyticsCommentKind](#ozonanalyticscommentkind) · [OzonAnalyticsCommentResponse](#ozonanalyticscommentresponse) · [OzonAnalyticsCommentRevision](#ozonanalyticscommentrevision) · [OzonAnalyticsCommentRevisionsResponse](#ozonanalyticscommentrevisionsresponse) · [OzonAnalyticsCoverage](#ozonanalyticscoverage) · [OzonAnalyticsEphemerides](#ozonanalyticsephemerides) · [OzonAnalyticsEphemeridesRow](#ozonanalyticsephemeridesrow) · [OzonAnalyticsForecastSettings](#ozonanalyticsforecastsettings) · [OzonAnalyticsHistory](#ozonanalyticshistory) · [OzonAnalyticsIssue](#ozonanalyticsissue) · [OzonAnalyticsMetricQuality](#ozonanalyticsmetricquality) · [OzonAnalyticsNote](#ozonanalyticsnote) · [OzonAnalyticsNoteCreate](#ozonanalyticsnotecreate) · [OzonAnalyticsNoteResponse](#ozonanalyticsnoteresponse) · [OzonAnalyticsNoteUpdate](#ozonanalyticsnoteupdate) · [OzonAnalyticsReason](#ozonanalyticsreason) · [OzonAnalyticsRow](#ozonanalyticsrow) · [OzonAnalyticsSales](#ozonanalyticssales) · [OzonAnalyticsSalesRow](#ozonanalyticssalesrow) · [OzonAnalyticsTurnover](#ozonanalyticsturnover) · [OzonAnalyticsWeekInfo](#ozonanalyticsweekinfo) · [OzonAnalyticsWeekMetrics](#ozonanalyticsweekmetrics) · [OzonAnalyticsWeights](#ozonanalyticsweights) · [OzonBoostRecord](#ozonboostrecord) · [OzonBoostSettings-Input](#ozonboostsettings-input) · [OzonBoostSettings-Output](#ozonboostsettings-output) · [OzonBoostUpdate](#ozonboostupdate) · [OzonBuyoutSettings](#ozonbuyoutsettings) · [OzonBuyoutState](#ozonbuyoutstate) · [OzonCabinetExpenses](#ozoncabinetexpenses) · [OzonCabinetForecast](#ozoncabinetforecast) · [OzonCabinetGoals](#ozoncabinetgoals) · [OzonCabinetRecord](#ozoncabinetrecord) · [OzonCabinetUpdate](#ozoncabinetupdate) · [OzonCabinetValues](#ozoncabinetvalues) · [OzonCabinetView](#ozoncabinetview) · [OzonCabinets](#ozoncabinets) · [OzonCalculatorAdvertisingWeek-Input](#ozoncalculatoradvertisingweek-input) · [OzonCalculatorAdvertisingWeek-Output](#ozoncalculatoradvertisingweek-output) · [OzonCalculatorCommissionMode](#ozoncalculatorcommissionmode) · [OzonCalculatorEdit](#ozoncalculatoredit) · [OzonCalculatorMetrics](#ozoncalculatormetrics) · [OzonCalculatorOtherExpense-Input](#ozoncalculatorotherexpense-input) · [OzonCalculatorOtherExpense-Output](#ozoncalculatorotherexpense-output) · [OzonCalculatorPriceResult](#ozoncalculatorpriceresult) · [OzonCalculatorRequest](#ozoncalculatorrequest) · [OzonCalculatorRoiRequest](#ozoncalculatorroirequest) · [OzonCalculatorRoiResult](#ozoncalculatorroiresult) · [OzonCalculatorTarget](#ozoncalculatortarget) · [OzonCalculatorTargetRequest](#ozoncalculatortargetrequest) · [OzonCalculatorValues-Input](#ozoncalculatorvalues-input) · [OzonCalculatorValues-Output](#ozoncalculatorvalues-output) · [OzonCategorySelection](#ozoncategoryselection) · [OzonChartSettings](#ozonchartsettings) · [OzonCommissionCalculation](#ozoncommissioncalculation) · [OzonCommissionData](#ozoncommissiondata) · [OzonCommissionInput](#ozoncommissioninput) · [OzonCommissionRequest](#ozoncommissionrequest) · [OzonCommissionState](#ozoncommissionstate) · [OzonCoverage](#ozoncoverage) · [OzonCurrentEconomics](#ozoncurrenteconomics) · [OzonDataIssue](#ozondataissue) · [OzonDataIssueCode](#ozondataissuecode) · [OzonDrrMetrics](#ozondrrmetrics) · [OzonEffectiveBuyout](#ozoneffectivebuyout) · [OzonEffectiveParameters](#ozoneffectiveparameters) · [OzonFboLocality](#ozonfbolocality) · [OzonFilterResult](#ozonfilterresult) · [OzonFulfillmentBalance](#ozonfulfillmentbalance) · [OzonGoalSettings](#ozongoalsettings) · [OzonGoalSettingsChange](#ozongoalsettingschange) · [OzonHistory](#ozonhistory) · [OzonHistoryDay](#ozonhistoryday) · [OzonHistoryField](#ozonhistoryfield) · [OzonHistoryPeriod](#ozonhistoryperiod) · [OzonHourlyD](#ozonhourlyd) · [OzonListAdvertising](#ozonlistadvertising) · [OzonListBuyout](#ozonlistbuyout) · [OzonListCoverage](#ozonlistcoverage) · [OzonListCurrentEconomics](#ozonlistcurrenteconomics) · [OzonListDiagnosticDays](#ozonlistdiagnosticdays) · [OzonListDrr](#ozonlistdrr) · [OzonListMarginCoverage](#ozonlistmargincoverage) · [OzonListMarginDay](#ozonlistmarginday) · [OzonListPeriodEconomics](#ozonlistperiodeconomics) · [OzonListPrice](#ozonlistprice) · [OzonListSpend](#ozonlistspend) · [OzonListStock](#ozonliststock) · [OzonLogisticsPart](#ozonlogisticspart) · [OzonLogisticsState](#ozonlogisticsstate) · [OzonMarginDay](#ozonmarginday) · [OzonMarginInputs](#ozonmargininputs) · [OzonMarginResult-Input](#ozonmarginresult-input) · [OzonMarginResult-Output](#ozonmarginresult-output) · [OzonNewLogisticsEstimate-Input](#ozonnewlogisticsestimate-input) · [OzonNewLogisticsEstimate-Output](#ozonnewlogisticsestimate-output) · [OzonNewLogisticsSource-Input](#ozonnewlogisticssource-input) · [OzonNewLogisticsSource-Output](#ozonnewlogisticssource-output) · [OzonNewProductCosts-Input](#ozonnewproductcosts-input) · [OzonNewProductCosts-Output](#ozonnewproductcosts-output) · [OzonNewStorageEstimate-Input](#ozonnewstorageestimate-input) · [OzonNewStorageEstimate-Output](#ozonnewstorageestimate-output) · [OzonNewness](#ozonnewness) · [OzonPeriodEconomics](#ozonperiodeconomics) · [OzonPriceCalculation-Input](#ozonpricecalculation-input) · [OzonPriceCalculation-Output](#ozonpricecalculation-output) · [OzonPriceCalculationRequest](#ozonpricecalculationrequest) · [OzonPriceCalculatorField](#ozonpricecalculatorfield) · [OzonPriceChangeConfirm](#ozonpricechangeconfirm) · [OzonPriceChangeError](#ozonpricechangeerror) · [OzonPriceChangeEvidence](#ozonpricechangeevidence) · [OzonPriceChangeHistory](#ozonpricechangehistory) · [OzonPriceChangeIdentity](#ozonpricechangeidentity) · [OzonPriceChangeImpact](#ozonpricechangeimpact) · [OzonPriceChangeIssue](#ozonpricechangeissue) · [OzonPriceChangePlan](#ozonpricechangeplan) · [OzonPriceChangeRequest](#ozonpricechangerequest) · [OzonPriceChangeState](#ozonpricechangestate) · [OzonPriceChangeStocks](#ozonpricechangestocks) · [OzonPriceChangeView](#ozonpricechangeview) · [OzonPriceEdit](#ozonpriceedit) · [OzonPriceField](#ozonpricefield) · [OzonPriceSource](#ozonpricesource) · [OzonPriceState](#ozonpricestate) · [OzonPrices](#ozonprices) · [OzonProduct](#ozonproduct) · [OzonProductDetail](#ozonproductdetail) · [OzonProductList](#ozonproductlist) · [OzonProductListItem](#ozonproductlistitem) · [OzonProducts](#ozonproducts) · [OzonProfitDay](#ozonprofitday) · [OzonProfitMetrics](#ozonprofitmetrics) · [OzonProfitReport](#ozonprofitreport) · [OzonProfitRow](#ozonprofitrow) · [OzonProfitStockBasis](#ozonprofitstockbasis) · [OzonPromotionCalculation](#ozonpromotioncalculation) · [OzonPromotionCalculationRequest](#ozonpromotioncalculationrequest) · [OzonPromotionIssue](#ozonpromotionissue) · [OzonPromotionItem](#ozonpromotionitem) · [OzonPromotionMoney-Input](#ozonpromotionmoney-input) · [OzonPromotionMoney-Output](#ozonpromotionmoney-output) · [OzonPromotionStatus](#ozonpromotionstatus) · [OzonPromotionTableItem](#ozonpromotiontableitem) · [OzonPromotionTableRequest](#ozonpromotiontablerequest) · [OzonPromotionTableRow](#ozonpromotiontablerow) · [OzonPromotions](#ozonpromotions) · [OzonRelatedItem](#ozonrelateditem) · [OzonRelatedProducts](#ozonrelatedproducts) · [OzonReportArticle](#ozonreportarticle) · [OzonReportFilters](#ozonreportfilters) · [OzonReportGroup](#ozonreportgroup) · [OzonReportPagination](#ozonreportpagination) · [OzonReportRowKind](#ozonreportrowkind) · [OzonRoiCode](#ozonroicode) · [OzonScenarioBasis](#ozonscenariobasis) · [OzonScenarioField](#ozonscenariofield) · [OzonSourceDetails](#ozonsourcedetails) · [OzonStockMetrics](#ozonstockmetrics) · [OzonStockOrdersBasis](#ozonstockordersbasis) · [OzonStorageState](#ozonstoragestate) · [OzonTag](#ozontag) · [OzonTargetCalculation](#ozontargetcalculation) · [OzonTargetChange](#ozontargetchange) · [OzonTargetExport](#ozontargetexport) · [OzonTargetExportIdentity](#ozontargetexportidentity) · [OzonTargetIssue](#ozontargetissue) · [OzonTargetPreview](#ozontargetpreview) · [OzonTargetRecord](#ozontargetrecord) · [OzonTargetReport](#ozontargetreport) · [OzonTargetRow](#ozontargetrow) · [OzonTargetWeekly](#ozontargetweekly) · [OzonTariff](#ozontariff) · [OzonTariffCatalog](#ozontariffcatalog) · [OzonTeamCommission](#ozonteamcommission) · [OzonVolumeState](#ozonvolumestate) · [OzonWarehouses](#ozonwarehouses) · [PriceValue](#pricevalue) · [PriceValues](#pricevalues) · [ProductComment](#productcomment) · [ProductCommentImport](#productcommentimport) · [ProductCommentKey](#productcommentkey) · [ProductComments](#productcomments) · [SellerCommissions](#sellercommissions) · [SellerPriceAmounts](#sellerpriceamounts) · [SellerPriceItem](#sellerpriceitem) · [StorageData](#storagedata) · [StorageDay](#storageday) · [StoragePeriod](#storageperiod) · [StorageSnapshot](#storagesnapshot) · [StoreAdvertisingBreakdown](#storeadvertisingbreakdown) · [UiAlert](#uialert) · [UiAlertCode](#uialertcode) · [UiAuthError](#uiautherror) · [UiContext](#uicontext) · [UiSession](#uisession) · [UiSessionError](#uisessionerror) · [UiStore](#uistore) · [UiUser](#uiuser) · [ValidationError](#validationerror) · [WarehouseFigures](#warehousefigures) · [WarehouseGroup](#warehousegroup) · [WarehouseRow](#warehouserow) · [WarehouseSection](#warehousesection) · [WebsiteAmount-Input](#websiteamount-input) · [WebsiteAmount-Output](#websiteamount-output) · [WebsitePrices-Input](#websiteprices-input) · [WebsitePrices-Output](#websiteprices-output) · [WebsiteSchemePrices-Input](#websiteschemeprices-input) · [WebsiteSchemePrices-Output](#websiteschemeprices-output)

## AdvertisingAllocation

`"direct"` / `"equal"` / `"unallocated"`

## AdvertisingBreakdown

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `AdvertisingBreakdown.kind` | [AdvertisingKind](11-dto-field-dictionary.md#advertisingkind) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `AdvertisingBreakdown.state` | [AdvertisingState](11-dto-field-dictionary.md#advertisingstate) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `AdvertisingBreakdown.amount` | `string` по regex / `null` | да | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `AdvertisingBreakdown.days` | массив [AdvertisingDay](11-dto-field-dictionary.md#advertisingday) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingBreakdown.allocations` | массив [AdvertisingAllocation](11-dto-field-dictionary.md#advertisingallocation) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingBreakdown.raw_types` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingBreakdown.synced_at` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingBreakdown.stale` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## AdvertisingCorrection

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `AdvertisingCorrection.campaign_id` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingCorrection.kind` | [AdvertisingKind](11-dto-field-dictionary.md#advertisingkind) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `AdvertisingCorrection.amount` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |

Неизвестные свойства запрещены схемой.

## AdvertisingDailyExpense

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `AdvertisingDailyExpense.kind` | [AdvertisingKind](11-dto-field-dictionary.md#advertisingkind) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `AdvertisingDailyExpense.amount` | `string` по regex / `null` | да | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `AdvertisingDailyExpense.state` | [AdvertisingState](11-dto-field-dictionary.md#advertisingstate) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `AdvertisingDailyExpense.stale` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingDailyExpense.raw_types` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## AdvertisingDay

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `AdvertisingDay.day` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingDay.amount` | `string` по regex / `null` | да | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |

Неизвестные свойства запрещены схемой.

## AdvertisingKind

`"cpc"` / `"cpo_selected"` / `"cpo_all"` / `"cpo_combo"` / `"banner"` / `"video"` / `"brand_shelf"` / `"blogger"` / `"vk"` / `"other"`

## AdvertisingPeriod

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `AdvertisingPeriod.start` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingPeriod.end` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## AdvertisingSource

`"cpc"` / `"campaigns"` / `"selected"` / `"all_products"`

## AdvertisingSpendDay

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `AdvertisingSpendDay.day` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingSpendDay.amount` | `string` по regex / `null` | да | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `AdvertisingSpendDay.breakdown` | массив [AdvertisingDailyExpense](11-dto-field-dictionary.md#advertisingdailyexpense) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingSpendDay.complete` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingSpendDay.stale` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## AdvertisingSpendSummary

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `AdvertisingSpendSummary.period` | [AdvertisingPeriod](11-dto-field-dictionary.md#advertisingperiod) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `AdvertisingSpendSummary.amount` | `string` по regex / `null` | да | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `AdvertisingSpendSummary.days` | массив [AdvertisingSpendDay](11-dto-field-dictionary.md#advertisingspendday) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingSpendSummary.complete` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingSpendSummary.stale` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingSpendSummary.missing_dates` | массив `string (date)` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingSpendSummary.partial_dates` | массив `string (date)` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## AdvertisingState

`"ready"` / `"missing"` / `"error"` / `"unsupported"` / `"partial"` / `"no_credentials"`

## AdvertisingWindowAdjustment

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `AdvertisingWindowAdjustment.source` | [AdvertisingSource](11-dto-field-dictionary.md#advertisingsource) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `AdvertisingWindowAdjustment.period` | [AdvertisingPeriod](11-dto-field-dictionary.md#advertisingperiod) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `AdvertisingWindowAdjustment.corrections` | массив [AdvertisingCorrection](11-dto-field-dictionary.md#advertisingcorrection) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingWindowAdjustment.over_expenses` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `AdvertisingWindowAdjustment.synced_at` | `string (date-time)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## Credentials

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `Credentials.login` | `string` | да | нет | — | — | длина ≥ 1, длина ≤ 100 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `Credentials.password` | `string (password)` | да | нет | — | — | длина ≥ 1, длина ≤ 1024 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## HTTPValidationError

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `HTTPValidationError.detail` | массив [ValidationError](11-dto-field-dictionary.md#validationerror) | нет | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

## ImportedProductComments

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `ImportedProductComments.accepted` | массив [ProductCommentKey](11-dto-field-dictionary.md#productcommentkey) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## InboundAvailability

`"awaiting_acceptance"` / `"unavailable"`

## LogisticsCalculation

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `LogisticsCalculation.total` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsCalculation.modeled` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsCalculation.manual` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsCalculation.volume` | [LogisticsVolumeEstimate](11-dto-field-dictionary.md#logisticsvolumeestimate) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsCalculation.inputs` | [LogisticsInputs-Output](11-dto-field-dictionary.md#logisticsinputs-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## LogisticsCharge

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `LogisticsCharge.type_id` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsCharge.name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsCharge.part` | [OzonLogisticsPart](11-dto-field-dictionary.md#ozonlogisticspart) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `LogisticsCharge.amount` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `LogisticsCharge.charged_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |

Неизвестные свойства запрещены схемой.

## LogisticsData

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `LogisticsData.snapshot` | [LogisticsSnapshot](11-dto-field-dictionary.md#logisticssnapshot) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsData.stale` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsData.error` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsData.attempted_at` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## LogisticsInputs-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `LogisticsInputs-Input.forward` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsInputs-Input.reverse` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsInputs-Input.handling` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsInputs-Input.last_mile` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsInputs-Input.extra` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsInputs-Input.markup` | `number` / `string` по regex | нет | нет | `"0"` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsInputs-Input.buyout_percent` | `number` / `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |

Неизвестные свойства запрещены схемой.

## LogisticsInputs-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `LogisticsInputs-Output.forward` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsInputs-Output.reverse` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsInputs-Output.handling` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsInputs-Output.last_mile` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsInputs-Output.extra` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsInputs-Output.markup` | `string` по regex | нет | нет | `"0"` | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsInputs-Output.buyout_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |

Неизвестные свойства запрещены схемой.

## LogisticsPeriod

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `LogisticsPeriod.day` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsPeriod.start` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsPeriod.end` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## LogisticsScenario-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `LogisticsScenario-Input.forward` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsScenario-Input.reverse` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsScenario-Input.handling` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsScenario-Input.last_mile` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsScenario-Input.extra` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsScenario-Input.markup` | `number` / `string` по regex | нет | нет | `"0"` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsScenario-Input.buyout_percent` | `number` / `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `LogisticsScenario-Input.total` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsScenario-Input.volume` | [LogisticsVolumeScenario-Input](11-dto-field-dictionary.md#logisticsvolumescenario-input) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## LogisticsScenario-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `LogisticsScenario-Output.forward` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsScenario-Output.reverse` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsScenario-Output.handling` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsScenario-Output.last_mile` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsScenario-Output.extra` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsScenario-Output.markup` | `string` по regex | нет | нет | `"0"` | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsScenario-Output.buyout_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `LogisticsScenario-Output.total` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsScenario-Output.volume` | [LogisticsVolumeScenario-Output](11-dto-field-dictionary.md#logisticsvolumescenario-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## LogisticsSnapshot

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `LogisticsSnapshot.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `LogisticsSnapshot.article` | `string` | да | нет | — | — | — | Артикул продавца, сопоставляется в области кабинета |
| `LogisticsSnapshot.period` | [LogisticsPeriod](11-dto-field-dictionary.md#logisticsperiod) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `LogisticsSnapshot.observed_at` | `string (date-time)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsSnapshot.version` | `integer` | нет | нет | `1` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsSnapshot.state` | [OzonLogisticsState](11-dto-field-dictionary.md#ozonlogisticsstate) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `LogisticsSnapshot.inputs` | [LogisticsInputs-Output](11-dto-field-dictionary.md#logisticsinputs-output) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `LogisticsSnapshot.actual_per_unit` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsSnapshot.modeled_per_unit` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsSnapshot.total_expenses` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsSnapshot.volume_l` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsSnapshot.ordered_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `LogisticsSnapshot.paid_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `LogisticsSnapshot.forward_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `LogisticsSnapshot.reverse_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `LogisticsSnapshot.handling_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `LogisticsSnapshot.received_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `LogisticsSnapshot.returned_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `LogisticsSnapshot.retained_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `LogisticsSnapshot.confirmed_units` | `integer` / `null` | нет | да | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `LogisticsSnapshot.cancelled_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `LogisticsSnapshot.pending_paid_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `LogisticsSnapshot.unpaid_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `LogisticsSnapshot.charges` | массив [LogisticsCharge](11-dto-field-dictionary.md#logisticscharge) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsSnapshot.issues` | массив `string` | нет | нет | `[]` | — | — | Причины и статусы доступности в контексте данной модели |

Неизвестные свойства запрещены схемой.

## LogisticsTariffOptions

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `LogisticsTariffOptions.available` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsTariffOptions.origins` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsTariffOptions.destinations` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsTariffOptions.effective_from` | `string (date)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsTariffOptions.effective_until` | `string (date)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsTariffOptions.source_url` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## LogisticsVolumeEstimate

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `LogisticsVolumeEstimate.state` | [OzonVolumeState](11-dto-field-dictionary.md#ozonvolumestate) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `LogisticsVolumeEstimate.volume_l` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsVolumeEstimate.lower_l` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsVolumeEstimate.upper_l` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsVolumeEstimate.forward` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsVolumeEstimate.reverse` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsVolumeEstimate.effective_from` | `string (date)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsVolumeEstimate.effective_until` | `string (date)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## LogisticsVolumeScenario-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `LogisticsVolumeScenario-Input.volume_l` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsVolumeScenario-Input.seller_price` | `number` / `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `LogisticsVolumeScenario-Input.origin` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsVolumeScenario-Input.destination` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsVolumeScenario-Input.return_cluster` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsVolumeScenario-Input.forward_manual` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsVolumeScenario-Input.reverse_manual` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## LogisticsVolumeScenario-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `LogisticsVolumeScenario-Output.volume_l` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsVolumeScenario-Output.seller_price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `LogisticsVolumeScenario-Output.origin` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsVolumeScenario-Output.destination` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsVolumeScenario-Output.return_cluster` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsVolumeScenario-Output.forward_manual` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `LogisticsVolumeScenario-Output.reverse_manual` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## Marketplace

`"WB"` / `"OZON"` / `"YANDEX MARKET"`

## OrderScheme

`"fbo"` / `"fbs"`

## OzonAction

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAction.id` | `integer` | да | нет | — | — | > 0.0 | Технический идентификатор соответствующей записи или объекта DTO |
| `OzonAction.title` | `string` | да | нет | — | — | длина ≥ 1 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAction.action_type` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAction.date_start` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAction.date_end` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAction.freeze_date` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAction.is_voucher_action` | `boolean` / `null` | нет | да | — | — | — | Признак, определённый сервером для соответствующего состояния |

## OzonActionProduct-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonActionProduct-Input.id` | `integer` | да | нет | — | — | > 0.0 | Технический идентификатор соответствующей записи или объекта DTO |
| `OzonActionProduct-Input.price` | [OzonPromotionMoney-Input](11-dto-field-dictionary.md#ozonpromotionmoney-input) / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonActionProduct-Input.action_price` | [OzonPromotionMoney-Input](11-dto-field-dictionary.md#ozonpromotionmoney-input) / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonActionProduct-Input.max_action_price` | [OzonPromotionMoney-Input](11-dto-field-dictionary.md#ozonpromotionmoney-input) / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonActionProduct-Input.min_seller_price` | [OzonPromotionMoney-Input](11-dto-field-dictionary.md#ozonpromotionmoney-input) / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonActionProduct-Input.price_min_elastic` | [OzonPromotionMoney-Input](11-dto-field-dictionary.md#ozonpromotionmoney-input) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonActionProduct-Input.price_max_elastic` | [OzonPromotionMoney-Input](11-dto-field-dictionary.md#ozonpromotionmoney-input) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonActionProduct-Input.add_mode` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonActionProduct-Input.stock` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonActionProduct-Input.min_stock` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonActionProduct-Input.is_quarantined` | `boolean` / `null` | нет | да | — | — | — | Признак, определённый сервером для соответствующего состояния |
| `OzonActionProduct-Input.alert_max_action_price_failed` | `boolean` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonActionProduct-Input.website_prices` | [WebsitePrices-Input](11-dto-field-dictionary.md#websiteprices-input) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

## OzonActionProduct-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonActionProduct-Output.id` | `integer` | да | нет | — | — | > 0.0 | Технический идентификатор соответствующей записи или объекта DTO |
| `OzonActionProduct-Output.price` | [OzonPromotionMoney-Output](11-dto-field-dictionary.md#ozonpromotionmoney-output) / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonActionProduct-Output.action_price` | [OzonPromotionMoney-Output](11-dto-field-dictionary.md#ozonpromotionmoney-output) / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonActionProduct-Output.max_action_price` | [OzonPromotionMoney-Output](11-dto-field-dictionary.md#ozonpromotionmoney-output) / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonActionProduct-Output.min_seller_price` | [OzonPromotionMoney-Output](11-dto-field-dictionary.md#ozonpromotionmoney-output) / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonActionProduct-Output.price_min_elastic` | [OzonPromotionMoney-Output](11-dto-field-dictionary.md#ozonpromotionmoney-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonActionProduct-Output.price_max_elastic` | [OzonPromotionMoney-Output](11-dto-field-dictionary.md#ozonpromotionmoney-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonActionProduct-Output.add_mode` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonActionProduct-Output.stock` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonActionProduct-Output.min_stock` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonActionProduct-Output.is_quarantined` | `boolean` / `null` | нет | да | — | — | — | Признак, определённый сервером для соответствующего состояния |
| `OzonActionProduct-Output.alert_max_action_price_failed` | `boolean` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonActionProduct-Output.website_prices` | [WebsitePrices-Output](11-dto-field-dictionary.md#websiteprices-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

## OzonAdvertisingMetrics

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAdvertisingMetrics.breakdown` | массив [AdvertisingBreakdown](11-dto-field-dictionary.md#advertisingbreakdown) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAdvertisingMetrics.spend_summary` | [AdvertisingSpendSummary](11-dto-field-dictionary.md#advertisingspendsummary) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAdvertisingMetrics.click_spend` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAdvertisingMetrics.traffic_coverage` | [OzonCoverage](11-dto-field-dictionary.md#ozoncoverage) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAdvertisingMetrics.drr` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAdvertisingMetrics.spend` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAdvertisingMetrics.ctr` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAdvertisingMetrics.cpc` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAdvertisingMetrics.impressions` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAdvertisingMetrics.clicks` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAdvertisingMetrics.orders_amount` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAdvertisingMetrics.period_from` | `string` | да | нет | — | — | — | Первый день включительного периода, календарная дата |
| `OzonAdvertisingMetrics.period_to` | `string` | да | нет | — | — | — | Последний день включительного периода, календарная дата |
| `OzonAdvertisingMetrics.coverage` | [OzonCoverage](11-dto-field-dictionary.md#ozoncoverage) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAdvertisingMetrics.drr_coverage` | [OzonCoverage](11-dto-field-dictionary.md#ozoncoverage) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAdvertisingMetrics.drr_basis` | [OzonDrrMetrics](11-dto-field-dictionary.md#ozondrrmetrics) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsAnalyzer

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsAnalyzer.ok` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsAnalyzer.rows` | массив [OzonAnalyticsRow](11-dto-field-dictionary.md#ozonanalyticsrow) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsAnalyzer.week` | массив `string (date)` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsAnalyzer.traffic_days` | массив `string (date)` | да | нет | — | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonAnalyticsAnalyzer.today` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsAnalyzer.anchor` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsAnalyzer.period_from` | `string (date)` | да | нет | — | календарь | — | Первый день включительного периода, календарная дата |
| `OzonAnalyticsAnalyzer.period_to` | `string (date)` | да | нет | — | календарь | — | Последний день включительного периода, календарная дата |
| `OzonAnalyticsAnalyzer.previous_from` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsAnalyzer.previous_to` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsAnalyzer.stockPreviousFrom` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsAnalyzer.stockPreviousTo` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsAnalyzer.turnover_day` | `string (date)` | да | нет | — | календарь | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonAnalyticsAnalyzer.coefficient_hour` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsAnalyzer.coefficient_valid_until` | `string (date-time)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsAnalyzer.loaded_at` | `string (date-time)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsComment

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsComment.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `OzonAnalyticsComment.article` | `string` | да | нет | — | — | — | Артикул продавца, сопоставляется в области кабинета |
| `OzonAnalyticsComment.week` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsComment.kind` | [OzonAnalyticsCommentKind](11-dto-field-dictionary.md#ozonanalyticscommentkind) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonAnalyticsComment.text` | `string` | да | нет | — | — | длина ≤ 4000 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsComment.version` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsComment.author_id` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsComment.author` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsComment.updated_at` | `string (date-time)` | да | нет | — | календарь | — | Время изменения конкретной записи или публикации, когда поле предусмотрено |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsCommentChange

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsCommentChange.store` | `string` | да | нет | — | — | длина ≥ 1, длина ≤ 100 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCommentChange.article` | `string` | да | нет | — | — | длина ≥ 1, длина ≤ 200 | Артикул продавца, сопоставляется в области кабинета |
| `OzonAnalyticsCommentChange.week` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCommentChange.kind` | [OzonAnalyticsCommentKind](11-dto-field-dictionary.md#ozonanalyticscommentkind) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonAnalyticsCommentChange.text` | `string` | да | нет | — | — | длина ≤ 4000 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCommentChange.version` | `integer` | да | нет | — | — | ≥ 0.0, ≤ 2147483646.0 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsCommentKind

`"competitor"` / `"decision"` / `"next"`

## OzonAnalyticsCommentResponse

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsCommentResponse.ok` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCommentResponse.comment` | [OzonAnalyticsComment](11-dto-field-dictionary.md#ozonanalyticscomment) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsCommentRevision

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsCommentRevision.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `OzonAnalyticsCommentRevision.article` | `string` | да | нет | — | — | — | Артикул продавца, сопоставляется в области кабинета |
| `OzonAnalyticsCommentRevision.week` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCommentRevision.kind` | [OzonAnalyticsCommentKind](11-dto-field-dictionary.md#ozonanalyticscommentkind) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonAnalyticsCommentRevision.text` | `string` | да | нет | — | — | длина ≤ 4000 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCommentRevision.version` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCommentRevision.author_id` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCommentRevision.author` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCommentRevision.updated_at` | `string (date-time)` | да | нет | — | календарь | — | Время изменения конкретной записи или публикации, когда поле предусмотрено |
| `OzonAnalyticsCommentRevision.previous_text` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsCommentRevisionsResponse

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsCommentRevisionsResponse.ok` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCommentRevisionsResponse.revisions` | массив [OzonAnalyticsCommentRevision](11-dto-field-dictionary.md#ozonanalyticscommentrevision) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsCoverage

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsCoverage.orders` | `integer` | нет | нет | `0` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCoverage.advertising` | `integer` | нет | нет | `0` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCoverage.expected` | `integer` | нет | нет | `0` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCoverage.drr` | `integer` | нет | нет | `0` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCoverage.previousPrice` | `integer` | нет | нет | `0` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCoverage.traffic` | `integer` | нет | нет | `0` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCoverage.trafficComplete` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCoverage.roiComplete` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCoverage.currentRoiComplete` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCoverage.roiMessages` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCoverage.stale` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsCoverage.partial_dates` | массив `string (date)` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsEphemerides

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsEphemerides.ok` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemerides.rows` | массив [OzonAnalyticsEphemeridesRow](11-dto-field-dictionary.md#ozonanalyticsephemeridesrow) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemerides.current` | [OzonAnalyticsWeekInfo](11-dto-field-dictionary.md#ozonanalyticsweekinfo) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonAnalyticsEphemerides.previous` | [OzonAnalyticsWeekInfo](11-dto-field-dictionary.md#ozonanalyticsweekinfo) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonAnalyticsEphemerides.weeks` | массив [OzonAnalyticsWeekInfo](11-dto-field-dictionary.md#ozonanalyticsweekinfo) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemerides.today` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemerides.through` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemerides.coefficient_hour` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemerides.coefficient_valid_until` | `string (date-time)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemerides.loaded_at` | `string (date-time)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsEphemeridesRow

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsEphemeridesRow.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `OzonAnalyticsEphemeridesRow.article` | `string` | да | нет | — | — | — | Артикул продавца, сопоставляется в области кабинета |
| `OzonAnalyticsEphemeridesRow.name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.barcode` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.image` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.manager` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.category` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.code` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.goal_week` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.goal_day` | `number` / `null` | нет | да | — | — | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonAnalyticsEphemeridesRow.stock_status` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.stock_end_week` | `string` / `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.source_synced_at` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.mp_sku` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.mp_product_id` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.stock_updated_at` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.metricIdentity` | `string` | нет | нет | `"fullArticle"` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.id` | `string` | да | нет | — | — | — | Технический идентификатор соответствующей записи или объекта DTO |
| `OzonAnalyticsEphemeridesRow.marketplace` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.metric_key` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.project` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.stock` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.stockPartial` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.stockWeek` | `string (date)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.stockUpdated` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.transitUpdated` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.fbs` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.fbo` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.ff` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.fromCustomer` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.stockStatus` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.stockEnds` | `string` / `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.rating` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.is_new` | `boolean` / `null` | нет | да | — | — | — | Признак, определённый сервером для соответствующего состояния |
| `OzonAnalyticsEphemeridesRow.previous` | [OzonAnalyticsWeekMetrics](11-dto-field-dictionary.md#ozonanalyticsweekmetrics) | нет | нет | `{"factNet":false,"weights":{},"coverage":{"advertising":0,"currentRoiComplete":false,"drr":0,"expected":0,"orders":0,"partial_dates":[],"previousPrice":0,"roiComplete":false,"roiMessages":[],"stale":false,"traffic":0,"trafficComplete":false},"quality":{}}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonAnalyticsEphemeridesRow.current` | [OzonAnalyticsWeekMetrics](11-dto-field-dictionary.md#ozonanalyticsweekmetrics) | нет | нет | `{"factNet":false,"weights":{},"coverage":{"advertising":0,"currentRoiComplete":false,"drr":0,"expected":0,"orders":0,"partial_dates":[],"previousPrice":0,"roiComplete":false,"roiMessages":[],"stale":false,"traffic":0,"trafficComplete":false},"quality":{}}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonAnalyticsEphemeridesRow.dayTurnover` | [OzonAnalyticsTurnover](11-dto-field-dictionary.md#ozonanalyticsturnover) | нет | нет | `{}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonAnalyticsEphemeridesRow.comments` | словарь значений [OzonAnalyticsComment](11-dto-field-dictionary.md#ozonanalyticscomment) | нет | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.field_issues` | массив [OzonAnalyticsIssue](11-dto-field-dictionary.md#ozonanalyticsissue) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsEphemeridesRow.quality` | словарь значений [OzonAnalyticsMetricQuality](11-dto-field-dictionary.md#ozonanalyticsmetricquality) | нет | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsForecastSettings

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsForecastSettings.hourly_d_coefficients` | массив [OzonHourlyD](11-dto-field-dictionary.md#ozonhourlyd) | нет | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsForecastSettings.revision` | `integer` | нет | нет | `0` | — | ≥ 0.0, ≤ 2147483646.0 | Версия сохранённого состояния для оптимистической проверки записи |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsHistory

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsHistory.ok` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsHistory.rows` | массив [OzonAnalyticsEphemeridesRow](11-dto-field-dictionary.md#ozonanalyticsephemeridesrow) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsHistory.weeks` | массив [OzonAnalyticsWeekInfo](11-dto-field-dictionary.md#ozonanalyticsweekinfo) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsIssue

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsIssue.field` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsIssue.reason` | [OzonAnalyticsReason](11-dto-field-dictionary.md#ozonanalyticsreason) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonAnalyticsIssue.day` | `string (date)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsIssue.observed_at` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsIssue.next_retry_at` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsMetricQuality

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsMetricQuality.complete` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsMetricQuality.stale` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsMetricQuality.reasons` | массив [OzonAnalyticsReason](11-dto-field-dictionary.md#ozonanalyticsreason) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsMetricQuality.expected_dates` | массив `string (date)` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsMetricQuality.known_dates` | массив `string (date)` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsNote

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsNote.id` | `integer` | да | нет | — | — | — | Технический идентификатор соответствующей записи или объекта DTO |
| `OzonAnalyticsNote.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `OzonAnalyticsNote.article` | `string` | да | нет | — | — | — | Артикул продавца, сопоставляется в области кабинета |
| `OzonAnalyticsNote.action_date` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsNote.note` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsNote.user_id` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsNote.user_name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsNote.created_at` | `string (date-time)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsNote.can_edit` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsNote.updated_at` | `string (date-time)` / `null` | нет | да | — | — | — | Время изменения конкретной записи или публикации, когда поле предусмотрено |
| `OzonAnalyticsNote.updated_by` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsNoteCreate

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsNoteCreate.store` | `string` | да | нет | — | — | длина ≥ 1, длина ≤ 100 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsNoteCreate.article` | `string` | да | нет | — | — | длина ≥ 1, длина ≤ 200 | Артикул продавца, сопоставляется в области кабинета |
| `OzonAnalyticsNoteCreate.day` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsNoteCreate.note` | `string` | да | нет | — | — | длина ≥ 1, длина ≤ 4000 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsNoteResponse

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsNoteResponse.ok` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsNoteResponse.note` | [OzonAnalyticsNote](11-dto-field-dictionary.md#ozonanalyticsnote) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsNoteUpdate

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsNoteUpdate.note` | `string` | да | нет | — | — | длина ≥ 1, длина ≤ 4000 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsNoteUpdate.previous_note` | `string` | да | нет | — | — | длина ≥ 1, длина ≤ 4000 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsReason

`"missing_source"` / `"subscription_required"` / `"partial"` / `"stale"` / `"not_configured"` / `"observed"` / `"provisional"` / `"transport_error"` / `"rate_limited"` / `"quota_deferred"` / `"credentials_error"` / `"access_denied"` / `"api_rejected"` / `"malformed_source"` / `"mapping_conflict"` / `"repeated_page"` / `"run_deferred"` / `"limiter_required"` / `"inactive_user"` / `"product_not_found"` / `"note_not_found"` / `"current_day_only"` / `"current_week_only"` / `"invalid_period"` / `"invalid_forecast"` / `"write_failed"` / `"conflict"`

## OzonAnalyticsRow

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsRow.plan` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.fact` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.forecast` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.difference` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.deviation` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.metricIdentity` | `string` | нет | нет | `"fullArticle"` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.id` | `string` | да | нет | — | — | — | Технический идентификатор соответствующей записи или объекта DTO |
| `OzonAnalyticsRow.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `OzonAnalyticsRow.marketplace` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.metric_key` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.project` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.article` | `string` | да | нет | — | — | — | Артикул продавца, сопоставляется в области кабинета |
| `OzonAnalyticsRow.barcode` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.barcodes` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.image` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.manager` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.category` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.code` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.is_new` | `boolean` / `null` | нет | да | — | — | — | Признак, определённый сервером для соответствующего состояния |
| `OzonAnalyticsRow.stock` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.stockPartial` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.stockDays` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.stockDailyOrders` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.stockOrdersComplete` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.stockStatus` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.stockEnds` | `string` / `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.roi` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.currentRoi` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.drr` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.previousPrice` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.impressions` | массив `number` / `null` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.clicks` | массив `number` / `null` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.ctr` | массив `number` / `null` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.carts` | массив `integer` / `null` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.spend` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.yesterdayDrr` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.totalCtr` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.rating` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.week` | массив `number` / `null` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.goal` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.dayGoal` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.spp` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.wallet` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.price` | `number` / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonAnalyticsRow.coeff` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.notes` | массив массив [OzonAnalyticsNote](11-dto-field-dictionary.md#ozonanalyticsnote) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.noteHistory` | массив [OzonAnalyticsNote](11-dto-field-dictionary.md#ozonanalyticsnote) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.updated` | словарь значений `string (date-time)` / `string (date)` / `null` | нет | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.coverage` | [OzonAnalyticsCoverage](11-dto-field-dictionary.md#ozonanalyticscoverage) | нет | нет | `{"orders":0,"advertising":0,"expected":0,"drr":0,"previousPrice":0,"traffic":0,"trafficComplete":false,"roiComplete":false,"currentRoiComplete":false,"roiMessages":[],"stale":false,"partial_dates":[]}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonAnalyticsRow.weights` | [OzonAnalyticsWeights](11-dto-field-dictionary.md#ozonanalyticsweights) | нет | нет | `{}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonAnalyticsRow.field_issues` | массив [OzonAnalyticsIssue](11-dto-field-dictionary.md#ozonanalyticsissue) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.quality` | словарь значений [OzonAnalyticsMetricQuality](11-dto-field-dictionary.md#ozonanalyticsmetricquality) | нет | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsRow.carts_source_days` | массив `string (date)` | нет | нет | `[]` | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonAnalyticsRow.carts_provisional` | массив `boolean` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsSales

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsSales.ok` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSales.rows` | массив [OzonAnalyticsSalesRow](11-dto-field-dictionary.md#ozonanalyticssalesrow) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSales.dates` | массив `string (date)` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSales.date_from` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSales.date_to` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSales.available_from` | `string (date)` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSales.available_to` | `string (date)` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSales.today` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSales.turnover_day` | `string (date)` | да | нет | — | календарь | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonAnalyticsSales.updated_at` | `string (date-time)` / `null` | да | да | — | — | — | Время изменения конкретной записи или публикации, когда поле предусмотрено |
| `OzonAnalyticsSales.loaded_at` | `string (date-time)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSales.max_days` | `integer` | нет | нет | `366` | дни | — | Дни или календарная дата в контексте соответствующего блока |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsSalesRow

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsSalesRow.id` | `string` | да | нет | — | — | — | Технический идентификатор соответствующей записи или объекта DTO |
| `OzonAnalyticsSalesRow.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `OzonAnalyticsSalesRow.marketplace` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSalesRow.metric_key` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSalesRow.project` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSalesRow.article` | `string` | да | нет | — | — | — | Артикул продавца, сопоставляется в области кабинета |
| `OzonAnalyticsSalesRow.name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSalesRow.image` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSalesRow.category` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSalesRow.barcode` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSalesRow.barcodes` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSalesRow.article_aliases` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSalesRow.days` | массив `number` / `null` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSalesRow.cancellations` | массив `number` / `null` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSalesRow.orders` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSalesRow.cancels` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSalesRow.known_days` | `integer` | да | нет | — | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonAnalyticsSalesRow.complete` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSalesRow.today_turnover` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSalesRow.field_issues` | массив [OzonAnalyticsIssue](11-dto-field-dictionary.md#ozonanalyticsissue) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsSalesRow.quality` | словарь значений [OzonAnalyticsMetricQuality](11-dto-field-dictionary.md#ozonanalyticsmetricquality) | нет | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsTurnover

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsTurnover.plan` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsTurnover.fact` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsTurnover.forecast` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsTurnover.difference` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsTurnover.deviation` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsWeekInfo

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsWeekInfo.start` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeekInfo.end` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeekInfo.year` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeekInfo.number` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsWeekMetrics

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsWeekMetrics.spp` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeekMetrics.wallet` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeekMetrics.price` | `number` / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonAnalyticsWeekMetrics.priceDay` | `string (date)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeekMetrics.goal` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeekMetrics.fact` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeekMetrics.factNet` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeekMetrics.turnover` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeekMetrics.impressions` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeekMetrics.ctr` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeekMetrics.roi` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeekMetrics.drr` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeekMetrics.weights` | [OzonAnalyticsWeights](11-dto-field-dictionary.md#ozonanalyticsweights) | нет | нет | `{}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonAnalyticsWeekMetrics.coverage` | [OzonAnalyticsCoverage](11-dto-field-dictionary.md#ozonanalyticscoverage) | нет | нет | `{"orders":0,"advertising":0,"expected":0,"drr":0,"previousPrice":0,"traffic":0,"trafficComplete":false,"roiComplete":false,"currentRoiComplete":false,"roiMessages":[],"stale":false,"partial_dates":[]}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonAnalyticsWeekMetrics.quality` | словарь значений [OzonAnalyticsMetricQuality](11-dto-field-dictionary.md#ozonanalyticsmetricquality) | нет | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonAnalyticsWeights

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonAnalyticsWeights.currentProfit` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeights.currentPurchase` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeights.spend` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeights.boughtAmount` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeights.yesterdaySpend` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeights.yesterdayAmount` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeights.impressions` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeights.clicks` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeights.profit` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeights.purchase` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeights.previousCount` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonAnalyticsWeights.previousAmount` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonBoostRecord

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonBoostRecord.values` | [OzonBoostSettings-Output](11-dto-field-dictionary.md#ozonboostsettings-output) | нет | нет | `{}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonBoostRecord.revision` | `integer` | нет | нет | `0` | — | ≥ 0.0 | Версия сохранённого состояния для оптимистической проверки записи |
| `OzonBoostRecord.updated_at` | `string (date-time)` / `null` | нет | да | — | — | — | Время изменения конкретной записи или публикации, когда поле предусмотрено |
| `OzonBoostRecord.updated_by` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonBoostSettings-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonBoostSettings-Input.minimum_percent` | `number` / `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonBoostSettings-Input.maximum_percent` | `number` / `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonBoostSettings-Input.static_percent` | `number` / `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |

Неизвестные свойства запрещены схемой.

## OzonBoostSettings-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonBoostSettings-Output.minimum_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonBoostSettings-Output.maximum_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonBoostSettings-Output.static_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |

Неизвестные свойства запрещены схемой.

## OzonBoostUpdate

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonBoostUpdate.values` | [OzonBoostSettings-Input](11-dto-field-dictionary.md#ozonboostsettings-input) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonBoostUpdate.revision` | `integer` | да | нет | — | — | ≥ 0.0 | Версия сохранённого состояния для оптимистической проверки записи |

Неизвестные свойства запрещены схемой.

## OzonBuyoutSettings

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonBuyoutSettings.period_days` | `integer` | нет | нет | `30` | дни | ≥ 1.0, ≤ 90.0 | Дни или календарная дата в контексте соответствующего блока |
| `OzonBuyoutSettings.default_percent` | `number` / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |

Неизвестные свойства запрещены схемой.

## OzonBuyoutState

`"available"` / `"missing"` / `"partial"`

## OzonCabinetExpenses

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCabinetExpenses.acquiring_percent` | `number` / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCabinetExpenses.unallocated_percent` | `number` | нет | нет | `0` | % по шкале поля | ≥ 0.0, ≤ 100.0 | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCabinetExpenses.vat_percent` | `number` / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCabinetExpenses.usn_percent` | `number` / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |

Неизвестные свойства запрещены схемой.

## OzonCabinetForecast

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCabinetForecast.hourly_d_coefficients` | массив [OzonHourlyD](11-dto-field-dictionary.md#ozonhourlyd) | нет | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonCabinetGoals

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCabinetGoals.target_drr_percent` | `number` | нет | нет | `0` | % по шкале поля | ≥ 0.0, ≤ 100.0 | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCabinetGoals.target_roi_percent` | `number` | нет | нет | `50` | % по шкале поля | ≥ 0.0, ≤ 1000000.0 | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCabinetGoals.target_roi_by_code` | словарь значений `number` / `null` | нет | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonCabinetRecord

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCabinetRecord.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `OzonCabinetRecord.revision` | `integer` | нет | нет | `0` | — | — | Версия сохранённого состояния для оптимистической проверки записи |
| `OzonCabinetRecord.values` | [OzonCabinetValues](11-dto-field-dictionary.md#ozoncabinetvalues) | нет | нет | `{"goals":{"target_drr_percent":0.0,"target_roi_by_code":{"A":20.0,"B":30.0,"C":50.0,"D":0.0,"F":50.0,"NEW":50.0,"U":20.0},"target_roi_percent":50.0},"buyout":{"period_days":30},"expenses":{"unallocated_percent":0.0},"forecast":{"hourly_d_coefficients":[{"hour":0},{"hour":1},{"hour":2},{"hour":3},{"hour":4},{"hour":5},{"hour":6},{"hour":7},{"hour":8},{"hour":9},{"hour":10},{"hour":11},{"hour":12},{"hour":13},{"hour":14},{"hour":15},{"hour":16},{"hour":17},{"hour":18},{"hour":19},{"hour":20},{"hour":21},{"hour":22},{"hour":23}]}}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCabinetRecord.updated_at` | `string (date-time)` / `null` | нет | да | — | — | — | Время изменения конкретной записи или публикации, когда поле предусмотрено |
| `OzonCabinetRecord.updated_by` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonCabinetUpdate

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCabinetUpdate.revision` | `integer` | да | нет | — | — | ≥ 0.0, ≤ 2147483646.0 | Версия сохранённого состояния для оптимистической проверки записи |
| `OzonCabinetUpdate.goals` | [OzonCabinetGoals](11-dto-field-dictionary.md#ozoncabinetgoals) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCabinetUpdate.buyout` | [OzonBuyoutSettings](11-dto-field-dictionary.md#ozonbuyoutsettings) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCabinetUpdate.expenses` | [OzonCabinetExpenses](11-dto-field-dictionary.md#ozoncabinetexpenses) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCabinetUpdate.forecast` | [OzonCabinetForecast](11-dto-field-dictionary.md#ozoncabinetforecast) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonCabinetValues

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCabinetValues.goals` | [OzonCabinetGoals](11-dto-field-dictionary.md#ozoncabinetgoals) | нет | нет | `{"target_drr_percent":0.0,"target_roi_percent":50.0,"target_roi_by_code":{"A":20.0,"B":30.0,"C":50.0,"D":0.0,"F":50.0,"NEW":50.0,"U":20.0}}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCabinetValues.buyout` | [OzonBuyoutSettings](11-dto-field-dictionary.md#ozonbuyoutsettings) | нет | нет | `{"period_days":30}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCabinetValues.expenses` | [OzonCabinetExpenses](11-dto-field-dictionary.md#ozoncabinetexpenses) | нет | нет | `{"unallocated_percent":0.0}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCabinetValues.forecast` | [OzonCabinetForecast](11-dto-field-dictionary.md#ozoncabinetforecast) | нет | нет | `{"hourly_d_coefficients":[{"hour":0},{"hour":1},{"hour":2},{"hour":3},{"hour":4},{"hour":5},{"hour":6},{"hour":7},{"hour":8},{"hour":9},{"hour":10},{"hour":11},{"hour":12},{"hour":13},{"hour":14},{"hour":15},{"hour":16},{"hour":17},{"hour":18},{"hour":19},{"hour":20},{"hour":21},{"hour":22},{"hour":23}]}` | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonCabinetView

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCabinetView.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `OzonCabinetView.revision` | `integer` | нет | нет | `0` | — | — | Версия сохранённого состояния для оптимистической проверки записи |
| `OzonCabinetView.values` | [OzonCabinetValues](11-dto-field-dictionary.md#ozoncabinetvalues) | нет | нет | `{"goals":{"target_drr_percent":0.0,"target_roi_by_code":{"A":20.0,"B":30.0,"C":50.0,"D":0.0,"F":50.0,"NEW":50.0,"U":20.0},"target_roi_percent":50.0},"buyout":{"period_days":30},"expenses":{"unallocated_percent":0.0},"forecast":{"hourly_d_coefficients":[{"hour":0},{"hour":1},{"hour":2},{"hour":3},{"hour":4},{"hour":5},{"hour":6},{"hour":7},{"hour":8},{"hour":9},{"hour":10},{"hour":11},{"hour":12},{"hour":13},{"hour":14},{"hour":15},{"hour":16},{"hour":17},{"hour":18},{"hour":19},{"hour":20},{"hour":21},{"hour":22},{"hour":23}]}}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCabinetView.updated_at` | `string (date-time)` / `null` | нет | да | — | — | — | Время изменения конкретной записи или публикации, когда поле предусмотрено |
| `OzonCabinetView.updated_by` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCabinetView.store_name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCabinetView.team_commission` | [OzonTeamCommission](11-dto-field-dictionary.md#ozonteamcommission) | нет | нет | `{"values":[],"products":0,"missing_products":0}` | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonCabinets

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCabinets.items` | массив [OzonCabinetView](11-dto-field-dictionary.md#ozoncabinetview) | да | нет | — | — | — | Коллекция элементов в порядке, заданном операцией |

Неизвестные свойства запрещены схемой.

## OzonCalculatorAdvertisingWeek-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCalculatorAdvertisingWeek-Input.period` | [AdvertisingPeriod](11-dto-field-dictionary.md#advertisingperiod) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorAdvertisingWeek-Input.turnover` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Input.click_spend` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Input.order_spend` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Input.other_spend` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Input.unknown_cancelled` | `integer` | нет | нет | `0` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Input.spend` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Input.orders_count` | `integer` / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonCalculatorAdvertisingWeek-Input.complete` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Input.missing_dates` | массив `string (date)` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Input.partial_dates` | массив `string (date)` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Input.other_incomplete` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Input.advertising_updated_at` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Input.orders_updated_at` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonCalculatorAdvertisingWeek-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCalculatorAdvertisingWeek-Output.period` | [AdvertisingPeriod](11-dto-field-dictionary.md#advertisingperiod) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorAdvertisingWeek-Output.turnover` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Output.click_spend` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Output.order_spend` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Output.other_spend` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Output.unknown_cancelled` | `integer` | нет | нет | `0` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Output.spend` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Output.orders_count` | `integer` / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonCalculatorAdvertisingWeek-Output.complete` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Output.missing_dates` | массив `string (date)` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Output.partial_dates` | массив `string (date)` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Output.other_incomplete` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Output.advertising_updated_at` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorAdvertisingWeek-Output.orders_updated_at` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonCalculatorCommissionMode

`"automatic"` / `"manual"`

## OzonCalculatorEdit

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCalculatorEdit.field` | [OzonScenarioField](11-dto-field-dictionary.md#ozonscenariofield) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorEdit.value` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonCalculatorMetrics

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCalculatorMetrics.advertising_week` | [OzonCalculatorAdvertisingWeek-Output](11-dto-field-dictionary.md#ozoncalculatoradvertisingweek-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorMetrics.orders_count` | `integer` / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonCalculatorMetrics.other_spend` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorMetrics.other_breakdown` | массив [AdvertisingDailyExpense](11-dto-field-dictionary.md#advertisingdailyexpense) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorMetrics.day` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorMetrics.turnover` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorMetrics.buyout_percent` | `number` / `null` | да | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCalculatorMetrics.buyout` | [OzonEffectiveBuyout](11-dto-field-dictionary.md#ozoneffectivebuyout) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorMetrics.updated_at` | `string (date-time)` / `null` | да | да | — | — | — | Время изменения конкретной записи или публикации, когда поле предусмотрено |
| `OzonCalculatorMetrics.clicks` | [OzonDrrMetrics](11-dto-field-dictionary.md#ozondrrmetrics) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorMetrics.orders` | [OzonDrrMetrics](11-dto-field-dictionary.md#ozondrrmetrics) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorMetrics.click_spend` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorMetrics.order_spend` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorMetrics.click_updated_at` | `string (date-time)` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorMetrics.order_updated_at` | `string (date-time)` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonCalculatorOtherExpense-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCalculatorOtherExpense-Input.kind` | [AdvertisingKind](11-dto-field-dictionary.md#advertisingkind) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorOtherExpense-Input.amount` | `number` / `string` по regex / `null` | да | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonCalculatorOtherExpense-Input.state` | [AdvertisingState](11-dto-field-dictionary.md#advertisingstate) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorOtherExpense-Input.stale` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorOtherExpense-Input.raw_types` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorOtherExpense-Input.drr` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonCalculatorOtherExpense-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCalculatorOtherExpense-Output.kind` | [AdvertisingKind](11-dto-field-dictionary.md#advertisingkind) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorOtherExpense-Output.amount` | `string` по regex / `null` | да | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonCalculatorOtherExpense-Output.state` | [AdvertisingState](11-dto-field-dictionary.md#advertisingstate) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorOtherExpense-Output.stale` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorOtherExpense-Output.raw_types` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorOtherExpense-Output.drr` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonCalculatorPriceResult

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCalculatorPriceResult.values` | [OzonCalculatorValues-Output](11-dto-field-dictionary.md#ozoncalculatorvalues-output) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorPriceResult.prices` | [OzonPriceCalculation-Output](11-dto-field-dictionary.md#ozonpricecalculation-output) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonCalculatorRequest

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCalculatorRequest.values` | [OzonCalculatorValues-Input](11-dto-field-dictionary.md#ozoncalculatorvalues-input) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorRequest.edits` | массив [OzonCalculatorEdit](11-dto-field-dictionary.md#ozoncalculatoredit) | нет | нет | `[]` | — | элементов ≤ 100 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonCalculatorRoiRequest

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCalculatorRoiRequest.values` | [OzonCalculatorValues-Input](11-dto-field-dictionary.md#ozoncalculatorvalues-input) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorRoiRequest.edits` | массив [OzonCalculatorEdit](11-dto-field-dictionary.md#ozoncalculatoredit) | нет | нет | `[]` | — | элементов ≤ 100 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorRoiRequest.prices` | [OzonPriceCalculationRequest](11-dto-field-dictionary.md#ozonpricecalculationrequest) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorRoiRequest.roi` | `number` / `string` по regex | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonCalculatorRoiResult

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCalculatorRoiResult.values` | [OzonCalculatorValues-Output](11-dto-field-dictionary.md#ozoncalculatorvalues-output) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorRoiResult.prices` | [OzonPriceCalculation-Output](11-dto-field-dictionary.md#ozonpricecalculation-output) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonCalculatorTarget

`"roi"` / `"margin"` / `"margin_percent"`

## OzonCalculatorTargetRequest

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCalculatorTargetRequest.values` | [OzonCalculatorValues-Input](11-dto-field-dictionary.md#ozoncalculatorvalues-input) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorTargetRequest.edits` | массив [OzonCalculatorEdit](11-dto-field-dictionary.md#ozoncalculatoredit) | нет | нет | `[]` | — | элементов ≤ 100 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorTargetRequest.prices` | [OzonPriceCalculationRequest](11-dto-field-dictionary.md#ozonpricecalculationrequest) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorTargetRequest.target` | [OzonCalculatorTarget](11-dto-field-dictionary.md#ozoncalculatortarget) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorTargetRequest.value` | `number` / `string` по regex | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonCalculatorValues-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCalculatorValues-Input.advertising_week` | [OzonCalculatorAdvertisingWeek-Input](11-dto-field-dictionary.md#ozoncalculatoradvertisingweek-input) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.other_spend` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.other_drr` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.other_breakdown` | массив [OzonCalculatorOtherExpense-Input](11-dto-field-dictionary.md#ozoncalculatorotherexpense-input) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.orders_count` | `number` / `string` по regex / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonCalculatorValues-Input.commission_amount` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.logistics_amount` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.new_product_costs` | [OzonNewProductCosts-Input](11-dto-field-dictionary.md#ozonnewproductcosts-input) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.new_logistics_overrides` | [LogisticsScenario-Input](11-dto-field-dictionary.md#logisticsscenario-input) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.new_logistics_estimate` | [OzonNewLogisticsEstimate-Input](11-dto-field-dictionary.md#ozonnewlogisticsestimate-input) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.advertising_amount` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.advertising_manual` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.result` | [OzonMarginResult-Input](11-dto-field-dictionary.md#ozonmarginresult-input) | нет | нет | `{"missing":[]}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorValues-Input.seller_price` | `number` / `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonCalculatorValues-Input.buyer_price` | `number` / `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonCalculatorValues-Input.wallet_price` | `number` / `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonCalculatorValues-Input.turnover` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.buyout_percent` | `number` / `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCalculatorValues-Input.click_spend` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.click_drr` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.order_spend` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.order_drr` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.total_drr` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.total_drr_manual` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.purchase` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.fulfillment` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.storage_amount` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.storage_manual` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.acquiring_percent` | `number` / `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCalculatorValues-Input.acquiring_amount` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.team_percent` | `number` / `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCalculatorValues-Input.team_amount` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.unallocated_percent` | `number` / `string` по regex / `null` | нет | да | `"0"` | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCalculatorValues-Input.unallocated_amount` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.vat_percent` | `number` / `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCalculatorValues-Input.vat_amount` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.usn_percent` | `number` / `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCalculatorValues-Input.usn_amount` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Input.click_basis` | [OzonScenarioBasis](11-dto-field-dictionary.md#ozonscenariobasis) | нет | нет | `"amount"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorValues-Input.order_basis` | [OzonScenarioBasis](11-dto-field-dictionary.md#ozonscenariobasis) | нет | нет | `"amount"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorValues-Input.acquiring_basis` | [OzonScenarioBasis](11-dto-field-dictionary.md#ozonscenariobasis) | нет | нет | `"percent"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorValues-Input.team_basis` | [OzonScenarioBasis](11-dto-field-dictionary.md#ozonscenariobasis) | нет | нет | `"percent"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorValues-Input.unallocated_basis` | [OzonScenarioBasis](11-dto-field-dictionary.md#ozonscenariobasis) | нет | нет | `"percent"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorValues-Input.vat_basis` | [OzonScenarioBasis](11-dto-field-dictionary.md#ozonscenariobasis) | нет | нет | `"percent"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorValues-Input.usn_basis` | [OzonScenarioBasis](11-dto-field-dictionary.md#ozonscenariobasis) | нет | нет | `"percent"` | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonCalculatorValues-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCalculatorValues-Output.advertising_week` | [OzonCalculatorAdvertisingWeek-Output](11-dto-field-dictionary.md#ozoncalculatoradvertisingweek-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.other_spend` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.other_drr` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.other_breakdown` | массив [OzonCalculatorOtherExpense-Output](11-dto-field-dictionary.md#ozoncalculatorotherexpense-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.orders_count` | `string` по regex / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonCalculatorValues-Output.commission_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.logistics_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.new_product_costs` | [OzonNewProductCosts-Output](11-dto-field-dictionary.md#ozonnewproductcosts-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.new_logistics_overrides` | [LogisticsScenario-Output](11-dto-field-dictionary.md#logisticsscenario-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.new_logistics_estimate` | [OzonNewLogisticsEstimate-Output](11-dto-field-dictionary.md#ozonnewlogisticsestimate-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.advertising_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.advertising_manual` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.result` | [OzonMarginResult-Output](11-dto-field-dictionary.md#ozonmarginresult-output) | нет | нет | `{"missing":[]}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorValues-Output.seller_price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonCalculatorValues-Output.buyer_price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonCalculatorValues-Output.wallet_price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonCalculatorValues-Output.turnover` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.buyout_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCalculatorValues-Output.click_spend` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.click_drr` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.order_spend` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.order_drr` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.total_drr` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.total_drr_manual` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.purchase` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.fulfillment` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.storage_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.storage_manual` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.acquiring_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCalculatorValues-Output.acquiring_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.team_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCalculatorValues-Output.team_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.unallocated_percent` | `string` по regex / `null` | нет | да | `"0"` | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCalculatorValues-Output.unallocated_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.vat_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCalculatorValues-Output.vat_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.usn_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCalculatorValues-Output.usn_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCalculatorValues-Output.click_basis` | [OzonScenarioBasis](11-dto-field-dictionary.md#ozonscenariobasis) | нет | нет | `"amount"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorValues-Output.order_basis` | [OzonScenarioBasis](11-dto-field-dictionary.md#ozonscenariobasis) | нет | нет | `"amount"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorValues-Output.acquiring_basis` | [OzonScenarioBasis](11-dto-field-dictionary.md#ozonscenariobasis) | нет | нет | `"percent"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorValues-Output.team_basis` | [OzonScenarioBasis](11-dto-field-dictionary.md#ozonscenariobasis) | нет | нет | `"percent"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorValues-Output.unallocated_basis` | [OzonScenarioBasis](11-dto-field-dictionary.md#ozonscenariobasis) | нет | нет | `"percent"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorValues-Output.vat_basis` | [OzonScenarioBasis](11-dto-field-dictionary.md#ozonscenariobasis) | нет | нет | `"percent"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCalculatorValues-Output.usn_basis` | [OzonScenarioBasis](11-dto-field-dictionary.md#ozonscenariobasis) | нет | нет | `"percent"` | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonCategorySelection

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCategorySelection.category_id` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCategorySelection.category_name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCategorySelection.type_id` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCategorySelection.type_name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCategorySelection.tariff_id` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCategorySelection.received_at` | `string (date-time)` | да | нет | — | календарь | — | Момент получения данного наблюдения или справочных сведений |

Неизвестные свойства запрещены схемой.

## OzonChartSettings

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonChartSettings.order` | массив `"orders_count"` / `"sales_units"` / `"card_views"` / `"total_views"` / `"carts"` / `"search_position"` / `"cart_conversion"` / `"advertising_rub"` / `"ad_ctr"` / `"margin_percent"` / `"planned_margin"` / `"supplier_price"` / `"order_price"` / `"coinvest_percent"` / `"price_with_spp_rub"` / `"margin_rub"` / `"stock_units"` / `"drr_percent"` / `"previous_orders"` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonChartSettings.visible` | массив `"orders_count"` / `"sales_units"` / `"card_views"` / `"total_views"` / `"carts"` / `"search_position"` / `"cart_conversion"` / `"advertising_rub"` / `"ad_ctr"` / `"margin_percent"` / `"planned_margin"` / `"supplier_price"` / `"order_price"` / `"coinvest_percent"` / `"price_with_spp_rub"` / `"margin_rub"` / `"stock_units"` / `"drr_percent"` / `"previous_orders"` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonChartSettings.days` | [OzonHistoryPeriod](11-dto-field-dictionary.md#ozonhistoryperiod) | нет | нет | `14` | — | — | Вложенный объект по ссылке на DTO |
| `OzonChartSettings.enabled` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonCommissionCalculation

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCommissionCalculation.price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonCommissionCalculation.percent` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCommissionCalculation.amount` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |

Неизвестные свойства запрещены схемой.

## OzonCommissionData

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCommissionData.percent` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCommissionData.received_at` | `string (date-time)` / `null` | нет | да | — | — | — | Момент получения данного наблюдения или справочных сведений |
| `OzonCommissionData.attempted_at` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCommissionData.source` | [OzonPriceSource](11-dto-field-dictionary.md#ozonpricesource) | нет | нет | `"/v5/product/info/prices"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCommissionData.state` | [OzonCommissionState](11-dto-field-dictionary.md#ozoncommissionstate) | нет | нет | `"missing"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonCommissionData.price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonCommissionData.amount` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonCommissionData.stale` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonCommissionInput

`"percent"` / `"amount"`

## OzonCommissionRequest

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCommissionRequest.price` | `number` / `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonCommissionRequest.percent` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCommissionRequest.amount` | `number` / `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonCommissionRequest.source` | [OzonCommissionInput](11-dto-field-dictionary.md#ozoncommissioninput) | нет | нет | `"percent"` | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonCommissionState

`"available"` / `"missing"` / `"error"`

## OzonCoverage

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCoverage.dates` | массив `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCoverage.days` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCoverage.expected_days` | `integer` | да | нет | — | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonCoverage.complete` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCoverage.missing_dates` | массив `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCoverage.partial_dates` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCoverage.stale` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonCurrentEconomics

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonCurrentEconomics.turnover` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCurrentEconomics.turnover_coverage` | [OzonCoverage](11-dto-field-dictionary.md#ozoncoverage) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCurrentEconomics.margin` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCurrentEconomics.roi` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCurrentEconomics.orders` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCurrentEconomics.buyout_percent` | `number` / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonCurrentEconomics.advertising_spend` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCurrentEconomics.period_to` | `string` / `null` | нет | да | — | — | — | Последний день включительного периода, календарная дата |
| `OzonCurrentEconomics.day_profit` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCurrentEconomics.expected_buyouts` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCurrentEconomics.day_purchase_value` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCurrentEconomics.purchase_value` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCurrentEconomics.complete` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCurrentEconomics.daily_complete` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonCurrentEconomics.calculation` | [OzonMarginDay](11-dto-field-dictionary.md#ozonmarginday) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonDataIssue

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonDataIssue.code` | [OzonDataIssueCode](11-dto-field-dictionary.md#ozondataissuecode) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonDataIssue.source` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonDataIssue.field` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonDataIssue.detail` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonDataIssueCode

`"stock_missing"` / `"stock_partial"` / `"source_error"` / `"reputation_missing"` / `"source_missing"` / `"source_field_missing"` / `"inbound_missing"` / `"turnover_unavailable"` / `"orders_unavailable"` / `"advertising_unavailable"`

## OzonDrrMetrics

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonDrrMetrics.buyout` | [OzonEffectiveBuyout](11-dto-field-dictionary.md#ozoneffectivebuyout) | нет | нет | `{"default_applied":false,"state":"missing","stale":false,"unknown_cancelled":0}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonDrrMetrics.turnover` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonDrrMetrics.spend` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonDrrMetrics.received` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonDrrMetrics.cancelled` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonDrrMetrics.buyout_percent` | `number` / `null` | да | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonDrrMetrics.drr` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonDrrMetrics.coverage` | [OzonCoverage](11-dto-field-dictionary.md#ozoncoverage) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonDrrMetrics.updated_at` | `string (date-time)` / `null` | да | да | — | — | — | Время изменения конкретной записи или публикации, когда поле предусмотрено |

Неизвестные свойства запрещены схемой.

## OzonEffectiveBuyout

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonEffectiveBuyout.percent` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonEffectiveBuyout.actual_percent` | `number` / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonEffectiveBuyout.default_applied` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonEffectiveBuyout.state` | [OzonBuyoutState](11-dto-field-dictionary.md#ozonbuyoutstate) | нет | нет | `"missing"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonEffectiveBuyout.stale` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonEffectiveBuyout.error` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonEffectiveBuyout.period_from` | `string (date)` / `null` | нет | да | — | — | — | Первый день включительного периода, календарная дата |
| `OzonEffectiveBuyout.period_to` | `string (date)` / `null` | нет | да | — | — | — | Последний день включительного периода, календарная дата |
| `OzonEffectiveBuyout.observed_at` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonEffectiveBuyout.received` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonEffectiveBuyout.cancelled` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonEffectiveBuyout.unknown_cancelled` | `integer` | нет | нет | `0` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonEffectiveBuyout.returned` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonEffectiveBuyout.retained` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonEffectiveParameters

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonEffectiveParameters.target_drr_percent` | `number` | да | нет | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonEffectiveParameters.target_roi_percent` | `number` | да | нет | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonEffectiveParameters.expenses` | [OzonCabinetExpenses](11-dto-field-dictionary.md#ozoncabinetexpenses) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonEffectiveParameters.buyout` | [OzonEffectiveBuyout](11-dto-field-dictionary.md#ozoneffectivebuyout) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonFboLocality

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonFboLocality.period` | [LogisticsPeriod](11-dto-field-dictionary.md#logisticsperiod) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonFboLocality.local` | `integer` | нет | нет | `0` | — | ≥ 0.0 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonFboLocality.nonlocal_count` | `integer` | нет | нет | `0` | — | ≥ 0.0 | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonFboLocality.unknown` | `integer` | нет | нет | `0` | — | ≥ 0.0 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonFboLocality.covered_days` | `integer` | нет | нет | `0` | дни | ≥ 0.0 | Дни или календарная дата в контексте соответствующего блока |

Неизвестные свойства запрещены схемой.

## OzonFilterResult

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonFilterResult.ok` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonFilterResult.filters` | [OzonReportFilters](11-dto-field-dictionary.md#ozonreportfilters) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonFilterResult.category_unavailable_stores` | массив `string` | нет | нет | `[]` | — | — | Магазины, для которых категории неполны из-за недоступности источника |

Неизвестные свойства запрещены схемой.

## OzonFulfillmentBalance

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonFulfillmentBalance.name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonFulfillmentBalance.quantity` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonGoalSettings

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonGoalSettings.ok` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonGoalSettings.revision` | `integer` | да | нет | — | — | — | Версия сохранённого состояния для оптимистической проверки записи |
| `OzonGoalSettings.values` | [OzonCabinetGoals](11-dto-field-dictionary.md#ozoncabinetgoals) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonGoalSettingsChange

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonGoalSettingsChange.target_drr_percent` | `number` | нет | нет | `0` | % по шкале поля | ≥ 0.0, ≤ 100.0 | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonGoalSettingsChange.target_roi_percent` | `number` | нет | нет | `50` | % по шкале поля | ≥ 0.0, ≤ 1000000.0 | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonGoalSettingsChange.target_roi_by_code` | словарь значений `number` / `null` | нет | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonGoalSettingsChange.revision` | `integer` | да | нет | — | — | ≥ 0.0 | Версия сохранённого состояния для оптимистической проверки записи |

Неизвестные свойства запрещены схемой.

## OzonHistory

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonHistory.today` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonHistory.period_from` | `string (date)` | да | нет | — | календарь | — | Первый день включительного периода, календарная дата |
| `OzonHistory.period_to` | `string (date)` | да | нет | — | календарь | — | Последний день включительного периода, календарная дата |
| `OzonHistory.days` | массив [OzonHistoryDay](11-dto-field-dictionary.md#ozonhistoryday) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonHistoryDay

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonHistoryDay.buyout` | [OzonEffectiveBuyout](11-dto-field-dictionary.md#ozoneffectivebuyout) | нет | нет | `{"default_applied":false,"state":"missing","stale":false,"unknown_cancelled":0}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonHistoryDay.date` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonHistoryDay.orders_count` | `integer` / `null` | да | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonHistoryDay.turnover_rub` | `string` по regex / `null` | да | да | — | ₽ | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonHistoryDay.advertising_rub` | `string` по regex / `null` | да | да | — | ₽ | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonHistoryDay.drr_percent` | `number` / `null` | да | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonHistoryDay.buyout_percent` | `number` / `null` | да | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonHistoryDay.stock_units` | `integer` / `null` | да | да | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonHistoryDay.fbo_units` | `integer` / `null` | да | да | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonHistoryDay.fbs_units` | `integer` / `null` | да | да | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonHistoryDay.fulfillment_units` | `integer` / `null` | да | да | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonHistoryDay.price_with_spp_rub` | `string` по regex / `null` | да | да | — | ₽ | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonHistoryDay.margin_rub` | `string` по regex / `null` | нет | да | — | ₽ | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonHistoryDay.margin_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonHistoryDay.sales_units` | `integer` / `null` | нет | да | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonHistoryDay.carts` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonHistoryDay.card_views` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonHistoryDay.total_views` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonHistoryDay.search_position` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonHistoryDay.cart_conversion` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonHistoryDay.ad_ctr` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonHistoryDay.supplier_price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonHistoryDay.order_price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonHistoryDay.coinvest_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonHistoryDay.partial_fields` | массив [OzonHistoryField](11-dto-field-dictionary.md#ozonhistoryfield) | нет | нет | `[]` | — | — | Названия полей с неполным покрытием источника |
| `OzonHistoryDay.stale_fields` | массив [OzonHistoryField](11-dto-field-dictionary.md#ozonhistoryfield) | нет | нет | `[]` | — | — | Названия полей, отмеченных сервером как устаревшие |

Неизвестные свойства запрещены схемой.

## OzonHistoryField

`"funnel"` / `"ad_ctr"` / `"orders"` / `"stock"` / `"margin"` / `"ads"` / `"drr"` / `"price"`

## OzonHistoryPeriod

`7` / `14` / `30`

## OzonHourlyD

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonHourlyD.hour` | `integer` | да | нет | — | — | ≥ 0.0, < 24.0 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonHourlyD.value` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonListAdvertising

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonListAdvertising.drr` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListAdvertising.spend` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListAdvertising.ctr` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListAdvertising.cpc` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListAdvertising.click_spend` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListAdvertising.impressions` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListAdvertising.clicks` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListAdvertising.coverage` | [OzonListCoverage](11-dto-field-dictionary.md#ozonlistcoverage) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListAdvertising.traffic_coverage` | [OzonListCoverage](11-dto-field-dictionary.md#ozonlistcoverage) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListAdvertising.drr_coverage` | [OzonListCoverage](11-dto-field-dictionary.md#ozonlistcoverage) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListAdvertising.drr_basis` | [OzonListDrr](11-dto-field-dictionary.md#ozonlistdrr) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListAdvertising.spend_summary` | [OzonListSpend](11-dto-field-dictionary.md#ozonlistspend) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonListBuyout

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonListBuyout.default_applied` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListBuyout.stale` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListBuyout.period_from` | `string (date)` / `null` | да | да | — | — | — | Первый день включительного периода, календарная дата |
| `OzonListBuyout.period_to` | `string (date)` / `null` | да | да | — | — | — | Последний день включительного периода, календарная дата |

Неизвестные свойства запрещены схемой.

## OzonListCoverage

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonListCoverage.days` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListCoverage.expected_days` | `integer` | да | нет | — | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonListCoverage.complete` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListCoverage.stale` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonListCurrentEconomics

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonListCurrentEconomics.turnover` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListCurrentEconomics.turnover_coverage` | [OzonListCoverage](11-dto-field-dictionary.md#ozonlistcoverage) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListCurrentEconomics.margin` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListCurrentEconomics.roi` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListCurrentEconomics.orders` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListCurrentEconomics.day_profit` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListCurrentEconomics.expected_buyouts` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListCurrentEconomics.day_purchase_value` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListCurrentEconomics.purchase_value` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListCurrentEconomics.buyout_percent` | `number` / `null` | да | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonListCurrentEconomics.advertising_spend` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListCurrentEconomics.period_to` | `string` / `null` | да | да | — | — | — | Последний день включительного периода, календарная дата |
| `OzonListCurrentEconomics.complete` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListCurrentEconomics.daily_complete` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListCurrentEconomics.calculation` | [OzonListMarginDay](11-dto-field-dictionary.md#ozonlistmarginday) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonListDiagnosticDays

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonListDiagnosticDays.days` | массив `string (date)` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListDiagnosticDays.missing` | массив `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListDiagnosticDays.issues` | массив `string` | да | нет | — | — | — | Причины и статусы доступности в контексте данной модели |

Неизвестные свойства запрещены схемой.

## OzonListDrr

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonListDrr.turnover` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListDrr.spend` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListDrr.buyout_percent` | `number` / `null` | да | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonListDrr.buyout` | [OzonListBuyout](11-dto-field-dictionary.md#ozonlistbuyout) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonListDrr.drr` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListDrr.coverage` | [OzonListCoverage](11-dto-field-dictionary.md#ozonlistcoverage) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonListMarginCoverage

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonListMarginCoverage.days` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListMarginCoverage.expected_days` | `integer` | да | нет | — | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonListMarginCoverage.complete` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListMarginCoverage.stale` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListMarginCoverage.missing_dates` | массив `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonListMarginDay

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonListMarginDay.day` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListMarginDay.missing` | массив `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListMarginDay.issues` | массив `string` | да | нет | — | — | — | Причины и статусы доступности в контексте данной модели |

Неизвестные свойства запрещены схемой.

## OzonListPeriodEconomics

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonListPeriodEconomics.period_from` | `string` | да | нет | — | — | — | Первый день включительного периода, календарная дата |
| `OzonListPeriodEconomics.period_to` | `string` | да | нет | — | — | — | Последний день включительного периода, календарная дата |
| `OzonListPeriodEconomics.turnover` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListPeriodEconomics.margin` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListPeriodEconomics.roi` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListPeriodEconomics.complete` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListPeriodEconomics.turnover_coverage` | [OzonListCoverage](11-dto-field-dictionary.md#ozonlistcoverage) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListPeriodEconomics.margin_coverage` | [OzonListMarginCoverage](11-dto-field-dictionary.md#ozonlistmargincoverage) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListPeriodEconomics.roi_coverage` | [OzonListMarginCoverage](11-dto-field-dictionary.md#ozonlistmargincoverage) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListPeriodEconomics.purchase_value` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListPeriodEconomics.roi_purchase_value` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListPeriodEconomics.diagnostic_days` | массив [OzonListDiagnosticDays](11-dto-field-dictionary.md#ozonlistdiagnosticdays) | да | нет | — | дни | — | Дни или календарная дата в контексте соответствующего блока |

Неизвестные свойства запрещены схемой.

## OzonListPrice

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonListPrice.current` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListPrice.with_spp` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonListSpend

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonListSpend.amount` | `string` по regex / `null` | да | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonListSpend.complete` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListSpend.stale` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonListStock

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonListStock.total` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListStock.fbs` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListStock.fbo` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListStock.fulfillment` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListStock.fulfillment_locations` | массив [OzonFulfillmentBalance](11-dto-field-dictionary.md#ozonfulfillmentbalance) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListStock.inbound` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListStock.inbound_partial` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListStock.inbound_state` | [InboundAvailability](11-dto-field-dictionary.md#inboundavailability) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonListStock.days` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListStock.state` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListStock.period_days` | `integer` | да | нет | — | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonListStock.orders_21d` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListStock.average_daily_orders` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonListStock.coverage` | [OzonListCoverage](11-dto-field-dictionary.md#ozonlistcoverage) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonLogisticsPart

`"forward"` / `"reverse"` / `"handling"` / `"last_mile"` / `"extra"`

## OzonLogisticsState

`"available"` / `"missing"` / `"insufficient"` / `"partial"`

## OzonMarginDay

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonMarginDay.day` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginDay.inputs` | [OzonMarginInputs](11-dto-field-dictionary.md#ozonmargininputs) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonMarginDay.margin` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginDay.profit` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginDay.margin_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonMarginDay.expected_buyouts` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginDay.purchase_value` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginDay.orders` | `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginDay.advertising_spend` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginDay.buyout_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonMarginDay.roi` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginDay.missing` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginDay.issues` | массив `string` | нет | нет | `[]` | — | — | Причины и статусы доступности в контексте данной модели |

Неизвестные свойства запрещены схемой.

## OzonMarginInputs

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonMarginInputs.seller_price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonMarginInputs.purchase` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginInputs.fulfillment` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginInputs.commission_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginInputs.logistics_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginInputs.storage_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginInputs.advertising_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginInputs.acquiring_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginInputs.team_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginInputs.unallocated_amount` | `string` по regex / `null` | нет | да | `"0"` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginInputs.vat_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginInputs.usn_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonMarginResult-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonMarginResult-Input.margin` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginResult-Input.margin_percent` | `number` / `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonMarginResult-Input.roi` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginResult-Input.missing` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonMarginResult-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonMarginResult-Output.margin` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginResult-Output.margin_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonMarginResult-Output.roi` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonMarginResult-Output.missing` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonNewLogisticsEstimate-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonNewLogisticsEstimate-Input.inputs` | [LogisticsInputs-Input](11-dto-field-dictionary.md#logisticsinputs-input) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonNewLogisticsEstimate-Input.total` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewLogisticsEstimate-Input.modeled` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewLogisticsEstimate-Input.local_tariff` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewLogisticsEstimate-Input.nonlocal_tariff` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewLogisticsEstimate-Input.upper_l` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewLogisticsEstimate-Input.price_limit` | `number` / `string` по regex | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewLogisticsEstimate-Input.up_to_price_limit` | `boolean` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonNewLogisticsEstimate-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonNewLogisticsEstimate-Output.inputs` | [LogisticsInputs-Output](11-dto-field-dictionary.md#logisticsinputs-output) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonNewLogisticsEstimate-Output.total` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewLogisticsEstimate-Output.modeled` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewLogisticsEstimate-Output.local_tariff` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewLogisticsEstimate-Output.nonlocal_tariff` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewLogisticsEstimate-Output.upper_l` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewLogisticsEstimate-Output.price_limit` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewLogisticsEstimate-Output.up_to_price_limit` | `boolean` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonNewLogisticsSource-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonNewLogisticsSource-Input.volume_l` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewLogisticsSource-Input.locality` | [OzonFboLocality](11-dto-field-dictionary.md#ozonfbolocality) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonNewLogisticsSource-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonNewLogisticsSource-Output.volume_l` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewLogisticsSource-Output.locality` | [OzonFboLocality](11-dto-field-dictionary.md#ozonfbolocality) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonNewProductCosts-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonNewProductCosts-Input.logistics` | [OzonNewLogisticsSource-Input](11-dto-field-dictionary.md#ozonnewlogisticssource-input) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewProductCosts-Input.storage` | [OzonNewStorageEstimate-Input](11-dto-field-dictionary.md#ozonnewstorageestimate-input) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonNewProductCosts-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonNewProductCosts-Output.logistics` | [OzonNewLogisticsSource-Output](11-dto-field-dictionary.md#ozonnewlogisticssource-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewProductCosts-Output.storage` | [OzonNewStorageEstimate-Output](11-dto-field-dictionary.md#ozonnewstorageestimate-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonNewStorageEstimate-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonNewStorageEstimate-Input.period` | [StoragePeriod](11-dto-field-dictionary.md#storageperiod) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonNewStorageEstimate-Input.expenses` | `number` / `string` по regex | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewStorageEstimate-Input.retained_units` | `integer` | да | нет | — | шт. | > 0.0 | Количество по области данной записи. Источник и период наследуются от родительского блока |

Неизвестные свойства запрещены схемой.

## OzonNewStorageEstimate-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonNewStorageEstimate-Output.period` | [StoragePeriod](11-dto-field-dictionary.md#storageperiod) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonNewStorageEstimate-Output.expenses` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewStorageEstimate-Output.retained_units` | `integer` | да | нет | — | шт. | > 0.0 | Количество по области данной записи. Источник и период наследуются от родительского блока |

Неизвестные свойства запрещены схемой.

## OzonNewness

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonNewness.first_order_day` | `string (date)` / `null` | нет | да | — | — | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonNewness.first_stock_day` | `string (date)` / `null` | нет | да | — | — | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonNewness.observed_since` | `string (date)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonNewness.observed_days` | `integer` / `null` | нет | да | — | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonNewness.is_new` | `boolean` / `null` | нет | да | — | — | — | Признак, определённый сервером для соответствующего состояния |
| `OzonNewness.threshold_days` | `integer` | нет | нет | `21` | дни | — | Дни или календарная дата в контексте соответствующего блока |

Неизвестные свойства запрещены схемой.

## OzonPeriodEconomics

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPeriodEconomics.turnover` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPeriodEconomics.turnover_coverage` | [OzonCoverage](11-dto-field-dictionary.md#ozoncoverage) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPeriodEconomics.margin` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPeriodEconomics.roi` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPeriodEconomics.period_from` | `string` | да | нет | — | — | — | Первый день включительного периода, календарная дата |
| `OzonPeriodEconomics.period_to` | `string` | да | нет | — | — | — | Последний день включительного периода, календарная дата |
| `OzonPeriodEconomics.margin_coverage` | [OzonCoverage](11-dto-field-dictionary.md#ozoncoverage) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPeriodEconomics.roi_coverage` | [OzonCoverage](11-dto-field-dictionary.md#ozoncoverage) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPeriodEconomics.complete` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPeriodEconomics.purchase_value` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPeriodEconomics.roi_purchase_value` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPeriodEconomics.daily` | массив [OzonMarginDay](11-dto-field-dictionary.md#ozonmarginday) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonPriceCalculation-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPriceCalculation-Input.base_price` | `number` / `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPriceCalculation-Input.seller_price` | `number` / `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPriceCalculation-Input.black_price` | `number` / `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPriceCalculation-Input.green_price` | `number` / `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPriceCalculation-Input.action_discount_percent` | `number` / `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonPriceCalculation-Input.spp_percent` | `number` / `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonPriceCalculation-Input.wallet_percent` | `number` / `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonPriceCalculation-Input.commission_percent` | `number` / `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonPriceCalculation-Input.commission_amount` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceCalculation-Input.regular_commission_percent` | `number` / `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonPriceCalculation-Input.commission_mode` | [OzonCalculatorCommissionMode](11-dto-field-dictionary.md#ozoncalculatorcommissionmode) | нет | нет | `"automatic"` | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonPriceCalculation-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPriceCalculation-Output.base_price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPriceCalculation-Output.seller_price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPriceCalculation-Output.black_price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPriceCalculation-Output.green_price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPriceCalculation-Output.action_discount_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonPriceCalculation-Output.spp_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonPriceCalculation-Output.wallet_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonPriceCalculation-Output.commission_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonPriceCalculation-Output.commission_amount` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceCalculation-Output.regular_commission_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonPriceCalculation-Output.commission_mode` | [OzonCalculatorCommissionMode](11-dto-field-dictionary.md#ozoncalculatorcommissionmode) | нет | нет | `"automatic"` | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonPriceCalculationRequest

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPriceCalculationRequest.values` | [OzonPriceCalculation-Input](11-dto-field-dictionary.md#ozonpricecalculation-input) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPriceCalculationRequest.initialize` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceCalculationRequest.tariff_id` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceCalculationRequest.product_tariff_id` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceCalculationRequest.edits` | массив [OzonPriceEdit](11-dto-field-dictionary.md#ozonpriceedit) | нет | нет | `[]` | — | элементов ≤ 64 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonPriceCalculatorField

`"base_price"` / `"seller_price"` / `"black_price"` / `"green_price"` / `"spp_percent"` / `"wallet_percent"` / `"commission_percent"` / `"commission_amount"`

## OzonPriceChangeConfirm

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPriceChangeConfirm.confirmed` | `true` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonPriceChangeError

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPriceChangeError.code` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangeError.message` | `string` | нет | нет | `""` | — | длина ≤ 1000 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

## OzonPriceChangeEvidence

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPriceChangeEvidence.identity` | [OzonPriceChangeIdentity](11-dto-field-dictionary.md#ozonpricechangeidentity) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPriceChangeEvidence.prices` | [SellerPriceItem](11-dto-field-dictionary.md#sellerpriceitem) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPriceChangeEvidence.promotions` | [OzonPromotions](11-dto-field-dictionary.md#ozonpromotions) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPriceChangeEvidence.received_at` | `string (date-time)` | да | нет | — | календарь | — | Момент получения данного наблюдения или справочных сведений |

Неизвестные свойства запрещены схемой.

## OzonPriceChangeHistory

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPriceChangeHistory.items` | массив [OzonPriceChangeView](11-dto-field-dictionary.md#ozonpricechangeview) | да | нет | — | — | — | Коллекция элементов в порядке, заданном операцией |

Неизвестные свойства запрещены схемой.

## OzonPriceChangeIdentity

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPriceChangeIdentity.id` | `integer` | да | нет | — | — | > 0.0 | Технический идентификатор соответствующей записи или объекта DTO |
| `OzonPriceChangeIdentity.offer_id` | `string` | да | нет | — | — | длина ≥ 1 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangeIdentity.name` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangeIdentity.stocks` | [OzonPriceChangeStocks](11-dto-field-dictionary.md#ozonpricechangestocks) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangeIdentity.is_archived` | `boolean` / `null` | нет | да | — | — | — | Признак, определённый сервером для соответствующего состояния |
| `OzonPriceChangeIdentity.is_autoarchived` | `boolean` / `null` | нет | да | — | — | — | Признак, определённый сервером для соответствующего состояния |

## OzonPriceChangeImpact

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPriceChangeImpact.action_id` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangeImpact.title` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangeImpact.current_status` | [OzonPromotionStatus](11-dto-field-dictionary.md#ozonpromotionstatus) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPriceChangeImpact.expected_participation` | `boolean` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonPriceChangeIssue

`"incomplete"` / `"price_unavailable"` / `"currency"` / `"min_price"` / `"old_price"` / `"quarantined"` / `"frozen"` / `"rate_limit"` / `"access_denied"` / `"unavailable"` / `"expired"` / `"changed"` / `"rejected"` / `"write_uncertain"` / `"verify_failed"` / `"interrupted"`

## OzonPriceChangePlan

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPriceChangePlan.price` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d{0,2}0*$` | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPriceChangePlan.previous_price` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPriceChangePlan.old_price` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPriceChangePlan.min_price` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPriceChangePlan.currency` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangePlan.prediction` | [OzonPriceCalculation-Output](11-dto-field-dictionary.md#ozonpricecalculation-output) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPriceChangePlan.impacts` | массив [OzonPriceChangeImpact](11-dto-field-dictionary.md#ozonpricechangeimpact) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangePlan.previous_prices` | [PriceValues](11-dto-field-dictionary.md#pricevalues) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonPriceChangeRequest

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPriceChangeRequest.store` | `string` | да | нет | — | — | длина ≥ 1 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangeRequest.article` | `string` | да | нет | — | — | длина ≥ 1 | Артикул продавца, сопоставляется в области кабинета |
| `OzonPriceChangeRequest.target_field` | [OzonPriceField](11-dto-field-dictionary.md#ozonpricefield) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPriceChangeRequest.target_price` | `number` / `string` по regex | да | нет | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |

Неизвестные свойства запрещены схемой.

## OzonPriceChangeState

`"prepared"` / `"blocked"` / `"checking"` / `"sending"` / `"verifying"` / `"uncertain"` / `"succeeded"` / `"rejected"` / `"changed"` / `"expired"` / `"unchanged"` / `"failed"`

## OzonPriceChangeStocks

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPriceChangeStocks.has_stock` | `boolean` / `null` | нет | да | — | — | — | Признак, определённый сервером для соответствующего состояния |

## OzonPriceChangeView

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPriceChangeView.id` | `string (uuid)` | да | нет | — | — | — | Технический идентификатор соответствующей записи или объекта DTO |
| `OzonPriceChangeView.store` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangeView.article` | `string` | да | нет | — | — | — | Артикул продавца, сопоставляется в области кабинета |
| `OzonPriceChangeView.state` | [OzonPriceChangeState](11-dto-field-dictionary.md#ozonpricechangestate) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPriceChangeView.target_field` | [OzonPriceField](11-dto-field-dictionary.md#ozonpricefield) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPriceChangeView.target_price` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d{0,2}0*$` | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPriceChangeView.user_name` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangeView.plan` | [OzonPriceChangePlan](11-dto-field-dictionary.md#ozonpricechangeplan) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangeView.observed` | [OzonPriceChangeEvidence](11-dto-field-dictionary.md#ozonpricechangeevidence) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangeView.issue` | [OzonPriceChangeIssue](11-dto-field-dictionary.md#ozonpricechangeissue) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangeView.errors` | массив [OzonPriceChangeError](11-dto-field-dictionary.md#ozonpricechangeerror) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangeView.refreshed` | [PriceValues](11-dto-field-dictionary.md#pricevalues) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangeView.sent_at` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangeView.created_at` | `string (date-time)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPriceChangeView.updated_at` | `string (date-time)` | да | нет | — | календарь | — | Время изменения конкретной записи или публикации, когда поле предусмотрено |
| `OzonPriceChangeView.expires_at` | `string (date-time)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonPriceEdit

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPriceEdit.field` | [OzonPriceCalculatorField](11-dto-field-dictionary.md#ozonpricecalculatorfield) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPriceEdit.value` | `number` / `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonPriceField

`"black_price"` / `"green_price"` / `"base_price"` / `"seller_price"`

## OzonPriceSource

`"/v5/product/info/prices"` / `"/v2/actions/products"` / `"/v2/actions/candidates"`

## OzonPriceState

`"available"` / `"missing"` / `"conflict"` / `"error"`

## OzonPrices

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPrices.black_price` | [PriceValue](11-dto-field-dictionary.md#pricevalue) | нет | нет | `{"action_ids":[],"state":"missing","stale":false}` | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPrices.green_price` | [PriceValue](11-dto-field-dictionary.md#pricevalue) | нет | нет | `{"action_ids":[],"state":"missing","stale":false}` | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPrices.base_price` | [PriceValue](11-dto-field-dictionary.md#pricevalue) | нет | нет | `{"action_ids":[],"state":"missing","stale":false}` | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPrices.seller_price` | [PriceValue](11-dto-field-dictionary.md#pricevalue) | нет | нет | `{"action_ids":[],"state":"missing","stale":false}` | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPrices.current` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPrices.with_spp` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPrices.with_wallet` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonProduct

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonProduct.id` | `string` | да | нет | — | — | — | Технический идентификатор соответствующей записи или объекта DTO |
| `OzonProduct.marketplace` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProduct.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `OzonProduct.store_name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProduct.article` | `string` | да | нет | — | — | — | Артикул продавца, сопоставляется в области кабинета |
| `OzonProduct.barcode` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProduct.name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProduct.image_url` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProduct.mp_sku` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProduct.mp_product_id` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProduct.rating` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProduct.reviews_count` | `integer` / `null` | да | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProduct.manager` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProduct.tag` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProduct.tag_data` | [OzonTag](11-dto-field-dictionary.md#ozontag) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonProduct.is_new` | `boolean` / `null` | да | да | — | — | — | Признак, определённый сервером для соответствующего состояния |
| `OzonProduct.sales_days` | `integer` / `null` | да | да | — | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonProduct.newness` | [OzonNewness](11-dto-field-dictionary.md#ozonnewness) | нет | нет | `{"threshold_days":21}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonProduct.price` | [OzonPrices](11-dto-field-dictionary.md#ozonprices) | да | нет | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonProduct.commission` | [OzonCommissionData](11-dto-field-dictionary.md#ozoncommissiondata) | нет | нет | `{"source":"/v5/product/info/prices","state":"missing","stale":false}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonProduct.logistics` | [LogisticsData](11-dto-field-dictionary.md#logisticsdata) | нет | нет | `{"stale":false}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonProduct.storage` | [StorageData](11-dto-field-dictionary.md#storagedata) | нет | нет | `{"stale":false}` | — | — | Вложенный объект по ссылке на DTO |
| `OzonProduct.cabinet` | [OzonEffectiveParameters](11-dto-field-dictionary.md#ozoneffectiveparameters) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProduct.current_economics` | [OzonCurrentEconomics](11-dto-field-dictionary.md#ozoncurrenteconomics) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonProduct.economics_7d` | [OzonPeriodEconomics](11-dto-field-dictionary.md#ozonperiodeconomics) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonProduct.advertising` | [OzonAdvertisingMetrics](11-dto-field-dictionary.md#ozonadvertisingmetrics) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonProduct.stock` | [OzonStockMetrics](11-dto-field-dictionary.md#ozonstockmetrics) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonProduct.details` | [OzonSourceDetails](11-dto-field-dictionary.md#ozonsourcedetails) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonProduct.history` | `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProduct.calculator` | [OzonCalculatorMetrics](11-dto-field-dictionary.md#ozoncalculatormetrics) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProduct.new_product_costs` | [OzonNewProductCosts-Output](11-dto-field-dictionary.md#ozonnewproductcosts-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProduct.data_issues` | массив [OzonDataIssue](11-dto-field-dictionary.md#ozondataissue) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonProductDetail

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonProductDetail.ok` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProductDetail.product` | [OzonProduct](11-dto-field-dictionary.md#ozonproduct) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonProductList

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonProductList.ok` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProductList.products` | массив [OzonProductListItem](11-dto-field-dictionary.md#ozonproductlistitem) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProductList.period_days` | `integer` | да | нет | — | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonProductList.period_from` | `string (date)` | да | нет | — | календарь | — | Первый день включительного периода, календарная дата |
| `OzonProductList.period_to` | `string (date)` | да | нет | — | календарь | — | Последний день включительного периода, календарная дата |
| `OzonProductList.period_mode` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProductList.last_complete_day` | `string (date)` | да | нет | — | календарь | — | Дни или календарная дата в контексте соответствующего блока |

Неизвестные свойства запрещены схемой.

## OzonProductListItem

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonProductListItem.id` | `string` | да | нет | — | — | — | Технический идентификатор соответствующей записи или объекта DTO |
| `OzonProductListItem.marketplace` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProductListItem.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `OzonProductListItem.store_name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProductListItem.article` | `string` | да | нет | — | — | — | Артикул продавца, сопоставляется в области кабинета |
| `OzonProductListItem.name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProductListItem.barcode` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProductListItem.image_url` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProductListItem.mp_sku` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProductListItem.mp_product_id` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProductListItem.rating` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProductListItem.reviews_count` | `integer` / `null` | да | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProductListItem.tag` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProductListItem.tag_data` | [OzonTag](11-dto-field-dictionary.md#ozontag) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonProductListItem.is_new` | `boolean` / `null` | да | да | — | — | — | Признак, определённый сервером для соответствующего состояния |
| `OzonProductListItem.sales_days` | `integer` / `null` | да | да | — | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonProductListItem.newness` | [OzonNewness](11-dto-field-dictionary.md#ozonnewness) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonProductListItem.price` | [OzonListPrice](11-dto-field-dictionary.md#ozonlistprice) | да | нет | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonProductListItem.current_economics` | [OzonListCurrentEconomics](11-dto-field-dictionary.md#ozonlistcurrenteconomics) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonProductListItem.economics_7d` | [OzonListPeriodEconomics](11-dto-field-dictionary.md#ozonlistperiodeconomics) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonProductListItem.advertising` | [OzonListAdvertising](11-dto-field-dictionary.md#ozonlistadvertising) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonProductListItem.stock` | [OzonListStock](11-dto-field-dictionary.md#ozonliststock) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonProductListItem.data_issues` | массив [OzonDataIssue](11-dto-field-dictionary.md#ozondataissue) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonProducts

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonProducts.advertising_unallocated` | массив [StoreAdvertisingBreakdown](11-dto-field-dictionary.md#storeadvertisingbreakdown) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProducts.ok` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProducts.products` | массив [OzonProduct](11-dto-field-dictionary.md#ozonproduct) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProducts.period_days` | `integer` | да | нет | — | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonProducts.period_from` | `string (date)` | да | нет | — | календарь | — | Первый день включительного периода, календарная дата |
| `OzonProducts.period_to` | `string (date)` | да | нет | — | календарь | — | Последний день включительного периода, календарная дата |
| `OzonProducts.period_mode` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProducts.last_complete_day` | `string (date)` | да | нет | — | календарь | — | Дни или календарная дата в контексте соответствующего блока |

Неизвестные свойства запрещены схемой.

## OzonProfitDay

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonProfitDay.date` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.orders_count` | `integer` / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProfitDay.net_orders_count` | `integer` / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProfitDay.buyout_percent` | `number` / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonProfitDay.expected_buyouts` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.retail_price` | `number` / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonProfitDay.purchase_price` | `number` / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonProfitDay.fulfillment_expense` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.commission_value` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.acquiring_value` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.team_commission_value` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.unallocated_value` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.vat_value` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.usn_value` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.logistics` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.storage` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.advertising_spend` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.advertising_per_unit` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.total_cost` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.net_profit` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.day_profit` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.day_purchase_value` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.available` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.complete` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.missing` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitDay.issues` | массив `string` | нет | нет | `[]` | — | — | Причины и статусы доступности в контексте данной модели |

Неизвестные свойства запрещены схемой.

## OzonProfitMetrics

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonProfitMetrics.orders_count` | `number` / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProfitMetrics.cancel_count` | `number` / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProfitMetrics.net_orders_count` | `number` / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProfitMetrics.orders_amount` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.cancel_amount` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.net_orders_amount` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.buyout_percent` | `number` / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonProfitMetrics.buyout_orders_count` | `number` / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProfitMetrics.expected_buyout_amount` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.stock` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.stock_fbs` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.stock_fbo` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.stock_fulfillment` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.stock_days` | `number` / `null` | нет | да | — | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonProfitMetrics.stock_average_daily_orders` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.impressions` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.clicks` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.ctr` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.cpc` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.click_spend` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.advertising_spend` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.drr` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.drr_spend` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.margin_orders_count` | `number` / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProfitMetrics.margin` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.purchase_value` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.roi_purchase_value` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.roi` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.margin_complete` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitMetrics.margin_missing_days` | массив `string (date)` | нет | нет | `[]` | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonProfitMetrics.margin_missing_days_count` | `integer` | нет | нет | `0` | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProfitMetrics.margin_expected_days` | `integer` | нет | нет | `0` | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonProfitMetrics.margin_available_days` | `integer` | нет | нет | `0` | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonProfitMetrics.unavailable_days` | массив `string (date)` | нет | нет | `[]` | дни | — | Дни или календарная дата в контексте соответствующего блока |

Неизвестные свойства запрещены схемой.

## OzonProfitReport

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonProfitReport.ok` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitReport.marketplace` | `string` | нет | нет | `"OZON"` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitReport.period_from` | `string (date)` | да | нет | — | календарь | — | Первый день включительного периода, календарная дата |
| `OzonProfitReport.period_to` | `string (date)` | да | нет | — | календарь | — | Последний день включительного периода, календарная дата |
| `OzonProfitReport.rows` | массив [OzonProfitRow](11-dto-field-dictionary.md#ozonprofitrow) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitReport.category_rows` | массив [OzonProfitRow](11-dto-field-dictionary.md#ozonprofitrow) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitReport.totals` | [OzonProfitMetrics](11-dto-field-dictionary.md#ozonprofitmetrics) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonProfitReport.filters` | [OzonReportFilters](11-dto-field-dictionary.md#ozonreportfilters) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonProfitReport.category_unavailable_stores` | массив `string` | нет | нет | `[]` | — | — | Магазины, для которых категории неполны из-за недоступности источника |
| `OzonProfitReport.group_by` | [OzonReportGroup](11-dto-field-dictionary.md#ozonreportgroup) | нет | нет | `"product"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonProfitReport.daily_details` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitReport.pagination` | [OzonReportPagination](11-dto-field-dictionary.md#ozonreportpagination) | нет | нет | `{"enabled":false,"page":1,"page_size":50,"total_count":0,"total_pages":1}` | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonProfitRow

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonProfitRow.orders_count` | `number` / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProfitRow.cancel_count` | `number` / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProfitRow.net_orders_count` | `number` / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProfitRow.orders_amount` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.cancel_amount` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.net_orders_amount` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.buyout_percent` | `number` / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonProfitRow.buyout_orders_count` | `number` / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProfitRow.expected_buyout_amount` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.stock` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.stock_fbs` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.stock_fbo` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.stock_fulfillment` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.stock_days` | `number` / `null` | нет | да | — | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonProfitRow.stock_average_daily_orders` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.impressions` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.clicks` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.ctr` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.cpc` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.click_spend` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.advertising_spend` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.drr` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.drr_spend` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.margin_orders_count` | `number` / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProfitRow.margin` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.purchase_value` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.roi_purchase_value` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.roi` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.margin_complete` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.margin_missing_days` | массив `string (date)` | нет | нет | `[]` | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonProfitRow.margin_missing_days_count` | `integer` | нет | нет | `0` | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProfitRow.margin_expected_days` | `integer` | нет | нет | `0` | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonProfitRow.margin_available_days` | `integer` | нет | нет | `0` | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonProfitRow.unavailable_days` | массив `string (date)` | нет | нет | `[]` | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonProfitRow.store_slug` | `string` | нет | нет | `""` | — | — | Канонический slug кабинета, часть идентичности товара |
| `OzonProfitRow.store_name` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.article` | `string` | нет | нет | `""` | — | — | Артикул продавца, сопоставляется в области кабинета |
| `OzonProfitRow.name` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.image_url` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.subject` | `string` | нет | нет | `""` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.manager` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.code` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.row_kind` | [OzonReportRowKind](11-dto-field-dictionary.md#ozonreportrowkind) | нет | нет | `"product"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonProfitRow.product_count` | `integer` | нет | нет | `1` | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProfitRow.stock_basis` | [OzonProfitStockBasis](11-dto-field-dictionary.md#ozonprofitstockbasis) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonProfitRow.daily_calculations` | массив [OzonProfitDay](11-dto-field-dictionary.md#ozonprofitday) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonProfitStockBasis

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonProfitStockBasis.period_from` | `string (date)` | да | нет | — | календарь | — | Первый день включительного периода, календарная дата |
| `OzonProfitStockBasis.period_to` | `string (date)` | да | нет | — | календарь | — | Последний день включительного периода, календарная дата |
| `OzonProfitStockBasis.period_days` | `integer` | да | нет | — | дни | ≥ 1.0 | Дни или календарная дата в контексте соответствующего блока |
| `OzonProfitStockBasis.orders_basis` | [OzonStockOrdersBasis](11-dto-field-dictionary.md#ozonstockordersbasis) | нет | нет | `"after_cancellations"` | — | — | Вложенный объект по ссылке на DTO |
| `OzonProfitStockBasis.orders_count` | `integer` / `null` | нет | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonProfitStockBasis.coverage` | [OzonCoverage](11-dto-field-dictionary.md#ozoncoverage) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonProfitStockBasis.current_day_partial` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonPromotionCalculation

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPromotionCalculation.result` | [OzonMarginResult-Output](11-dto-field-dictionary.md#ozonmarginresult-output) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPromotionCalculation.eligible` | `boolean` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPromotionCalculation.boost_percent` | `string` по regex / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |

Неизвестные свойства запрещены схемой.

## OzonPromotionCalculationRequest

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPromotionCalculationRequest.product` | [OzonActionProduct-Input](11-dto-field-dictionary.md#ozonactionproduct-input) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPromotionCalculationRequest.price` | `number` / `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPromotionCalculationRequest.currency` | `string` | да | нет | — | — | длина ≥ 1 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPromotionCalculationRequest.values` | [OzonCalculatorValues-Input](11-dto-field-dictionary.md#ozoncalculatorvalues-input) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPromotionCalculationRequest.prices` | [OzonPriceCalculationRequest](11-dto-field-dictionary.md#ozonpricecalculationrequest) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## OzonPromotionIssue

`"access_denied"` / `"unavailable"` / `"incomplete"` / `"timeout"`

## OzonPromotionItem

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPromotionItem.action` | [OzonAction](11-dto-field-dictionary.md#ozonaction) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPromotionItem.status` | [OzonPromotionStatus](11-dto-field-dictionary.md#ozonpromotionstatus) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPromotionItem.product` | [OzonActionProduct-Output](11-dto-field-dictionary.md#ozonactionproduct-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPromotionItem.issue` | [OzonPromotionIssue](11-dto-field-dictionary.md#ozonpromotionissue) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonPromotionMoney-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPromotionMoney-Input.amount` | `number` / `string` по regex | да | нет | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPromotionMoney-Input.currency` | `string` | да | нет | — | — | длина ≥ 1 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

## OzonPromotionMoney-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPromotionMoney-Output.amount` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonPromotionMoney-Output.currency` | `string` | да | нет | — | — | длина ≥ 1 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

## OzonPromotionStatus

`"participating"` / `"candidate"` / `"unknown"`

## OzonPromotionTableItem

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPromotionTableItem.action_id` | `integer` | да | нет | — | — | > 0.0 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPromotionTableItem.product` | [OzonActionProduct-Input](11-dto-field-dictionary.md#ozonactionproduct-input) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPromotionTableItem.price` | decimal | нет | да | null | валюта расчёта | > 0, до двух знаков после запятой | Цена для расчёта бустинга и экономики одной акции |

Неизвестные свойства запрещены схемой.

## OzonPromotionTableRequest

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPromotionTableRequest.items` | массив [OzonPromotionTableItem](11-dto-field-dictionary.md#ozonpromotiontableitem) | да | нет | — | — | элементов ≤ 100 | Коллекция элементов в порядке, заданном операцией |
| `OzonPromotionTableRequest.values` | [OzonCalculatorValues-Input](11-dto-field-dictionary.md#ozoncalculatorvalues-input) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPromotionTableRequest.prices` | [OzonPriceCalculationRequest](11-dto-field-dictionary.md#ozonpricecalculationrequest) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonPromotionTableRequest.currency` | `string` | да | нет | — | — | длина ≥ 1 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonPromotionTableRow

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPromotionTableRow.action_id` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPromotionTableRow.limit` | [OzonPromotionMoney-Output](11-dto-field-dictionary.md#ozonpromotionmoney-output) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPromotionTableRow.eligible` | `boolean` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPromotionTableRow.boost_percent` | `string` по regex / `null` | да | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonPromotionTableRow.result` | [OzonMarginResult-Output](11-dto-field-dictionary.md#ozonmarginresult-output) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPromotionTableRow.roi_at_limit` | `string` по regex / `null` | нет | да | — | % | — | ROI при максимальной цене входа конкретной акции. При отсутствии максимума или расчёта значение равно `null` |

Неизвестные свойства запрещены схемой.

## OzonPromotions

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonPromotions.product_id` | `integer` | да | нет | — | — | > 0.0 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPromotions.items` | массив [OzonPromotionItem](11-dto-field-dictionary.md#ozonpromotionitem) | да | нет | — | — | — | Коллекция элементов в порядке, заданном операцией |
| `OzonPromotions.complete` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonPromotions.checked_at` | `string (date-time)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonRelatedItem

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonRelatedItem.article` | `string` | да | нет | — | — | длина ≥ 1 | Артикул продавца, сопоставляется в области кабинета |
| `OzonRelatedItem.name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonRelatedItem.image_url` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonRelatedProducts

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonRelatedProducts.items` | массив [OzonRelatedItem](11-dto-field-dictionary.md#ozonrelateditem) | да | нет | — | — | — | Коллекция элементов в порядке, заданном операцией |
| `OzonRelatedProducts.complete` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonReportArticle

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonReportArticle.article` | `string` | да | нет | — | — | — | Артикул продавца, сопоставляется в области кабинета |
| `OzonReportArticle.name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonReportArticle.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `OzonReportArticle.store_name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonReportArticle.image_url` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonReportFilters

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonReportFilters.subjects` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonReportFilters.managers` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonReportFilters.articles` | массив [OzonReportArticle](11-dto-field-dictionary.md#ozonreportarticle) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonReportGroup

`"product"` / `"subject"`

## OzonReportPagination

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonReportPagination.enabled` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonReportPagination.page` | `integer` | нет | нет | `1` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonReportPagination.page_size` | `integer` | нет | нет | `50` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonReportPagination.total_count` | `integer` | нет | нет | `0` | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonReportPagination.total_pages` | `integer` | нет | нет | `1` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonReportRowKind

`"product"` / `"category"`

## OzonRoiCode

`"A"` / `"B"` / `"C"` / `"D"` / `"F"` / `"NEW"` / `"U"`

## OzonScenarioBasis

`"percent"` / `"amount"`

## OzonScenarioField

`"other_spend"` / `"orders_count"` / `"commission_amount"` / `"logistics_amount"` / `"advertising_amount"` / `"seller_price"` / `"buyer_price"` / `"wallet_price"` / `"turnover"` / `"buyout_percent"` / `"click_spend"` / `"click_drr"` / `"order_spend"` / `"order_drr"` / `"total_drr"` / `"purchase"` / `"fulfillment"` / `"storage_amount"` / `"acquiring_percent"` / `"acquiring_amount"` / `"team_percent"` / `"team_amount"` / `"unallocated_percent"` / `"unallocated_amount"` / `"vat_percent"` / `"vat_amount"` / `"usn_percent"` / `"usn_amount"`

## OzonSourceDetails

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonSourceDetails.purchase_cost` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonSourceDetails.fulfillment_cost` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonSourceDetails.team_commission_percent` | `number` / `null` | да | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonSourceDetails.source_sheet_title` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonSourceDetails.source_row` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonSourceDetails.source_synced_at` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonStockMetrics

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonStockMetrics.total` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonStockMetrics.fbs` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonStockMetrics.fbo` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonStockMetrics.fulfillment` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonStockMetrics.fulfillment_locations` | массив [OzonFulfillmentBalance](11-dto-field-dictionary.md#ozonfulfillmentbalance) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonStockMetrics.inbound` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonStockMetrics.inbound_partial` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonStockMetrics.inbound_state` | [InboundAvailability](11-dto-field-dictionary.md#inboundavailability) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonStockMetrics.days` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonStockMetrics.state` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonStockMetrics.period_days` | `integer` | да | нет | — | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonStockMetrics.orders_21d` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonStockMetrics.average_daily_orders` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonStockMetrics.coverage` | [OzonCoverage](11-dto-field-dictionary.md#ozoncoverage) / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonStockOrdersBasis

`"after_cancellations"`

## OzonStorageState

`"available"` / `"insufficient"` / `"partial"`

## OzonTag

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonTag.goal_week` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTag.goal_day` | `number` / `null` | нет | да | — | — | — | Дни или календарная дата в контексте соответствующего блока |
| `OzonTag.status` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTag.ends` | `string` / `integer` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTag.code` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTag.fact` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTag.plan` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonTargetCalculation

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonTargetCalculation.margin` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetCalculation.roi` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetCalculation.costs` | [OzonCalculatorValues-Output](11-dto-field-dictionary.md#ozoncalculatorvalues-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonTargetChange

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonTargetChange.article` | `string` | да | нет | — | — | длина ≥ 1 | Артикул продавца, сопоставляется в области кабинета |
| `OzonTargetChange.revision` | `string` | нет | нет | `""` | — | — | Версия сохранённого состояния для оптимистической проверки записи |
| `OzonTargetChange.target_drr_percent` | `number` / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonTargetChange.target_roi_percent` | `number` / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |

Неизвестные свойства запрещены схемой.

## OzonTargetExport

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonTargetExport.rows` | массив [OzonTargetExportIdentity](11-dto-field-dictionary.md#ozontargetexportidentity) | да | нет | — | — | элементов ≤ 50000 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonTargetExportIdentity

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonTargetExportIdentity.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `OzonTargetExportIdentity.article` | `string` | да | нет | — | — | — | Артикул продавца, сопоставляется в области кабинета |
| `OzonTargetExportIdentity.subject` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

## OzonTargetIssue

`"purchase_required"` / `"prices_required"` / `"parameters_required"` / `"target_unreachable"` / `"partial_sources"`

## OzonTargetPreview

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonTargetPreview.article` | `string` | да | нет | — | — | длина ≥ 1 | Артикул продавца, сопоставляется в области кабинета |
| `OzonTargetPreview.target_drr_percent` | `number` | да | нет | — | % по шкале поля | ≥ 0.0, ≤ 100.0 | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonTargetPreview.target_roi_percent` | `number` | да | нет | — | % по шкале поля | ≥ 0.0, ≤ 1000000.0 | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonTargetPreview.values` | [OzonCalculatorValues-Input](11-dto-field-dictionary.md#ozoncalculatorvalues-input) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonTargetRecord

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonTargetRecord.target_drr_percent` | `number` / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonTargetRecord.target_roi_percent` | `number` / `null` | нет | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonTargetRecord.ok` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetRecord.revision` | `string` | нет | нет | `""` | — | — | Версия сохранённого состояния для оптимистической проверки записи |

Неизвестные свойства запрещены схемой.

## OzonTargetReport

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonTargetReport.ok` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetReport.period_from` | `string (date)` | да | нет | — | календарь | — | Первый день включительного периода, календарная дата |
| `OzonTargetReport.period_to` | `string (date)` | да | нет | — | календарь | — | Последний день включительного периода, календарная дата |
| `OzonTargetReport.rows` | массив [OzonTargetRow](11-dto-field-dictionary.md#ozontargetrow) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonTargetRow

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonTargetRow.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `OzonTargetRow.store_name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetRow.article` | `string` | да | нет | — | — | — | Артикул продавца, сопоставляется в области кабинета |
| `OzonTargetRow.name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetRow.image_url` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetRow.code` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetRow.orders_amount` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetRow.current_price` | `number` / `null` | да | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonTargetRow.current_drr` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetRow.current_roi` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetRow.current_missing` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetRow.target_price` | `number` / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonTargetRow.target_retail_price` | `number` / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonTargetRow.target_spp_price` | `number` / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `OzonTargetRow.target_actual_roi` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetRow.target_drr` | `number` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetRow.target_roi` | `number` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetRow.target_overridden` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetRow.target_revision` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetRow.weekly` | [OzonTargetWeekly](11-dto-field-dictionary.md#ozontargetweekly) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonTargetRow.source_values` | [OzonCalculatorValues-Output](11-dto-field-dictionary.md#ozoncalculatorvalues-output) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `OzonTargetRow.calculator_values` | [OzonCalculatorValues-Output](11-dto-field-dictionary.md#ozoncalculatorvalues-output) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetRow.target_calculation` | [OzonTargetCalculation](11-dto-field-dictionary.md#ozontargetcalculation) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetRow.issues` | массив [OzonTargetIssue](11-dto-field-dictionary.md#ozontargetissue) | нет | нет | `[]` | — | — | Причины и статусы доступности в контексте данной модели |
| `OzonTargetRow.missing` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonTargetWeekly

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonTargetWeekly.period_from` | `string (date)` | да | нет | — | календарь | — | Первый день включительного периода, календарная дата |
| `OzonTargetWeekly.period_to` | `string (date)` | да | нет | — | календарь | — | Последний день включительного периода, календарная дата |
| `OzonTargetWeekly.days` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetWeekly.spend` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetWeekly.orders_amount` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetWeekly.orders_count` | `integer` / `null` | да | да | — | — | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `OzonTargetWeekly.buyout_percent` | `number` / `null` | да | да | — | % по шкале поля | — | Процентное значение соответствующего показателя. Шкала проверяется по финансовому словарю |
| `OzonTargetWeekly.advertising_per_unit` | `number` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTargetWeekly.complete` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonTariff

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonTariff.id` | `string` по regex | да | нет | — | — | `^[0-9a-f]{64}$` | Технический идентификатор соответствующей записи или объекта DTO |
| `OzonTariff.group` | `string` | да | нет | — | — | длина ≥ 1 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTariff.category` | `string` | да | нет | — | — | длина ≥ 1 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTariff.type_name` | `string` | да | нет | — | — | длина ≥ 1 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTariff.fbo_up_to_100` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTariff.fbo_up_to_300` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTariff.fbo_over_300` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTariff.source_row` | `integer` | да | нет | — | — | ≥ 3.0 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## OzonTariffCatalog

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonTariffCatalog.effective_from` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTariffCatalog.verified_on` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTariffCatalog.source_url` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTariffCatalog.source_page` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTariffCatalog.source_sha256` | `string` по regex | да | нет | — | — | `^[0-9a-f]{64}$` | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTariffCatalog.worksheet` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTariffCatalog.items` | массив [OzonTariff](11-dto-field-dictionary.md#ozontariff) | да | нет | — | — | элементов ≥ 1 | Коллекция элементов в порядке, заданном операцией |

Неизвестные свойства запрещены схемой.

## OzonTeamCommission

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonTeamCommission.percent` | `number` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTeamCommission.values` | массив `number` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTeamCommission.products` | `integer` | нет | нет | `0` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTeamCommission.missing_products` | `integer` | нет | нет | `0` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonTeamCommission.updated_at` | `string (date-time)` / `null` | нет | да | — | — | — | Время изменения конкретной записи или публикации, когда поле предусмотрено |

Неизвестные свойства запрещены схемой.

## OzonVolumeState

`"available"` / `"volume_missing"` / `"price_missing"` / `"route_missing"` / `"route_unavailable"` / `"tariff_unavailable"`

## OzonWarehouses

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `OzonWarehouses.period_to` | `string (date)` | да | нет | — | календарь | — | Последний день включительного периода, календарная дата |
| `OzonWarehouses.stock_checked_at` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonWarehouses.inbound_updated_at` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonWarehouses.inbound_complete` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `OzonWarehouses.groups` | массив [WarehouseSection](11-dto-field-dictionary.md#warehousesection) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## PriceValue

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `PriceValue.amount` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `PriceValue.currency` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `PriceValue.received_at` | `string (date-time)` / `null` | нет | да | — | — | — | Момент получения данного наблюдения или справочных сведений |
| `PriceValue.attempted_at` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `PriceValue.source` | [OzonPriceSource](11-dto-field-dictionary.md#ozonpricesource) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `PriceValue.scheme` | [OrderScheme](11-dto-field-dictionary.md#orderscheme) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `PriceValue.action_ids` | массив `integer` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `PriceValue.state` | [OzonPriceState](11-dto-field-dictionary.md#ozonpricestate) | нет | нет | `"missing"` | — | — | Вложенный объект по ссылке на DTO |
| `PriceValue.stale` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## PriceValues

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `PriceValues.black_price` | [PriceValue](11-dto-field-dictionary.md#pricevalue) | нет | нет | `{"action_ids":[],"state":"missing","stale":false}` | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `PriceValues.green_price` | [PriceValue](11-dto-field-dictionary.md#pricevalue) | нет | нет | `{"action_ids":[],"state":"missing","stale":false}` | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `PriceValues.base_price` | [PriceValue](11-dto-field-dictionary.md#pricevalue) | нет | нет | `{"action_ids":[],"state":"missing","stale":false}` | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `PriceValues.seller_price` | [PriceValue](11-dto-field-dictionary.md#pricevalue) | нет | нет | `{"action_ids":[],"state":"missing","stale":false}` | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |

Неизвестные свойства запрещены схемой.

## ProductComment

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `ProductComment.store_slug` | `string` | да | нет | — | — | длина ≥ 1, длина ≤ 100 | Канонический slug кабинета, часть идентичности товара |
| `ProductComment.article` | `string` | да | нет | — | — | длина ≥ 1, длина ≤ 500 | Артикул продавца, сопоставляется в области кабинета |
| `ProductComment.text` | `string` | да | нет | — | — | длина ≤ 480 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## ProductCommentImport

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `ProductCommentImport.comments` | массив [ProductComment](11-dto-field-dictionary.md#productcomment) | да | нет | — | — | элементов ≤ 100 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## ProductCommentKey

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `ProductCommentKey.store_slug` | `string` | да | нет | — | — | длина ≥ 1, длина ≤ 100 | Канонический slug кабинета, часть идентичности товара |
| `ProductCommentKey.article` | `string` | да | нет | — | — | длина ≥ 1, длина ≤ 500 | Артикул продавца, сопоставляется в области кабинета |

Неизвестные свойства запрещены схемой.

## ProductComments

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `ProductComments.comments` | массив [ProductComment](11-dto-field-dictionary.md#productcomment) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## SellerCommissions

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `SellerCommissions.sales_percent_fbo` | `string` по regex / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

## SellerPriceAmounts

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `SellerPriceAmounts.price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `SellerPriceAmounts.marketing_seller_price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `SellerPriceAmounts.currency_code` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `SellerPriceAmounts.old_price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `SellerPriceAmounts.min_price` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `SellerPriceAmounts.auto_action_enabled` | `boolean` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `SellerPriceAmounts.auto_add_to_ozon_actions_list_enabled` | `boolean` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

## SellerPriceItem

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `SellerPriceItem.product_id` | `integer` | да | нет | — | — | > 0.0 | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `SellerPriceItem.offer_id` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `SellerPriceItem.price` | [SellerPriceAmounts](11-dto-field-dictionary.md#sellerpriceamounts) | да | нет | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `SellerPriceItem.commissions` | [SellerCommissions](11-dto-field-dictionary.md#sellercommissions) | нет | нет | `{}` | — | — | Вложенный объект по ссылке на DTO |

## StorageData

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `StorageData.snapshot` | [StorageSnapshot](11-dto-field-dictionary.md#storagesnapshot) / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `StorageData.stale` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `StorageData.error` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `StorageData.attempted_at` | `string (date-time)` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## StorageDay

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `StorageDay.day` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `StorageDay.expenses` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `StorageDay.sold_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `StorageDay.returned_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `StorageDay.report_rows` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## StoragePeriod

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `StoragePeriod.day` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `StoragePeriod.start` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `StoragePeriod.end` | `string (date)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## StorageSnapshot

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `StorageSnapshot.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `StorageSnapshot.article` | `string` | да | нет | — | — | — | Артикул продавца, сопоставляется в области кабинета |
| `StorageSnapshot.period` | [StoragePeriod](11-dto-field-dictionary.md#storageperiod) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `StorageSnapshot.observed_at` | `string (date-time)` | да | нет | — | календарь | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `StorageSnapshot.version` | `integer` | нет | нет | `1` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `StorageSnapshot.state` | [OzonStorageState](11-dto-field-dictionary.md#ozonstoragestate) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `StorageSnapshot.expenses` | `string` по regex | да | нет | — | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `StorageSnapshot.sold_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `StorageSnapshot.returned_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `StorageSnapshot.retained_units` | `integer` | да | нет | — | шт. | — | Количество по области данной записи. Источник и период наследуются от родительского блока |
| `StorageSnapshot.per_unit` | `string` по regex / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `StorageSnapshot.days` | массив [StorageDay](11-dto-field-dictionary.md#storageday) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `StorageSnapshot.report_sha256` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `StorageSnapshot.report_days` | массив `string (date)` | да | нет | — | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `StorageSnapshot.issues` | массив `string` | нет | нет | `[]` | — | — | Причины и статусы доступности в контексте данной модели |

Неизвестные свойства запрещены схемой.

## StoreAdvertisingBreakdown

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `StoreAdvertisingBreakdown.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `StoreAdvertisingBreakdown.period` | [AdvertisingPeriod](11-dto-field-dictionary.md#advertisingperiod) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `StoreAdvertisingBreakdown.unallocated` | массив [AdvertisingBreakdown](11-dto-field-dictionary.md#advertisingbreakdown) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `StoreAdvertisingBreakdown.corrections` | массив [AdvertisingCorrection](11-dto-field-dictionary.md#advertisingcorrection) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `StoreAdvertisingBreakdown.over_expenses` | `string` по regex | нет | нет | `"0"` | — | `^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$` | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `StoreAdvertisingBreakdown.adjustments` | массив [AdvertisingWindowAdjustment](11-dto-field-dictionary.md#advertisingwindowadjustment) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## UiAlert

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `UiAlert.store_slug` | `string` | да | нет | — | — | — | Канонический slug кабинета, часть идентичности товара |
| `UiAlert.marketplace` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `UiAlert.scope` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `UiAlert.code` | [UiAlertCode](11-dto-field-dictionary.md#uialertcode) | нет | нет | `"sync_error"` | — | — | Вложенный объект по ссылке на DTO |
| `UiAlert.error` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `UiAlert.checked_at` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `UiAlert.expires_at` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## UiAlertCode

`"sync_error"` / `"access_denied"` / `"credentials_missing"` / `"token_expiring"`

## UiAuthError

`"auth_required"` / `"invalid_credentials"` / `"invalid_login_input"` / `"invalid_origin"` / `"not_found"`

## UiContext

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `UiContext.ok` | `boolean` | нет | нет | `true` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `UiContext.user` | [UiUser](11-dto-field-dictionary.md#uiuser) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `UiContext.stores` | массив [UiStore](11-dto-field-dictionary.md#uistore) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `UiContext.sections` | массив `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `UiContext.inbound_interval_seconds` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `UiContext.inbound_schedule` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `UiContext.warehouse_display_limit` | `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `UiContext.economics_preview` | `boolean` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `UiContext.alerts` | массив [UiAlert](11-dto-field-dictionary.md#uialert) | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## UiSession

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `UiSession.id` | `integer` | да | нет | — | — | — | Технический идентификатор соответствующей записи или объекта DTO |
| `UiSession.full_name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `UiSession.first_store_slug` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## UiSessionError

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `UiSessionError.detail` | [UiAuthError](11-dto-field-dictionary.md#uiautherror) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |

Неизвестные свойства запрещены схемой.

## UiStore

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `UiStore.slug` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `UiStore.name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `UiStore.marketplaces` | массив `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `UiStore.configured_marketplaces` | массив `string` | нет | нет | `[]` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## UiUser

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `UiUser.id` | `integer` | да | нет | — | — | — | Технический идентификатор соответствующей записи или объекта DTO |
| `UiUser.full_name` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `UiUser.is_active` | `boolean` | да | нет | — | — | — | Признак, определённый сервером для соответствующего состояния |

Неизвестные свойства запрещены схемой.

## ValidationError

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `ValidationError.loc` | массив `string` / `integer` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `ValidationError.msg` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `ValidationError.type` | `string` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `ValidationError.input` | `JSON` | нет | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `ValidationError.ctx` | `object` | нет | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

## WarehouseFigures

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `WarehouseFigures.available` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `WarehouseFigures.orders` | словарь значений `integer` / `null` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `WarehouseFigures.inbound` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `WarehouseFigures.coverage_days` | `number` / `null` | да | да | — | дни | — | Дни или календарная дата в контексте соответствующего блока |

Неизвестные свойства запрещены схемой.

## WarehouseGroup

`"fbo"` / `"fbs"` / `"ff"`

## WarehouseRow

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `WarehouseRow.available` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `WarehouseRow.orders` | словарь значений `integer` / `null` | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `WarehouseRow.inbound` | `integer` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `WarehouseRow.coverage_days` | `number` / `null` | да | да | — | дни | — | Дни или календарная дата в контексте соответствующего блока |
| `WarehouseRow.warehouse` | `string` / `null` | да | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `WarehouseRow.cluster` | `boolean` | нет | нет | `false` | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

Неизвестные свойства запрещены схемой.

## WarehouseSection

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `WarehouseSection.group` | [WarehouseGroup](11-dto-field-dictionary.md#warehousegroup) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `WarehouseSection.rows` | массив [WarehouseRow](11-dto-field-dictionary.md#warehouserow) | да | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |
| `WarehouseSection.total` | [WarehouseFigures](11-dto-field-dictionary.md#warehousefigures) | да | нет | — | — | — | Вложенный объект по ссылке на DTO |
| `WarehouseSection.covered_days` | словарь значений `integer` | да | нет | — | дни | — | Дни или календарная дата в контексте соответствующего блока |

Неизвестные свойства запрещены схемой.

## WebsiteAmount-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `WebsiteAmount-Input.amount` | `number` / `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `WebsiteAmount-Input.currency` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

## WebsiteAmount-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `WebsiteAmount-Output.amount` | `string` по regex / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `WebsiteAmount-Output.currency` | `string` / `null` | нет | да | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

## WebsitePrices-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `WebsitePrices-Input.prices_by_schema` | словарь значений [WebsiteSchemePrices-Input](11-dto-field-dictionary.md#websiteschemeprices-input) | нет | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

## WebsitePrices-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `WebsitePrices-Output.prices_by_schema` | словарь значений [WebsiteSchemePrices-Output](11-dto-field-dictionary.md#websiteschemeprices-output) | нет | нет | — | — | — | Поле по смыслу блока, параметры агрегации и актуальность описаны в тематическом разделе |

## WebsiteSchemePrices-Input

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `WebsiteSchemePrices-Input.black_price` | [WebsiteAmount-Input](11-dto-field-dictionary.md#websiteamount-input) / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `WebsiteSchemePrices-Input.green_price` | [WebsiteAmount-Input](11-dto-field-dictionary.md#websiteamount-input) / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |

## WebsiteSchemePrices-Output

| Путь | JSON-тип | Обяз. | null | По умолчанию | Единица | Граница в схеме | Назначение |
|---|---|---|---|---|---|---|---|
| `WebsiteSchemePrices-Output.black_price` | [WebsiteAmount-Output](11-dto-field-dictionary.md#websiteamount-output) / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
| `WebsiteSchemePrices-Output.green_price` | [WebsiteAmount-Output](11-dto-field-dictionary.md#websiteamount-output) / `null` | нет | да | — | — | — | Денежное значение этого показателя. Единица и условия приведены в финансовом словаре или контракте операции |
