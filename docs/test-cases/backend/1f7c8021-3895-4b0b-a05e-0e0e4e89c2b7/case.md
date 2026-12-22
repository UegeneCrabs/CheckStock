---
allureid: 1f7c8021-3895-4b0b-a05e-0e0e4e89c2b7
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-D15 · XLSX целевых цен сохраняет порядок выбранных товаров

[КП20](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#дополнение-к-спецификации-dto-для-полей-отклонённых-tp010) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#переход-на-именованные-dto).

## Предусловия

В `alpha` и `beta` есть один и тот же `SKU` с различимыми названиями или ценами. Оба кабинета доступны пользователю. В отчёте есть ещё один товар, отсутствующий в выборе.

## Входные данные

`POST /api/unit-economics-1c/yandex-market/reports/target-price.xlsx` с `{"rows":[{"store_slug":"beta","article":"SKU"},{"store_slug":"alpha","article":"SKU"}]}`.

## Шаги

Выгрузить и разобрать книгу. Сравнить строки и колонки с исходной версией и с JSON отчёта для выбранных ключей.

## Ожидаемый результат

Лист «Целевая цена ЯМ» содержит две товарные строки в порядке `beta/SKU`, `alpha/SKU`, каждая со своими значениями. Заголовки колонок и типы значений совпадают с исходной книгой. Третья товарная строка отсутствует.

Автотест — [`test_target_book`](../../../../tests/web/routers/test_yandex_reports.py).
