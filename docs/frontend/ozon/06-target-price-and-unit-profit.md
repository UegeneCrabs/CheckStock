# Target Price и Unit Profit

Пути ниже начинаются с `/api/unit-economics-1c/ozon`, кроме явно указанных файловых маршрутов. Даты расчёта и источник итогов берите из ответа. [Точные схемы и query](17-route-reference.md)

## Target Price

| Запрос | Параметры, ответ и эффект |
|---|---|
| `GET /reports/target-price` | `store` и `article` необязательны, пустые значения выбирают доступную область. Магазин и артикул адресуют товар; магазин без артикула отдаёт его набор, без обоих — общий отчёт. `OzonTargetReport` с `period_from`, `period_to`, `rows`. Период берётся из серверного окна рекламы завершённых дней, параметров дат у метода нет |
| `GET /reports/target-price/settings/{store}` | `OzonGoalSettings` с числовой `revision` кабинета и `values` целей |
| `PUT /reports/target-price/settings/{store}` | `OzonGoalSettingsChange` с `revision` и содержимым секции целей, включая `target_roi_by_code`, если оно редактируется. Конфликт общей версии кабинета даёт `409 settings_conflict` |
| `POST /reports/target-price/{store}/preview` | `OzonTargetPreview` с `article`, `target_drr_percent`, `target_roi_percent` и необязательными `values` сценария. Возвращает `OzonTargetReport`. Это вычисление без записи индивидуальной цели. Товар без строки даёт `404 not_found` |
| `PUT /reports/target-price/{store}/targets` | `OzonTargetChange`: `article`, строковая `revision` (пустая при создании первой записи), две nullable-цели. `OzonTargetRecord` возвращает новую строковую версию. Укажите оба значения, которые должны остаться в записи |
| `DELETE /reports/target-price/{store}/targets` | `article` обязателен, `revision` передайте из `target_revision` строки или последнего сохранения. Это сохранение двух null с новой версией. У товара восстанавливается наследование |
| `POST /reports/target-price.xlsx` | `OzonTargetExport.rows[]` с `store_slug` и `article`. Сервер перечитывает выбранные ключи и возвращает XLSX. [Файловый контракт](10-analytics-and-exports.md) |

У товара `null` даёт наследование. ДРР берётся из цели товара или кабинета, ROI учитывает код товара и общие цели кабинета. `target_overridden` и `target_revision` описывают строку цели. Не используйте вместо версии цели числовую версию кабинета. Повтор PUT со старой версией или создание, когда запись уже существует, даёт `409`. Перечитайте строку перед повтором. Если значения нужно сбросить, выполните DELETE с актуальной версией.

Колонки включают `current_price`, `current_drr`, `current_roi`, `target_price`, `target_retail_price`, `target_spp_price`, `target_actual_roi`, `target_drr`, `target_roi`, исходные параметры `source_values`, `calculator_values` и диагностику `issues`, `missing`, `current_missing`. Закупка, цена или исходные расходы могут отсутствовать, цель может быть недостижима на текущих параметрах. Не подставляйте текущую цену вместо null расчётной цели. Покажите рассчитанную цену из ответа и отдельно запросите подтверждение, если пользователь переходит к операции цены.

## Unit Profit

`GET /reports/unit-profit` принимает следующий query.

| Параметр | Контракт |
|---|---|
| `date_from`, `date_to` | Независимые умолчания — текущая московская дата. Явно передавайте обе границы для произвольного периода. Включительно, максимум 366 дней, до текущего дня включительно |
| `store`, `subject`, `manager`, `article` | Массивы повторяющихся ключей. Пустая область магазина выбирает доступные кабинеты, литерал `all` игнорируется при выборе магазина. Выбирайте варианты из ответа фильтров |
| `group_by` | `product` по умолчанию или `subject` |
| `daily_details` | false по умолчанию. При true доступны дневные расчёты отдельной строки |
| `page`, `page_size` | 1 и 50 по умолчанию. Максимум `page_size=100`. Пагинация включается только в сочетании `daily_details=true&group_by=product`. Выход за последнюю страницу приводит к последней доступной. Читайте `pagination.enabled,page,page_size,total_count,total_pages` |

`rows` сортируются по нетто-обороту до группировки, итоги `totals` относятся к отфильтрованной выборке. Во внутренний набор отчёта попадают товары с данными о движении, рекламе или запасах по условиям сервиса. В обычном ответе `category_rows` остаётся пустым, при выборе группировки категории приходят в `rows`. При выключенной детализации `daily_calculations` пуст. Отчёт возвращает поля покрытия маржи, `unavailable_days` и `category_unavailable_stores`. Последнее поле сигнализирует о частичных категориях при HTTP 200. Фильтр категории может временно скрыть часть строк.

`GET /reports/unit-profit/filters` принимает общую схему query, но область справочного результата определяется выбранными магазинами. Используйте `filters.subjects`, `filters.managers`, `filters.articles` и `category_unavailable_stores`. Получение вариантов не зависит от полного отчёта.

`GET /sales/unit-economics-1c/ozon/reports/unit-profit.xlsx` использует фильтры, строит полную выборку с детализацией и отдельными категориями. Выгрузка не использует размер обычной страницы как границу файла. [Запросы и фактический HTTP](examples/README.md)
