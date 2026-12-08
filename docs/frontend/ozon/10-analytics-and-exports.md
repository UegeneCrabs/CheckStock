# Аналитика, заметки и XLSX

## Аналитика

Префикс `/api/analytics/ozon`. Основные GET используют доступные магазины авторизованного пользователя, отдельных query-фильтров магазина у недельных отчётов нет. Фильтры и сортировки экрана относятся к отображению. `week` необязателен, текущая неделя берётся по Москве; дата внутри недели приводится к понедельнику. Для ключа комментария требуется понедельник. Доступный понедельник начинается с `2000-01-03`, будущая неделя отклоняется.

| Метод и суффикс | Запрос | Ответ и источник |
|---|---|---|
| GET `/analyzer` | `week` | `OzonAnalyticsAnalyzer`: строки товаров и дней, показатели заказов, воронки, остатков, рекламы, прогноз, заметки и доступность источников |
| GET `/ephemerides` | `week` | `OzonAnalyticsEphemerides` с показателями недель, сравнением и комментариями |
| GET `/ephemerides/comments` | `week` | `OzonAnalyticsHistory` с историей в доступной области |
| GET `/ephemerides/comments/revisions` | `store`, `article`, `week`, `kind` | `OzonAnalyticsCommentRevisionsResponse`, ревизии указанной ячейки |
| PUT `/ephemerides/comments` | Те же ключи и `text`, `version` в body | Новый `OzonAnalyticsCommentResponse`. Виды `competitor`, `decision`, `next`. Решение редактируется только для текущей недели, старая версия даёт `409` |
| POST `/analyzer/notes` | `store`, `article`, `day`, `note` | `OzonAnalyticsNoteResponse`; день должен быть текущим московским |
| PUT `/analyzer/notes/{note_id}` | Положительный ID, `note`, `previous_note` | Проверяются доступ к товару, текущий день заметки и исходный текст. Доступ к заметке наследуется от товара |
| GET и PUT `/settings/{store}` | У PUT `OzonAnalyticsForecastSettings` с `revision`, `hourly_d_coefficients` | Коэффициенты по часам. Конфликт общей версии кабинета, при успехе пересчитать анализатор |
| GET `/sales-api` | `date_from` и `date_to` вместе либо обе опущены. Максимум 366 дней включительно, по текущий день | `OzonAnalyticsSales`. По умолчанию стандартное недавнее окно. Строки продаж, источники и признаки полноты отличаются от оценки заказов в экономике |

Недельные и аналитические отчёты используют прямое выполнение с допуском, источник воронки имеет отдельные даты публикации. Аналитический день трафика может происходить из UTC-источника. Неполные данные размечаются на уровне серии/строки. Устаревший текст заметки и несовпадающая версия комментария дают конфликт. `GET/PUT /api/unit-economics-1c/product-comments/OZON` относится к общему комментарию товара в экономике и использует `store_slug`, `article`, `text`. `POST /api/unit-economics-1c/product-comments/OZON/import` принимает JSON `{"comments":[...]}` и возвращает принятые ключи; это импорт отсутствующих комментариев.

## XLSX

| Метод и URL | Вход | Успех |
|---|---|---|
| GET `/sales/unit-economics-1c/ozon/reports/unit-profit.xlsx` | Query `OzonProfitQuery` как у JSON. Сессионный доступ и выбранные магазины | Полная книга Unit Profit с деталями, `ozon_unit_profit_<date_from>_<date_to>.xlsx` |
| POST `/api/unit-economics-1c/ozon/reports/target-price.xlsx` | JSON `OzonTargetExport` с массивом `rows`, каждый элемент — `store_slug`, `article`. Проверяется доступ к магазинам | Книга Target Price по выбранным ключам, `ozon_target_price_<московская дата>.xlsx` |

Оба ответа имеют `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` и `Content-Disposition: attachment` с именем файла. JSON-ответ Unit Profit не является полным набором выгрузки. При ошибке проверяйте код и тип, сначала обработайте ошибку, а сохранение файла запускайте только на успешном бинарном ответе. Сетевой таймаут может завершить выдачу у клиента до готовности книги. Допуск удерживается на подготовке. Не запускайте несколько одинаковых экспортов без пользовательского действия.

На тесте оба файла прошли проверку ZIP и содержат `xl/workbook.xml`. Фактический OpenAPI местами декларирует пустую JSON-схему для `Response`; это расхождение описано в [справочнике ошибок и контрактов](13-errors-and-freshness.md). [Проверенные файлы и запросы](examples/README.md)
