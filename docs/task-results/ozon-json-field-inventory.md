# Карта JSON юнит-экономики Ozon

Ответ полной ручки без параметров. 816 строк, 25,106,757 байт UTF-8. Дата и период приведены в отчёте этапа. Сверена побайтовая идентичность повторной сериализации всего документа.

Вклад поля включает ключ, двоеточие и значение. Для элемента массива учитывается только значение. Запятые между соседями принадлежат контейнеру. Родители включают дочерние элементы, поэтому строки рейтинга пересекаются. Ноль в числе наблюдений означает, что путь есть в OpenAPI, но значение не встречалось. Сжатие измерялось для ответов целиком.

## Самые объёмные структуры

Исключены только корневой массив и его обёртка-элемент. Вложенные структуры ранжированы по совокупному размеру на всех строках.

| Путь | Появлений | Из них null | Байт | Доля |
|---|---:|---:|---:|---:|
| `products[].advertising` | 816 | 0 | 9,894,816 | 39.411% |
| `products[].advertising.spend_summary` | 816 | 0 | 5,613,264 | 22.358% |
| `products[].advertising.spend_summary.days` | 816 | 0 | 5,415,792 | 21.571% |
| `products[].advertising.spend_summary.days[]` | 5,712 | 0 | 5,403,552 | 21.522% |
| `products[].economics_7d` | 816 | 0 | 5,033,088 | 20.047% |
| `products[].advertising.spend_summary.days[].breakdown` | 5,712 | 0 | 5,026,560 | 20.021% |
| `products[].advertising.spend_summary.days[].breakdown[]` | 57,120 | 0 | 4,895,184 | 19.497% |
| `products[].economics_7d.daily` | 816 | 0 | 4,359,888 | 17.365% |
| `products[].economics_7d.daily[]` | 5,712 | 0 | 4,346,832 | 17.313% |
| `products[].advertising.breakdown` | 816 | 0 | 3,068,160 | 12.220% |
| `products[].advertising.breakdown[]` | 8,160 | 0 | 3,049,392 | 12.146% |
| `products[].storage` | 816 | 0 | 2,860,581 | 11.394% |
| `products[].storage.snapshot` | 816 | 0 | 2,813,253 | 11.205% |
| `products[].storage.snapshot.days` | 816 | 0 | 2,165,059 | 8.623% |
| `products[].storage.snapshot.days[]` | 24,480 | 0 | 2,134,051 | 8.500% |
| `products[].calculator` | 816 | 0 | 2,129,760 | 8.483% |
| `products[].advertising.breakdown[].days` | 8,160 | 0 | 2,064,480 | 8.223% |
| `products[].advertising.breakdown[].days[]` | 57,120 | 0 | 1,942,080 | 7.735% |
| `products[].economics_7d.daily[].missing` | 5,712 | 0 | 1,547,952 | 6.165% |
| `products[].economics_7d.daily[].inputs` | 5,712 | 0 | 1,525,104 | 6.074% |

### Сравнение непересекающихся блоков

Для оценки потенциальной экономии здесь каждый байт учитывается максимум один раз. Включены непосредственные поля товара и отдельный блок нераспределённых расходов кабинетов.

| Путь | Появлений | Из них null | Байт | Доля |
|---|---:|---:|---:|---:|
| `products[].advertising` | 816 | 0 | 9,894,816 | 39.411% |
| `products[].economics_7d` | 816 | 0 | 5,033,088 | 20.047% |
| `products[].storage` | 816 | 0 | 2,860,581 | 11.394% |
| `products[].calculator` | 816 | 0 | 2,129,760 | 8.483% |
| `products[].logistics` | 816 | 0 | 936,000 | 3.728% |
| `products[].current_economics` | 816 | 0 | 891,660 | 3.551% |
| `products[].price` | 816 | 0 | 823,313 | 3.279% |
| `products[].stock` | 816 | 0 | 515,284 | 2.052% |
| `products[].data_issues` | 816 | 0 | 478,201 | 1.905% |
| `products[].cabinet` | 816 | 0 | 375,087 | 1.494% |
| `products[].commission` | 816 | 0 | 178,707 | 0.712% |
| `products[].new_product_costs` | 816 | 0 | 171,749 | 0.684% |
| `products[].details` | 816 | 0 | 152,612 | 0.608% |
| `products[].newness` | 816 | 0 | 124,111 | 0.494% |
| `products[].tag_data` | 816 | 0 | 90,279 | 0.360% |
| `products[].name` | 816 | 0 | 85,268 | 0.340% |
| `products[].image_url` | 816 | 26 | 53,253 | 0.212% |
| `products[].tag` | 816 | 219 | 32,582 | 0.130% |
| `advertising_unallocated` | 1 | 0 | 27,275 | 0.109% |
| `products[].id` | 816 | 0 | 23,331 | 0.093% |

## Повторы внутри одного магазина

Для каждого пути сравнивались полные значения у товаров **одного** магазина. Число повторов равно числу значений за вычетом одного представителя для каждого различного значения в пределах магазина. Указаны реальные размеры повторных значений без ключа. Эти размеры пересекаются между путями и не прогнозируют выигрыш gzip.

| Блок | Магазинов | Значений | Различных в сумме по кабинетам | Повторных | Байт повторов |
|---|---:|---:|---:|---:|---:|
| `advertising.spend_summary` | 7 | 816 | 7 | 809 | 5,552,167 |
| `economics_7d.daily` | 7 | 816 | 7 | 809 | 4,316,015 |
| `advertising.breakdown` | 7 | 816 | 7 | 809 | 3,032,132 |
| `data_issues` | 7 | 816 | 14 | 802 | 458,106 |
| `cabinet` | 7 | 816 | 21 | 795 | 357,482 |
| `calculator.advertising_week` | 7 | 816 | 7 | 809 | 326,836 |
| `stock.coverage` | 7 | 816 | 7 | 809 | 308,229 |
| `cabinet.buyout` | 7 | 816 | 7 | 809 | 232,992 |
| `advertising.drr_basis.buyout` | 7 | 816 | 7 | 809 | 232,992 |
| `economics_7d.margin_coverage` | 7 | 816 | 7 | 809 | 160,182 |
| `advertising.coverage` | 7 | 816 | 7 | 809 | 160,182 |
| `new_product_costs.logistics.locality` | 7 | 816 | 7 | 809 | 104,361 |
| `newness` | 7 | 816 | 278 | 538 | 75,456 |
| `cabinet.expenses` | 7 | 816 | 7 | 809 | 70,383 |

## Как читать карту

1 — список, включая показатели для итогов. 2 — поиск, фильтрация или сортировка. 3 — детализация, включая подробную подсказку. 4 — калькулятор. 5 — состояние источников, пропуски или ошибки. 6 — потребитель не найден. 7 — назначение для будущего интерфейса требует согласования. Для вложенных полей отмечен потребитель структуры. Точное обращение к каждому техническому ключу из JavaScript не подразумевается.

Колонка «Список» обозначает присутствие одноимённого пути в новой DTO. Для дневных причин используется отдельное поле diagnostic_days. Колонка «Источник» связывает каждое поле с формирующим шагом и местом использования ниже. Время замерено для этапа в целом. Независимую длительность каждого вложенного атрибута из этого профиля выделить нельзя.

| Источник | Серверное формирование и стоимость | Использование |
|---|---|---|
| R | OzonReportRequest.valid_period/query → OzonProductsQuery → load_products → OzonProducts. Поля периода формируются один раз. | ozon/page.js и shared/dashboard.js. OzonProductDetail оборачивает один OzonProduct в product. |
| B | economics/ozon.py::load_products и base_products. Каталог, остатки, репутация и листы 1С читаются пакетами по магазину. | shared/dashboard.js::renderProduct, productSearchValue, columnValue и отбор по магазинам. details используется в карточке и ozon/calculator.js::source. |
| N | OzonNewnessRepository.load, затем products.compose. | shared/dashboard.js, подсказка новинки, фильтр и сортировка. |
| S | base_products, AsyncTurnoverRepository, InboundReadRepository, fulfillment_balances. | shared/dashboard.js::renderProduct, yandex/totals.js, остатки и запасы в пути. Подробные склады используют ozon/warehouses.js и отдельную ручку. |
| M | OzonMarginRepository.history, OzonCalendarRepository.apply, products.enrich → ozon_margin.calculate_day/current/period. | ozon/page.js::product, shared/dashboard.js, yandex/totals.js. Веса и покрытие нужны для итогов, входы формулы — для подробной подсказки. |
| A | article_advertising_history → AdvertisingReadIndex, spend_summary, traffic_metrics, drr.metrics; breakdown и window_adjustments только для полного формата. | ozon/advertising.js, ozon/page.js, yandex/totals.js. Суммы магазина без артикула не входят в сумму строк; для блока advertising_unallocated прямой потребитель таблицы не установлен. |
| K | OzonCabinetRepository.settings/buyouts/product_goals → effective_parameters. Налоговая нагрузка, цели и выкуп участвуют в расчётах. | ozon/calculator.js, shared/dashboard.js, ozon/settings.js. |
| C | drr.calculator и calculator_advertising_week. Сборка пропущена для нового списка. | ozon/calculator.js::source, ozon/advertising.js, калькулятор артикула. |
| L | AsyncCommissionsRepository, AsyncLogisticsRepository, AsyncStorageRepository. Для полного товара также new_product_costs, fbo_locality. | ozon/logistics.js, ozon/calculator.js, ozon/prices.js. Сводные затраты участвуют в экономике списка. |
| P | AsyncPricesRepository.load и price_freshness, затем commission.snapshot. | shared/dashboard.js::calculateSppPercent, ozon/prices.js, ozon/calculator.js. |
| E | base_products и products.compose собирают data_issues, журналирование в ozon_products_report.journal_product_issues. | ozon/page.js::product переводит коды в сообщения. |

Файлы интерфейса указаны относительно static/economics. Ozon XLSX в web/routers/ozon_reports.py формируется на сервере через отдельный отчёт. Для перечисленных ниже путей прямой зависимости экспорта от JSON общего списка не найдено. История и склады запрашиваются через отдельные маршруты с артикулом.

## Полный перечень

| Путь | Появлений | null | Байт | Доля | Роли | Список | Назначение | Источник |
|---|---:|---:|---:|---:|---|---|---|---|
| `advertising_unallocated` | 1 | 0 | 27,275 | 0.109% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[]` | 7 | 0 | 27,241 | 0.109% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].adjustments` | 7 | 0 | 112 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].adjustments[]` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].adjustments[].corrections` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].adjustments[].corrections[]` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].adjustments[].corrections[].amount` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].adjustments[].corrections[].campaign_id` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].adjustments[].corrections[].kind` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].adjustments[].over_expenses` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].adjustments[].period` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].adjustments[].period.end` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].adjustments[].period.start` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].adjustments[].source` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].adjustments[].synced_at` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].corrections` | 7 | 0 | 112 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].corrections[]` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].corrections[].amount` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].corrections[].campaign_id` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].corrections[].kind` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].over_expenses` | 7 | 0 | 133 | 0.001% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].period` | 7 | 0 | 350 | 0.001% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].period.end` | 7 | 0 | 126 | 0.001% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].period.start` | 7 | 0 | 140 | 0.001% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].store_slug` | 7 | 0 | 151 | 0.001% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].unallocated` | 7 | 0 | 26,334 | 0.105% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].unallocated[]` | 70 | 0 | 26,159 | 0.104% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].unallocated[].allocations` | 70 | 0 | 1,120 | 0.004% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].unallocated[].allocations[]` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].unallocated[].amount` | 70 | 70 | 910 | 0.004% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].unallocated[].days` | 70 | 0 | 17,710 | 0.071% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].unallocated[].days[]` | 490 | 0 | 16,660 | 0.066% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].unallocated[].days[].amount` | 490 | 490 | 6,370 | 0.025% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].unallocated[].days[].day` | 490 | 0 | 8,820 | 0.035% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].unallocated[].kind` | 70 | 0 | 1,099 | 0.004% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].unallocated[].raw_types` | 70 | 0 | 980 | 0.004% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].unallocated[].raw_types[]` | 0 | 0 | 0 | 0.000% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].unallocated[].stale` | 70 | 0 | 910 | 0.004% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].unallocated[].state` | 70 | 0 | 1,680 | 0.007% | 7 | — | Кабинет/корректировки | A |
| `advertising_unallocated[].unallocated[].synced_at` | 70 | 70 | 1,120 | 0.004% | 7 | — | Кабинет/корректировки | A |
| `last_complete_day` | 1 | 0 | 32 | 0.000% | 1 | да | Конверт результата | R |
| `ok` | 1 | 0 | 9 | 0.000% | 1 | да | Конверт результата | R |
| `period_days` | 1 | 0 | 15 | 0.000% | 1 | да | Конверт результата | R |
| `period_from` | 1 | 0 | 26 | 0.000% | 1 | да | Конверт результата | R |
| `period_mode` | 1 | 0 | 22 | 0.000% | 1 | да | Конверт результата | R |
| `period_to` | 1 | 0 | 24 | 0.000% | 1 | да | Конверт результата | R |
| `products` | 1 | 0 | 25,079,345 | 99.891% | 1 | да | Конверт результата | R |
| `products[]` | 816 | 0 | 25,078,517 | 99.888% | 1 | да | Конверт результата | R |
| `products[].advertising` | 816 | 0 | 9,894,816 | 39.411% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.breakdown` | 816 | 0 | 3,068,160 | 12.220% | 7 | — | Разбивка по формату и источнику | A |
| `products[].advertising.breakdown[]` | 8,160 | 0 | 3,049,392 | 12.146% | 7 | — | Разбивка по формату и источнику | A |
| `products[].advertising.breakdown[].allocations` | 8,160 | 0 | 130,560 | 0.520% | 7 | — | Разбивка по формату и источнику | A |
| `products[].advertising.breakdown[].allocations[]` | 0 | 0 | 0 | 0.000% | 7 | — | Разбивка по формату и источнику | A |
| `products[].advertising.breakdown[].amount` | 8,160 | 8,160 | 106,080 | 0.423% | 7 | — | Разбивка по формату и источнику | A |
| `products[].advertising.breakdown[].days` | 8,160 | 0 | 2,064,480 | 8.223% | 7 | — | Разбивка по формату и источнику | A |
| `products[].advertising.breakdown[].days[]` | 57,120 | 0 | 1,942,080 | 7.735% | 7 | — | Разбивка по формату и источнику | A |
| `products[].advertising.breakdown[].days[].amount` | 57,120 | 57,120 | 742,560 | 2.958% | 7 | — | Разбивка по формату и источнику | A |
| `products[].advertising.breakdown[].days[].day` | 57,120 | 0 | 1,028,160 | 4.095% | 7 | — | Разбивка по формату и источнику | A |
| `products[].advertising.breakdown[].kind` | 8,160 | 0 | 128,112 | 0.510% | 7 | — | Разбивка по формату и источнику | A |
| `products[].advertising.breakdown[].raw_types` | 8,160 | 0 | 114,240 | 0.455% | 7 | — | Разбивка по формату и источнику | A |
| `products[].advertising.breakdown[].raw_types[]` | 0 | 0 | 0 | 0.000% | 7 | — | Разбивка по формату и источнику | A |
| `products[].advertising.breakdown[].stale` | 8,160 | 0 | 106,080 | 0.423% | 7 | — | Разбивка по формату и источнику | A |
| `products[].advertising.breakdown[].state` | 8,160 | 0 | 195,840 | 0.780% | 7 | — | Разбивка по формату и источнику | A |
| `products[].advertising.breakdown[].synced_at` | 8,160 | 8,160 | 130,560 | 0.520% | 7 | — | Разбивка по формату и источнику | A |
| `products[].advertising.click_spend` | 816 | 816 | 14,688 | 0.059% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.clicks` | 816 | 816 | 10,608 | 0.042% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.coverage` | 816 | 0 | 170,544 | 0.679% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.coverage.complete` | 816 | 0 | 13,056 | 0.052% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.coverage.dates` | 816 | 0 | 8,160 | 0.033% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.coverage.dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.coverage.days` | 816 | 0 | 6,528 | 0.026% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.coverage.expected_days` | 816 | 0 | 13,872 | 0.055% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.coverage.missing_dates` | 816 | 0 | 88,128 | 0.351% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.coverage.missing_dates[]` | 5,712 | 0 | 68,544 | 0.273% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.coverage.partial_dates` | 816 | 0 | 14,688 | 0.059% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.coverage.partial_dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.coverage.stale` | 816 | 0 | 10,608 | 0.042% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.cpc` | 816 | 816 | 8,160 | 0.033% | 1,2 | да | Колонка, строка поиска и сортировка | A |
| `products[].advertising.ctr` | 816 | 816 | 8,160 | 0.033% | 1,2 | да | Колонка, строка поиска и сортировка | A |
| `products[].advertising.drr` | 816 | 816 | 8,160 | 0.033% | 1,2 | да | Колонка, строка поиска и сортировка | A |
| `products[].advertising.drr_basis` | 816 | 0 | 536,928 | 2.139% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.buyout` | 816 | 0 | 242,352 | 0.965% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.buyout.actual_percent` | 816 | 816 | 17,136 | 0.068% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.buyout.cancelled` | 816 | 816 | 13,056 | 0.052% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.buyout.default_applied` | 816 | 0 | 17,952 | 0.072% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.buyout.error` | 816 | 816 | 9,792 | 0.039% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.buyout.observed_at` | 816 | 0 | 35,088 | 0.140% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.buyout.percent` | 816 | 0 | 11,424 | 0.046% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.buyout.period_from` | 816 | 0 | 21,216 | 0.085% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.buyout.period_to` | 816 | 0 | 19,584 | 0.078% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.buyout.received` | 816 | 816 | 12,240 | 0.049% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.buyout.retained` | 816 | 816 | 12,240 | 0.049% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.buyout.returned` | 816 | 816 | 12,240 | 0.049% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.buyout.stale` | 816 | 0 | 9,792 | 0.039% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.buyout.state` | 816 | 0 | 13,872 | 0.055% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.buyout.unknown_cancelled` | 816 | 0 | 17,136 | 0.068% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.buyout_percent` | 816 | 0 | 17,136 | 0.068% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.cancelled` | 816 | 816 | 13,056 | 0.052% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.coverage` | 816 | 0 | 169,728 | 0.676% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.coverage.complete` | 816 | 0 | 13,056 | 0.052% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.coverage.dates` | 816 | 0 | 8,160 | 0.033% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.coverage.dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.coverage.days` | 816 | 0 | 6,528 | 0.026% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.coverage.expected_days` | 816 | 0 | 13,872 | 0.055% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.coverage.missing_dates` | 816 | 0 | 88,128 | 0.351% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.coverage.missing_dates[]` | 5,712 | 0 | 68,544 | 0.273% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.coverage.partial_dates` | 816 | 0 | 14,688 | 0.059% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.coverage.partial_dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.coverage.stale` | 816 | 0 | 9,792 | 0.039% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.drr` | 816 | 816 | 8,160 | 0.033% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.received` | 816 | 816 | 12,240 | 0.049% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.spend` | 816 | 816 | 9,792 | 0.039% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.turnover` | 816 | 816 | 12,240 | 0.049% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_basis.updated_at` | 816 | 0 | 34,272 | 0.137% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_coverage` | 816 | 0 | 172,992 | 0.689% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_coverage.complete` | 816 | 0 | 13,056 | 0.052% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_coverage.dates` | 816 | 0 | 8,160 | 0.033% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_coverage.dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_coverage.days` | 816 | 0 | 6,528 | 0.026% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_coverage.expected_days` | 816 | 0 | 13,872 | 0.055% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_coverage.missing_dates` | 816 | 0 | 88,128 | 0.351% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_coverage.missing_dates[]` | 5,712 | 0 | 68,544 | 0.273% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_coverage.partial_dates` | 816 | 0 | 14,688 | 0.059% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_coverage.partial_dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.drr_coverage.stale` | 816 | 0 | 9,792 | 0.039% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.impressions` | 816 | 816 | 14,688 | 0.059% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.orders_amount` | 816 | 0 | 15,504 | 0.062% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.period_from` | 816 | 0 | 21,216 | 0.085% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.period_to` | 816 | 0 | 19,584 | 0.078% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.spend` | 816 | 816 | 9,792 | 0.039% | 1,2 | да | Колонка, строка поиска и сортировка | A |
| `products[].advertising.spend_summary` | 816 | 0 | 5,613,264 | 22.358% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.spend_summary.amount` | 816 | 816 | 10,608 | 0.042% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.spend_summary.complete` | 816 | 0 | 13,056 | 0.052% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.spend_summary.days` | 816 | 0 | 5,415,792 | 21.571% | 3,5 | — | Расшифровка ячейки при наведении | A |
| `products[].advertising.spend_summary.days[]` | 5,712 | 0 | 5,403,552 | 21.522% | 3,5 | — | Расшифровка ячейки при наведении | A |
| `products[].advertising.spend_summary.days[].amount` | 5,712 | 5,712 | 74,256 | 0.296% | 3,5 | — | Расшифровка ячейки при наведении | A |
| `products[].advertising.spend_summary.days[].breakdown` | 5,712 | 0 | 5,026,560 | 20.021% | 3,5 | — | Расшифровка ячейки при наведении | A |
| `products[].advertising.spend_summary.days[].breakdown[]` | 57,120 | 0 | 4,895,184 | 19.497% | 3,5 | — | Расшифровка ячейки при наведении | A |
| `products[].advertising.spend_summary.days[].breakdown[].amount` | 57,120 | 57,120 | 742,560 | 2.958% | 3,5 | — | Расшифровка ячейки при наведении | A |
| `products[].advertising.spend_summary.days[].breakdown[].kind` | 57,120 | 0 | 896,784 | 3.572% | 3,5 | — | Расшифровка ячейки при наведении | A |
| `products[].advertising.spend_summary.days[].breakdown[].raw_types` | 57,120 | 0 | 799,680 | 3.185% | 3,5 | — | Расшифровка ячейки при наведении | A |
| `products[].advertising.spend_summary.days[].breakdown[].raw_types[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расшифровка ячейки при наведении | A |
| `products[].advertising.spend_summary.days[].breakdown[].stale` | 57,120 | 0 | 742,560 | 2.958% | 3,5 | — | Расшифровка ячейки при наведении | A |
| `products[].advertising.spend_summary.days[].breakdown[].state` | 57,120 | 0 | 1,370,880 | 5.460% | 3,5 | — | Расшифровка ячейки при наведении | A |
| `products[].advertising.spend_summary.days[].complete` | 5,712 | 0 | 91,392 | 0.364% | 3,5 | — | Расшифровка ячейки при наведении | A |
| `products[].advertising.spend_summary.days[].day` | 5,712 | 0 | 102,816 | 0.410% | 3,5 | — | Расшифровка ячейки при наведении | A |
| `products[].advertising.spend_summary.days[].stale` | 5,712 | 0 | 74,256 | 0.296% | 3,5 | — | Расшифровка ячейки при наведении | A |
| `products[].advertising.spend_summary.missing_dates` | 816 | 0 | 88,128 | 0.351% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.spend_summary.missing_dates[]` | 5,712 | 0 | 68,544 | 0.273% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.spend_summary.partial_dates` | 816 | 0 | 14,688 | 0.059% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.spend_summary.partial_dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.spend_summary.period` | 816 | 0 | 40,800 | 0.163% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.spend_summary.period.end` | 816 | 0 | 14,688 | 0.059% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.spend_summary.period.start` | 816 | 0 | 16,320 | 0.065% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.spend_summary.stale` | 816 | 0 | 10,608 | 0.042% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.traffic_coverage` | 816 | 0 | 177,072 | 0.705% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.traffic_coverage.complete` | 816 | 0 | 13,056 | 0.052% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.traffic_coverage.dates` | 816 | 0 | 8,160 | 0.033% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.traffic_coverage.dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.traffic_coverage.days` | 816 | 0 | 6,528 | 0.026% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.traffic_coverage.expected_days` | 816 | 0 | 13,872 | 0.055% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.traffic_coverage.missing_dates` | 816 | 0 | 88,128 | 0.351% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.traffic_coverage.missing_dates[]` | 5,712 | 0 | 68,544 | 0.273% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.traffic_coverage.partial_dates` | 816 | 0 | 14,688 | 0.059% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.traffic_coverage.partial_dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расходы, трафик, ДРР или покрытие | A |
| `products[].advertising.traffic_coverage.stale` | 816 | 0 | 10,608 | 0.042% | 1,5 | да | Расходы, трафик, ДРР или покрытие | A |
| `products[].article` | 816 | 0 | 17,445 | 0.069% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].barcode` | 816 | 27 | 20,100 | 0.080% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].cabinet` | 816 | 0 | 375,087 | 1.494% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.buyout` | 816 | 0 | 242,352 | 0.965% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.buyout.actual_percent` | 816 | 816 | 17,136 | 0.068% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.buyout.cancelled` | 816 | 816 | 13,056 | 0.052% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.buyout.default_applied` | 816 | 0 | 17,952 | 0.072% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.buyout.error` | 816 | 816 | 9,792 | 0.039% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.buyout.observed_at` | 816 | 0 | 35,088 | 0.140% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.buyout.percent` | 816 | 0 | 11,424 | 0.046% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.buyout.period_from` | 816 | 0 | 21,216 | 0.085% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.buyout.period_to` | 816 | 0 | 19,584 | 0.078% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.buyout.received` | 816 | 816 | 12,240 | 0.049% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.buyout.retained` | 816 | 816 | 12,240 | 0.049% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.buyout.returned` | 816 | 816 | 12,240 | 0.049% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.buyout.stale` | 816 | 0 | 9,792 | 0.039% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.buyout.state` | 816 | 0 | 13,872 | 0.055% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.buyout.unknown_cancelled` | 816 | 0 | 17,136 | 0.068% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.expenses` | 816 | 0 | 79,968 | 0.319% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.expenses.acquiring_percent` | 816 | 0 | 18,768 | 0.075% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.expenses.unallocated_percent` | 816 | 0 | 20,400 | 0.081% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.expenses.usn_percent` | 816 | 0 | 13,872 | 0.055% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.expenses.vat_percent` | 816 | 0 | 13,872 | 0.055% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.target_drr_percent` | 816 | 0 | 20,400 | 0.081% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].cabinet.target_roi_percent` | 816 | 0 | 20,127 | 0.080% | 3,4 | — | Эффективные настройки / выкуп | K |
| `products[].calculator` | 816 | 0 | 2,129,760 | 8.483% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week` | 816 | 0 | 345,168 | 1.375% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.advertising_updated_at` | 816 | 816 | 23,664 | 0.094% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.click_spend` | 816 | 816 | 14,688 | 0.059% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.complete` | 816 | 0 | 13,056 | 0.052% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.missing_dates` | 816 | 0 | 88,128 | 0.351% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.missing_dates[]` | 5,712 | 0 | 68,544 | 0.273% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.order_spend` | 816 | 816 | 14,688 | 0.059% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.orders_count` | 816 | 816 | 15,504 | 0.062% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.orders_updated_at` | 816 | 816 | 19,584 | 0.078% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.other_incomplete` | 816 | 0 | 18,768 | 0.075% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.other_spend` | 816 | 816 | 14,688 | 0.059% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.partial_dates` | 816 | 0 | 14,688 | 0.059% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.partial_dates[]` | 0 | 0 | 0 | 0.000% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.period` | 816 | 0 | 40,800 | 0.163% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.period.end` | 816 | 0 | 14,688 | 0.059% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.period.start` | 816 | 0 | 16,320 | 0.065% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.spend` | 816 | 816 | 9,792 | 0.039% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.turnover` | 816 | 816 | 12,240 | 0.049% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.advertising_week.unknown_cancelled` | 816 | 0 | 17,136 | 0.068% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.buyout` | 816 | 0 | 242,352 | 0.965% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.buyout.actual_percent` | 816 | 816 | 17,136 | 0.068% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.buyout.cancelled` | 816 | 816 | 13,056 | 0.052% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.buyout.default_applied` | 816 | 0 | 17,952 | 0.072% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.buyout.error` | 816 | 816 | 9,792 | 0.039% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.buyout.observed_at` | 816 | 0 | 35,088 | 0.140% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.buyout.percent` | 816 | 0 | 11,424 | 0.046% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.buyout.period_from` | 816 | 0 | 21,216 | 0.085% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.buyout.period_to` | 816 | 0 | 19,584 | 0.078% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.buyout.received` | 816 | 816 | 12,240 | 0.049% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.buyout.retained` | 816 | 816 | 12,240 | 0.049% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.buyout.returned` | 816 | 816 | 12,240 | 0.049% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.buyout.stale` | 816 | 0 | 9,792 | 0.039% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.buyout.state` | 816 | 0 | 13,872 | 0.055% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.buyout.unknown_cancelled` | 816 | 0 | 17,136 | 0.068% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.buyout_percent` | 816 | 0 | 17,136 | 0.068% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.click_spend` | 816 | 816 | 14,688 | 0.059% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.click_updated_at` | 816 | 816 | 18,768 | 0.075% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks` | 816 | 0 | 470,832 | 1.875% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.buyout` | 816 | 0 | 242,352 | 0.965% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.buyout.actual_percent` | 816 | 816 | 17,136 | 0.068% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.buyout.cancelled` | 816 | 816 | 13,056 | 0.052% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.buyout.default_applied` | 816 | 0 | 17,952 | 0.072% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.buyout.error` | 816 | 816 | 9,792 | 0.039% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.buyout.observed_at` | 816 | 0 | 35,088 | 0.140% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.buyout.percent` | 816 | 0 | 11,424 | 0.046% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.buyout.period_from` | 816 | 0 | 21,216 | 0.085% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.buyout.period_to` | 816 | 0 | 19,584 | 0.078% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.buyout.received` | 816 | 816 | 12,240 | 0.049% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.buyout.retained` | 816 | 816 | 12,240 | 0.049% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.buyout.returned` | 816 | 816 | 12,240 | 0.049% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.buyout.stale` | 816 | 0 | 9,792 | 0.039% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.buyout.state` | 816 | 0 | 13,872 | 0.055% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.buyout.unknown_cancelled` | 816 | 0 | 17,136 | 0.068% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.buyout_percent` | 816 | 0 | 17,136 | 0.068% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.cancelled` | 816 | 816 | 13,056 | 0.052% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.coverage` | 816 | 0 | 106,080 | 0.423% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.coverage.complete` | 816 | 0 | 13,056 | 0.052% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.coverage.dates` | 816 | 0 | 8,160 | 0.033% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.coverage.dates[]` | 0 | 0 | 0 | 0.000% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.coverage.days` | 816 | 0 | 6,528 | 0.026% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.coverage.expected_days` | 816 | 0 | 13,872 | 0.055% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.coverage.missing_dates` | 816 | 0 | 24,480 | 0.098% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.coverage.missing_dates[]` | 816 | 0 | 9,792 | 0.039% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.coverage.partial_dates` | 816 | 0 | 14,688 | 0.059% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.coverage.partial_dates[]` | 0 | 0 | 0 | 0.000% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.coverage.stale` | 816 | 0 | 9,792 | 0.039% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.drr` | 816 | 816 | 8,160 | 0.033% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.received` | 816 | 816 | 12,240 | 0.049% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.spend` | 816 | 816 | 9,792 | 0.039% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.turnover` | 816 | 816 | 12,240 | 0.049% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.clicks.updated_at` | 816 | 0 | 34,272 | 0.137% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.day` | 816 | 0 | 14,688 | 0.059% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.order_spend` | 816 | 816 | 14,688 | 0.059% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.order_updated_at` | 816 | 816 | 18,768 | 0.075% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders` | 816 | 0 | 470,832 | 1.875% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.buyout` | 816 | 0 | 242,352 | 0.965% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.buyout.actual_percent` | 816 | 816 | 17,136 | 0.068% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.buyout.cancelled` | 816 | 816 | 13,056 | 0.052% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.buyout.default_applied` | 816 | 0 | 17,952 | 0.072% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.buyout.error` | 816 | 816 | 9,792 | 0.039% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.buyout.observed_at` | 816 | 0 | 35,088 | 0.140% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.buyout.percent` | 816 | 0 | 11,424 | 0.046% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.buyout.period_from` | 816 | 0 | 21,216 | 0.085% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.buyout.period_to` | 816 | 0 | 19,584 | 0.078% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.buyout.received` | 816 | 816 | 12,240 | 0.049% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.buyout.retained` | 816 | 816 | 12,240 | 0.049% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.buyout.returned` | 816 | 816 | 12,240 | 0.049% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.buyout.stale` | 816 | 0 | 9,792 | 0.039% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.buyout.state` | 816 | 0 | 13,872 | 0.055% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.buyout.unknown_cancelled` | 816 | 0 | 17,136 | 0.068% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.buyout_percent` | 816 | 0 | 17,136 | 0.068% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.cancelled` | 816 | 816 | 13,056 | 0.052% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.coverage` | 816 | 0 | 106,080 | 0.423% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.coverage.complete` | 816 | 0 | 13,056 | 0.052% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.coverage.dates` | 816 | 0 | 8,160 | 0.033% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.coverage.dates[]` | 0 | 0 | 0 | 0.000% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.coverage.days` | 816 | 0 | 6,528 | 0.026% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.coverage.expected_days` | 816 | 0 | 13,872 | 0.055% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.coverage.missing_dates` | 816 | 0 | 24,480 | 0.098% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.coverage.missing_dates[]` | 816 | 0 | 9,792 | 0.039% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.coverage.partial_dates` | 816 | 0 | 14,688 | 0.059% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.coverage.partial_dates[]` | 0 | 0 | 0 | 0.000% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.coverage.stale` | 816 | 0 | 9,792 | 0.039% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.drr` | 816 | 816 | 8,160 | 0.033% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.received` | 816 | 816 | 12,240 | 0.049% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.spend` | 816 | 816 | 9,792 | 0.039% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.turnover` | 816 | 816 | 12,240 | 0.049% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders.updated_at` | 816 | 0 | 34,272 | 0.137% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.orders_count` | 816 | 816 | 15,504 | 0.062% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.other_breakdown` | 816 | 0 | 402,288 | 1.602% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.other_breakdown[]` | 4,896 | 0 | 381,888 | 1.521% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.other_breakdown[].amount` | 4,896 | 4,896 | 63,648 | 0.254% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.other_breakdown[].kind` | 4,896 | 0 | 73,440 | 0.293% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.other_breakdown[].raw_types` | 4,896 | 0 | 68,544 | 0.273% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.other_breakdown[].raw_types[]` | 0 | 0 | 0 | 0.000% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.other_breakdown[].stale` | 4,896 | 0 | 63,648 | 0.254% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.other_breakdown[].state` | 4,896 | 0 | 83,232 | 0.332% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.other_spend` | 816 | 0 | 13,872 | 0.055% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.turnover` | 816 | 816 | 12,240 | 0.049% | 4 | — | Исходные данные сценария / формула | C |
| `products[].calculator.updated_at` | 816 | 0 | 34,272 | 0.137% | 4 | — | Исходные данные сценария / формула | C |
| `products[].commission` | 816 | 0 | 178,707 | 0.712% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].commission.amount` | 816 | 14 | 14,128 | 0.056% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].commission.attempted_at` | 816 | 0 | 35,904 | 0.143% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].commission.percent` | 816 | 14 | 11,424 | 0.046% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].commission.price` | 816 | 14 | 11,199 | 0.045% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].commission.received_at` | 816 | 0 | 35,088 | 0.140% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].commission.source` | 816 | 0 | 27,744 | 0.111% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].commission.stale` | 816 | 0 | 9,792 | 0.039% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].commission.state` | 816 | 0 | 15,476 | 0.062% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].current_economics` | 816 | 0 | 891,660 | 3.551% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.advertising_spend` | 816 | 816 | 19,584 | 0.078% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.buyout_percent` | 816 | 0 | 17,136 | 0.068% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.calculation` | 816 | 0 | 546,646 | 2.177% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.calculation.advertising_spend` | 816 | 816 | 19,584 | 0.078% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.buyout_percent` | 816 | 0 | 18,768 | 0.075% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.day` | 816 | 0 | 14,688 | 0.059% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.calculation.expected_buyouts` | 816 | 816 | 18,768 | 0.075% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.inputs` | 816 | 0 | 241,908 | 0.964% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.inputs.acquiring_amount` | 816 | 204 | 20,370 | 0.081% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.inputs.advertising_amount` | 816 | 816 | 20,400 | 0.081% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.inputs.commission_amount` | 816 | 14 | 23,104 | 0.092% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.inputs.fulfillment` | 816 | 211 | 16,373 | 0.065% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.inputs.logistics_amount` | 816 | 271 | 20,799 | 0.083% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.inputs.purchase` | 816 | 211 | 14,534 | 0.058% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.inputs.seller_price` | 816 | 14 | 19,317 | 0.077% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.inputs.storage_amount` | 816 | 254 | 18,324 | 0.073% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.inputs.team_amount` | 816 | 220 | 16,739 | 0.067% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.inputs.unallocated_amount` | 816 | 14 | 22,661 | 0.090% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.inputs.usn_amount` | 816 | 204 | 15,739 | 0.063% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.inputs.vat_amount` | 816 | 198 | 15,596 | 0.062% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.issues` | 816 | 0 | 53,446 | 0.213% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.calculation.issues[]` | 2,469 | 0 | 42,817 | 0.171% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.calculation.margin` | 816 | 816 | 10,608 | 0.042% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.margin_percent` | 816 | 816 | 17,136 | 0.068% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.missing` | 816 | 0 | 82,380 | 0.328% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.calculation.missing[]` | 4,263 | 0 | 69,141 | 0.275% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.calculation.orders` | 816 | 816 | 10,608 | 0.042% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.profit` | 816 | 816 | 10,608 | 0.042% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.purchase_value` | 816 | 816 | 17,136 | 0.068% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.calculation.roi` | 816 | 816 | 8,160 | 0.033% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].current_economics.complete` | 816 | 0 | 13,056 | 0.052% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.daily_complete` | 816 | 0 | 17,952 | 0.072% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.day_profit` | 816 | 816 | 13,872 | 0.055% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.day_purchase_value` | 816 | 816 | 20,400 | 0.081% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.expected_buyouts` | 816 | 816 | 18,768 | 0.075% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.margin` | 816 | 816 | 10,608 | 0.042% | 1,2 | да | Отображение, поиск и сортировка колонки | M |
| `products[].current_economics.orders` | 816 | 816 | 10,608 | 0.042% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.period_to` | 816 | 0 | 19,584 | 0.078% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.purchase_value` | 816 | 211 | 19,430 | 0.077% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.roi` | 816 | 816 | 8,160 | 0.033% | 1,2 | да | Отображение, поиск и сортировка колонки | M |
| `products[].current_economics.turnover` | 816 | 816 | 12,240 | 0.049% | 1,2 | да | Отображение, поиск и сортировка колонки | M |
| `products[].current_economics.turnover_coverage` | 816 | 0 | 114,240 | 0.455% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.turnover_coverage.complete` | 816 | 0 | 13,056 | 0.052% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.turnover_coverage.dates` | 816 | 0 | 8,160 | 0.033% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].current_economics.turnover_coverage.dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].current_economics.turnover_coverage.days` | 816 | 0 | 6,528 | 0.026% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.turnover_coverage.expected_days` | 816 | 0 | 13,872 | 0.055% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].current_economics.turnover_coverage.missing_dates` | 816 | 0 | 24,480 | 0.098% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].current_economics.turnover_coverage.missing_dates[]` | 816 | 0 | 9,792 | 0.039% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].current_economics.turnover_coverage.partial_dates` | 816 | 0 | 14,688 | 0.059% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].current_economics.turnover_coverage.partial_dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].current_economics.turnover_coverage.stale` | 816 | 0 | 10,608 | 0.042% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].data_issues` | 816 | 0 | 478,201 | 1.905% | 1,5 | да | Ошибки строки | E |
| `products[].data_issues[]` | 4,299 | 0 | 461,662 | 1.839% | 7 | да | Назначение уточнить | R |
| `products[].data_issues[].code` | 4,299 | 0 | 110,679 | 0.441% | 7 | да | Назначение уточнить | R |
| `products[].data_issues[].detail` | 4,299 | 2,448 | 222,013 | 0.884% | 7 | да | Назначение уточнить | R |
| `products[].data_issues[].field` | 4,299 | 4,299 | 51,588 | 0.205% | 7 | да | Назначение уточнить | R |
| `products[].data_issues[].source` | 4,299 | 4,299 | 55,887 | 0.223% | 7 | да | Назначение уточнить | R |
| `products[].details` | 816 | 0 | 152,612 | 0.608% | 3,4 | — | Исходные параметры 1С | B |
| `products[].details.fulfillment_cost` | 816 | 211 | 19,799 | 0.079% | 3,4 | — | Исходные параметры 1С | B |
| `products[].details.purchase_cost` | 816 | 211 | 17,252 | 0.069% | 3,4 | — | Исходные параметры 1С | B |
| `products[].details.source_row` | 816 | 211 | 12,940 | 0.052% | 3,5 | — | Исходные параметры 1С | B |
| `products[].details.source_sheet_title` | 816 | 211 | 27,358 | 0.109% | 3,5 | — | Исходные параметры 1С | B |
| `products[].details.source_synced_at` | 816 | 211 | 36,918 | 0.147% | 3,5 | — | Исходные параметры 1С | B |
| `products[].details.team_commission_percent` | 816 | 211 | 24,473 | 0.097% | 3,4 | — | Исходные параметры 1С | B |
| `products[].economics_7d` | 816 | 0 | 5,033,088 | 20.047% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.complete` | 816 | 0 | 13,056 | 0.052% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.daily` | 816 | 0 | 4,359,888 | 17.365% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[]` | 5,712 | 0 | 4,346,832 | 17.313% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].advertising_spend` | 5,712 | 5,712 | 137,088 | 0.546% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].buyout_percent` | 5,712 | 5,712 | 119,952 | 0.478% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].day` | 5,712 | 0 | 102,816 | 0.410% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].expected_buyouts` | 5,712 | 5,712 | 131,376 | 0.523% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].inputs` | 5,712 | 0 | 1,525,104 | 6.074% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].inputs.acquiring_amount` | 5,712 | 5,712 | 131,376 | 0.523% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].inputs.advertising_amount` | 5,712 | 5,712 | 142,800 | 0.569% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].inputs.commission_amount` | 5,712 | 5,712 | 137,088 | 0.546% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].inputs.fulfillment` | 5,712 | 5,712 | 102,816 | 0.410% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].inputs.logistics_amount` | 5,712 | 5,712 | 131,376 | 0.523% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].inputs.purchase` | 5,712 | 5,712 | 85,680 | 0.341% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].inputs.seller_price` | 5,712 | 5,712 | 108,528 | 0.432% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].inputs.storage_amount` | 5,712 | 5,712 | 119,952 | 0.478% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].inputs.team_amount` | 5,712 | 5,712 | 102,816 | 0.410% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].inputs.unallocated_amount` | 5,712 | 5,712 | 142,800 | 0.569% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].inputs.usn_amount` | 5,712 | 5,712 | 97,104 | 0.387% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].inputs.vat_amount` | 5,712 | 5,712 | 97,104 | 0.387% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].issues` | 5,712 | 0 | 182,784 | 0.728% | 1,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].issues[]` | 5,712 | 0 | 119,952 | 0.478% | 1,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].margin` | 5,712 | 5,712 | 74,256 | 0.296% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].margin_percent` | 5,712 | 5,712 | 119,952 | 0.478% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].missing` | 5,712 | 0 | 1,547,952 | 6.165% | 1,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].missing[]` | 91,392 | 0 | 1,393,728 | 5.551% | 1,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].orders` | 5,712 | 5,712 | 74,256 | 0.296% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].profit` | 5,712 | 5,712 | 74,256 | 0.296% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].purchase_value` | 5,712 | 5,712 | 119,952 | 0.478% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.daily[].roi` | 5,712 | 5,712 | 57,120 | 0.228% | 3,5 | — | Исходные данные, дневная формула или диагностика | M |
| `products[].economics_7d.margin` | 816 | 816 | 10,608 | 0.042% | 1,2 | да | Отображение, поиск и сортировка колонки | M |
| `products[].economics_7d.margin_coverage` | 816 | 0 | 176,256 | 0.702% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.margin_coverage.complete` | 816 | 0 | 13,056 | 0.052% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.margin_coverage.dates` | 816 | 0 | 8,160 | 0.033% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].economics_7d.margin_coverage.dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].economics_7d.margin_coverage.days` | 816 | 0 | 6,528 | 0.026% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.margin_coverage.expected_days` | 816 | 0 | 13,872 | 0.055% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.margin_coverage.missing_dates` | 816 | 0 | 88,128 | 0.351% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.margin_coverage.missing_dates[]` | 5,712 | 0 | 68,544 | 0.273% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.margin_coverage.partial_dates` | 816 | 0 | 14,688 | 0.059% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].economics_7d.margin_coverage.partial_dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].economics_7d.margin_coverage.stale` | 816 | 0 | 10,608 | 0.042% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.period_from` | 816 | 0 | 21,216 | 0.085% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.period_to` | 816 | 0 | 19,584 | 0.078% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.purchase_value` | 816 | 816 | 17,136 | 0.068% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.roi` | 816 | 816 | 8,160 | 0.033% | 1,2 | да | Отображение, поиск и сортировка колонки | M |
| `products[].economics_7d.roi_coverage` | 816 | 0 | 173,808 | 0.692% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.roi_coverage.complete` | 816 | 0 | 13,056 | 0.052% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.roi_coverage.dates` | 816 | 0 | 8,160 | 0.033% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].economics_7d.roi_coverage.dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].economics_7d.roi_coverage.days` | 816 | 0 | 6,528 | 0.026% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.roi_coverage.expected_days` | 816 | 0 | 13,872 | 0.055% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.roi_coverage.missing_dates` | 816 | 0 | 88,128 | 0.351% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.roi_coverage.missing_dates[]` | 5,712 | 0 | 68,544 | 0.273% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.roi_coverage.partial_dates` | 816 | 0 | 14,688 | 0.059% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].economics_7d.roi_coverage.partial_dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].economics_7d.roi_coverage.stale` | 816 | 0 | 10,608 | 0.042% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.roi_purchase_value` | 816 | 816 | 20,400 | 0.081% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.turnover` | 816 | 816 | 12,240 | 0.049% | 1,2 | да | Отображение, поиск и сортировка колонки | M |
| `products[].economics_7d.turnover_coverage` | 816 | 0 | 177,888 | 0.709% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.turnover_coverage.complete` | 816 | 0 | 13,056 | 0.052% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.turnover_coverage.dates` | 816 | 0 | 8,160 | 0.033% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].economics_7d.turnover_coverage.dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].economics_7d.turnover_coverage.days` | 816 | 0 | 6,528 | 0.026% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.turnover_coverage.expected_days` | 816 | 0 | 13,872 | 0.055% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].economics_7d.turnover_coverage.missing_dates` | 816 | 0 | 88,128 | 0.351% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].economics_7d.turnover_coverage.missing_dates[]` | 5,712 | 0 | 68,544 | 0.273% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].economics_7d.turnover_coverage.partial_dates` | 816 | 0 | 14,688 | 0.059% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].economics_7d.turnover_coverage.partial_dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Расшифровка покрытия за период | M |
| `products[].economics_7d.turnover_coverage.stale` | 816 | 0 | 10,608 | 0.042% | 1,5 | да | Экономика, веса итогов или полнота | M |
| `products[].history` | 816 | 816 | 11,424 | 0.046% | 6 | — | Пустое поле прежнего контракта | B |
| `products[].id` | 816 | 0 | 23,331 | 0.093% | 1 | да | Карточка, идентификация или поиск | B |
| `products[].image_url` | 816 | 26 | 53,253 | 0.212% | 1 | да | Карточка, идентификация или поиск | B |
| `products[].is_new` | 816 | 172 | 11,252 | 0.045% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].logistics` | 816 | 0 | 936,000 | 3.728% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.attempted_at` | 816 | 816 | 15,504 | 0.062% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.error` | 816 | 816 | 9,792 | 0.039% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot` | 816 | 0 | 887,040 | 3.533% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.actual_per_unit` | 816 | 271 | 27,993 | 0.111% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.article` | 816 | 0 | 17,445 | 0.069% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.cancelled_units` | 816 | 0 | 15,619 | 0.062% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.charges` | 816 | 0 | 285,435 | 1.137% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.charges[]` | 2,985 | 0 | 273,216 | 1.088% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.charges[].amount` | 2,985 | 0 | 42,723 | 0.170% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.charges[].charged_units` | 2,985 | 0 | 51,953 | 0.207% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.charges[].name` | 2,985 | 0 | 76,124 | 0.303% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.charges[].part` | 2,985 | 0 | 48,686 | 0.194% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.charges[].type_id` | 2,985 | 0 | 35,820 | 0.143% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.confirmed_units` | 816 | 816 | 17,952 | 0.072% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.forward_units` | 816 | 0 | 14,320 | 0.057% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.handling_units` | 816 | 0 | 14,757 | 0.059% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.inputs` | 816 | 0 | 140,900 | 0.561% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.inputs.buyout_percent` | 816 | 258 | 26,719 | 0.106% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.inputs.extra` | 816 | 271 | 15,564 | 0.062% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.inputs.forward` | 816 | 259 | 21,153 | 0.084% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.inputs.handling` | 816 | 359 | 15,085 | 0.060% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.inputs.last_mile` | 816 | 271 | 22,784 | 0.091% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.inputs.markup` | 816 | 0 | 9,792 | 0.039% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.inputs.reverse` | 816 | 359 | 15,931 | 0.063% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.issues` | 816 | 0 | 9,292 | 0.037% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.issues[]` | 14 | 0 | 316 | 0.001% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.modeled_per_unit` | 816 | 385 | 28,202 | 0.112% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.observed_at` | 816 | 0 | 35,088 | 0.140% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.ordered_units` | 816 | 0 | 14,375 | 0.057% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.paid_units` | 816 | 0 | 11,874 | 0.047% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.pending_paid_units` | 816 | 0 | 17,955 | 0.072% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.period` | 816 | 0 | 56,304 | 0.224% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.period.day` | 816 | 0 | 14,688 | 0.059% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.period.end` | 816 | 0 | 14,688 | 0.059% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.period.start` | 816 | 0 | 16,320 | 0.065% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.received_units` | 816 | 0 | 15,107 | 0.060% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.retained_units` | 816 | 0 | 15,105 | 0.060% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.returned_units` | 816 | 0 | 14,704 | 0.059% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.reverse_units` | 816 | 0 | 13,995 | 0.056% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.state` | 816 | 0 | 16,293 | 0.065% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.store_slug` | 816 | 0 | 17,310 | 0.069% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.total_expenses` | 816 | 0 | 19,504 | 0.078% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.unpaid_units` | 816 | 0 | 13,266 | 0.053% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.version` | 816 | 0 | 8,976 | 0.036% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.snapshot.volume_l` | 816 | 2 | 15,077 | 0.060% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].logistics.stale` | 816 | 0 | 9,792 | 0.039% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].manager` | 816 | 816 | 11,424 | 0.046% | 6,7 | — | Менеджер из листа 1С | B |
| `products[].marketplace` | 816 | 0 | 16,320 | 0.065% | 1 | да | Карточка, идентификация или поиск | B |
| `products[].mp_product_id` | 816 | 0 | 22,816 | 0.091% | 1 | да | Карточка, идентификация или поиск | B |
| `products[].mp_sku` | 816 | 0 | 17,136 | 0.068% | 1 | да | Карточка, идентификация или поиск | B |
| `products[].name` | 816 | 0 | 85,268 | 0.340% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].new_product_costs` | 816 | 0 | 171,749 | 0.684% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.logistics` | 816 | 0 | 141,557 | 0.564% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.logistics.locality` | 816 | 0 | 114,240 | 0.455% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.logistics.locality.covered_days` | 816 | 0 | 13,056 | 0.052% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.logistics.locality.local` | 816 | 0 | 7,344 | 0.029% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.logistics.locality.nonlocal_count` | 816 | 0 | 14,688 | 0.059% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.logistics.locality.period` | 816 | 0 | 56,304 | 0.224% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.logistics.locality.period.day` | 816 | 0 | 14,688 | 0.059% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.logistics.locality.period.end` | 816 | 0 | 14,688 | 0.059% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.logistics.locality.period.start` | 816 | 0 | 16,320 | 0.065% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.logistics.locality.unknown` | 816 | 0 | 8,976 | 0.036% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.logistics.volume_l` | 816 | 2 | 15,077 | 0.060% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.storage` | 816 | 816 | 11,424 | 0.046% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.storage.expenses` | 0 | 0 | 0 | 0.000% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.storage.period` | 0 | 0 | 0 | 0.000% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.storage.period.day` | 0 | 0 | 0 | 0.000% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.storage.period.end` | 0 | 0 | 0 | 0.000% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.storage.period.start` | 0 | 0 | 0 | 0.000% | 4 | — | Исходные данные сценария / формула | L |
| `products[].new_product_costs.storage.retained_units` | 0 | 0 | 0 | 0.000% | 4 | — | Исходные данные сценария / формула | L |
| `products[].newness` | 816 | 0 | 124,111 | 0.494% | 1,5 | да | Стаж товара / подсказка новинки | N |
| `products[].newness.first_order_day` | 816 | 180 | 23,040 | 0.092% | 1,5 | да | Стаж товара / подсказка новинки | N |
| `products[].newness.first_stock_day` | 816 | 220 | 22,720 | 0.090% | 1,5 | да | Стаж товара / подсказка новинки | N |
| `products[].newness.is_new` | 816 | 172 | 11,252 | 0.045% | 1,5 | да | Стаж товара / подсказка новинки | N |
| `products[].newness.observed_days` | 816 | 172 | 15,435 | 0.061% | 1,5 | да | Стаж товара / подсказка новинки | N |
| `products[].newness.observed_since` | 816 | 172 | 22,288 | 0.089% | 1,5 | да | Стаж товара / подсказка новинки | N |
| `products[].newness.threshold_days` | 816 | 0 | 15,504 | 0.062% | 1,5 | да | Стаж товара / подсказка новинки | N |
| `products[].price` | 816 | 0 | 823,313 | 3.279% | 2 | да | Цены, источник и статус цены | P |
| `products[].price.base_price` | 816 | 0 | 190,677 | 0.759% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.base_price.action_ids` | 816 | 0 | 12,240 | 0.049% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.base_price.action_ids[]` | 0 | 0 | 0 | 0.000% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.base_price.amount` | 816 | 14 | 12,015 | 0.048% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.base_price.attempted_at` | 816 | 0 | 35,904 | 0.143% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.base_price.currency` | 816 | 14 | 13,042 | 0.052% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.base_price.received_at` | 816 | 0 | 35,088 | 0.140% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.base_price.scheme` | 816 | 816 | 10,608 | 0.042% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.base_price.source` | 816 | 0 | 27,744 | 0.111% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.base_price.stale` | 816 | 0 | 9,792 | 0.039% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.base_price.state` | 816 | 0 | 15,476 | 0.062% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.black_price` | 816 | 0 | 194,469 | 0.775% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.black_price.action_ids` | 816 | 0 | 21,196 | 0.084% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.black_price.action_ids[]` | 1,196 | 0 | 8,372 | 0.033% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.black_price.amount` | 816 | 204 | 11,611 | 0.046% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.black_price.attempted_at` | 816 | 0 | 35,904 | 0.143% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.black_price.currency` | 816 | 204 | 12,852 | 0.051% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.black_price.received_at` | 816 | 0 | 35,088 | 0.140% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.black_price.scheme` | 816 | 204 | 11,220 | 0.045% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.black_price.source` | 816 | 204 | 22,126 | 0.088% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.black_price.stale` | 816 | 0 | 9,792 | 0.039% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.black_price.state` | 816 | 0 | 15,096 | 0.060% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.current` | 816 | 816 | 11,424 | 0.046% | 2 | да | Цены, источник и статус цены | P |
| `products[].price.green_price` | 816 | 0 | 194,450 | 0.774% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.green_price.action_ids` | 816 | 0 | 21,196 | 0.084% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.green_price.action_ids[]` | 1,196 | 0 | 8,372 | 0.033% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.green_price.amount` | 816 | 204 | 11,592 | 0.046% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.green_price.attempted_at` | 816 | 0 | 35,904 | 0.143% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.green_price.currency` | 816 | 204 | 12,852 | 0.051% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.green_price.received_at` | 816 | 0 | 35,088 | 0.140% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.green_price.scheme` | 816 | 204 | 11,220 | 0.045% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.green_price.source` | 816 | 204 | 22,126 | 0.088% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.green_price.stale` | 816 | 0 | 9,792 | 0.039% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.green_price.state` | 816 | 0 | 15,096 | 0.060% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.seller_price` | 816 | 0 | 192,309 | 0.766% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.seller_price.action_ids` | 816 | 0 | 12,240 | 0.049% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.seller_price.action_ids[]` | 0 | 0 | 0 | 0.000% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.seller_price.amount` | 816 | 14 | 12,015 | 0.048% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.seller_price.attempted_at` | 816 | 0 | 35,904 | 0.143% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.seller_price.currency` | 816 | 14 | 13,042 | 0.052% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.seller_price.received_at` | 816 | 0 | 35,088 | 0.140% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.seller_price.scheme` | 816 | 816 | 10,608 | 0.042% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.seller_price.source` | 816 | 0 | 27,744 | 0.111% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.seller_price.stale` | 816 | 0 | 9,792 | 0.039% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.seller_price.state` | 816 | 0 | 15,476 | 0.062% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].price.with_spp` | 816 | 816 | 12,240 | 0.049% | 2 | да | Цены, источник и статус цены | P |
| `products[].price.with_wallet` | 816 | 816 | 14,688 | 0.059% | 3,4 | — | Цены, источник и статус цены | P |
| `products[].rating` | 816 | 378 | 10,170 | 0.041% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].reviews_count` | 816 | 378 | 16,213 | 0.065% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].sales_days` | 816 | 172 | 12,987 | 0.052% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].stock` | 816 | 0 | 515,284 | 2.052% | 1,5 | да | Остатки, поставки, покрытие | S |
| `products[].stock.average_daily_orders` | 816 | 816 | 22,032 | 0.088% | 1,5 | да | Остатки, поставки, покрытие | S |
| `products[].stock.coverage` | 816 | 0 | 319,872 | 1.274% | 1,5 | да | Остатки, поставки, покрытие | S |
| `products[].stock.coverage.complete` | 816 | 0 | 13,056 | 0.052% | 1,5 | да | Остатки, поставки, покрытие | S |
| `products[].stock.coverage.dates` | 816 | 0 | 8,160 | 0.033% | 3,5 | — | Остатки, поставки, покрытие | S |
| `products[].stock.coverage.dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Остатки, поставки, покрытие | S |
| `products[].stock.coverage.days` | 816 | 0 | 6,528 | 0.026% | 1,5 | да | Остатки, поставки, покрытие | S |
| `products[].stock.coverage.expected_days` | 816 | 0 | 14,688 | 0.059% | 1,5 | да | Остатки, поставки, покрытие | S |
| `products[].stock.coverage.missing_dates` | 816 | 0 | 236,640 | 0.943% | 3,5 | — | Остатки, поставки, покрытие | S |
| `products[].stock.coverage.missing_dates[]` | 17,136 | 0 | 205,632 | 0.819% | 3,5 | — | Остатки, поставки, покрытие | S |
| `products[].stock.coverage.partial_dates` | 816 | 0 | 14,688 | 0.059% | 3,5 | — | Остатки, поставки, покрытие | S |
| `products[].stock.coverage.partial_dates[]` | 0 | 0 | 0 | 0.000% | 3,5 | — | Остатки, поставки, покрытие | S |
| `products[].stock.coverage.stale` | 816 | 0 | 10,608 | 0.042% | 1,5 | да | Остатки, поставки, покрытие | S |
| `products[].stock.days` | 816 | 816 | 8,976 | 0.036% | 1,2 | да | Остатки / запас, значение колонки | S |
| `products[].stock.fbo` | 816 | 0 | 6,258 | 0.025% | 1,2 | да | Остатки / запас, значение колонки | S |
| `products[].stock.fbs` | 816 | 0 | 5,718 | 0.023% | 1,2 | да | Остатки / запас, значение колонки | S |
| `products[].stock.fulfillment` | 816 | 814 | 14,686 | 0.058% | 1,2 | да | Остатки / запас, значение колонки | S |
| `products[].stock.fulfillment_locations` | 816 | 0 | 21,320 | 0.085% | 1,5 | да | Остатки, поставки, покрытие | S |
| `products[].stock.fulfillment_locations[]` | 2 | 0 | 104 | 0.000% | 1,5 | да | Остатки, поставки, покрытие | S |
| `products[].stock.fulfillment_locations[].name` | 2 | 0 | 70 | 0.000% | 1,5 | да | Остатки, поставки, покрытие | S |
| `products[].stock.fulfillment_locations[].quantity` | 2 | 0 | 28 | 0.000% | 1,5 | да | Остатки, поставки, покрытие | S |
| `products[].stock.inbound` | 816 | 816 | 11,424 | 0.046% | 1,2 | да | Остатки / запас, значение колонки | S |
| `products[].stock.inbound_partial` | 816 | 0 | 17,952 | 0.072% | 1,5 | да | Остатки, поставки, покрытие | S |
| `products[].stock.inbound_state` | 816 | 0 | 23,664 | 0.094% | 1,5 | да | Остатки, поставки, покрытие | S |
| `products[].stock.orders_21d` | 816 | 816 | 13,872 | 0.055% | 1,5 | да | Остатки, поставки, покрытие | S |
| `products[].stock.period_days` | 816 | 0 | 13,056 | 0.052% | 1,5 | да | Остатки, поставки, покрытие | S |
| `products[].stock.state` | 816 | 816 | 9,792 | 0.039% | 1,2 | да | Остатки / запас, значение колонки | S |
| `products[].stock.total` | 816 | 0 | 7,894 | 0.031% | 1,2 | да | Остатки / запас, значение колонки | S |
| `products[].storage` | 816 | 0 | 2,860,581 | 11.394% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.attempted_at` | 816 | 816 | 15,504 | 0.062% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.error` | 816 | 816 | 9,792 | 0.039% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot` | 816 | 0 | 2,813,253 | 11.205% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.article` | 816 | 0 | 17,445 | 0.069% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.days` | 816 | 0 | 2,165,059 | 8.623% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.days[]` | 24,480 | 0 | 2,134,051 | 8.500% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.days[].day` | 24,480 | 0 | 440,640 | 1.755% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.days[].expenses` | 24,480 | 0 | 389,388 | 1.551% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.days[].report_rows` | 24,480 | 0 | 373,181 | 1.486% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.days[].returned_units` | 24,480 | 0 | 440,640 | 1.755% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.days[].sold_units` | 24,480 | 0 | 343,322 | 1.367% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.expenses` | 816 | 0 | 13,379 | 0.053% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.issues` | 816 | 0 | 9,165 | 0.037% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.issues[]` | 7 | 0 | 189 | 0.001% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.observed_at` | 816 | 0 | 35,088 | 0.140% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.per_unit` | 816 | 254 | 13,428 | 0.053% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.period` | 816 | 0 | 56,304 | 0.224% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.period.day` | 816 | 0 | 14,688 | 0.059% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.period.end` | 816 | 0 | 14,688 | 0.059% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.period.start` | 816 | 0 | 16,320 | 0.065% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.report_days` | 816 | 0 | 330,207 | 1.315% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.report_days[]` | 24,459 | 0 | 293,508 | 1.169% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.report_sha256` | 816 | 0 | 66,912 | 0.267% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.retained_units` | 816 | 0 | 15,133 | 0.060% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.returned_units` | 816 | 0 | 14,713 | 0.059% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.sold_units` | 816 | 0 | 11,871 | 0.047% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.state` | 816 | 0 | 16,231 | 0.065% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.store_slug` | 816 | 0 | 17,310 | 0.069% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.snapshot.version` | 816 | 0 | 8,976 | 0.036% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].storage.stale` | 816 | 0 | 9,792 | 0.039% | 3,4,5 | — | Начисления, стоимость, актуальность | L |
| `products[].store_name` | 816 | 0 | 17,310 | 0.069% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].store_slug` | 816 | 0 | 17,310 | 0.069% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].tag` | 816 | 219 | 32,582 | 0.130% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].tag_data` | 816 | 0 | 90,279 | 0.360% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].tag_data.code` | 816 | 220 | 8,558 | 0.034% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].tag_data.ends` | 816 | 220 | 12,398 | 0.049% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].tag_data.fact` | 816 | 220 | 8,600 | 0.034% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].tag_data.goal_day` | 816 | 220 | 11,670 | 0.046% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].tag_data.goal_week` | 816 | 220 | 12,709 | 0.051% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].tag_data.plan` | 816 | 220 | 8,664 | 0.035% | 1,2 | да | Карточка, идентификация или поиск | B |
| `products[].tag_data.status` | 816 | 220 | 12,176 | 0.048% | 1,2 | да | Карточка, идентификация или поиск | B |
