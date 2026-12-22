---
allureid: 817576a6-df3a-49f9-bd8e-f80d0fd6adb9
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-D16 · Импорт сохраняет закупку, явный ноль и произвольный JSON источника

[КП20](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#дополнение-к-спецификации-dto-для-полей-отклонённых-tp010) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#переход-на-именованные-dto).

## Предусловия

Изолированная БД и локальная подстановка чтений 1С. `alpha/SKU-A` активен, ранее сохранена `initial:FBY.purchase_price: 100` и ручная настройка. `alpha/SKU-B` неактивен. Зафиксировать исходные значения и дату.

## Входные данные

Файл старого формата с двумя строками FBY. Строка `SKU-A` задаёт `values: {"purchase_price":999,"fulfillment_cost":0}` и `source: [{"row":7,"extra":null},4]`. У `SKU-B` заданы отличимые значения. Подготовить повторный файл с другим `source` для `SKU-A`.

## Шаги

1. Запустить `python -m scripts.imports.import_yandex_economics --input <файл>` в тестовом окружении. Сверить stdout, записи источников, ручные настройки и снимки.
2. Повторить запуск с изменённым `source`; сравнить записи первого и второго импорта. Сверить с исходной версией на отдельной копии тех же данных.

## Ожидаемый результат

В stdout `imported: 1`, `skipped_inactive: 1`, `captured` совпадает с числом записанных снимков. В `initial:FBY` сохраняется закупка `100`, ФФ остаётся числом `0`, ручная настройка совпадает с исходной. В `migration:FBY` сохраняется весь исходный массив, в том числе вложенный `null`, повторный импорт оставляет исходные метаданные. Для неактивного товара записи импорта отсутствуют.

Автотест — [`test_import`](../../../../tests/web/routers/test_yandex_reports.py).
