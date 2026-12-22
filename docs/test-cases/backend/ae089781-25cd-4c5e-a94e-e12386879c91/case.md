---
allureid: ae089781-25cd-4c5e-a94e-e12386879c91
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-D10 · Отчёт по категориям сохраняет агрегаты без детализации товаров

[КП20](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#дополнение-к-спецификации-dto-для-полей-отклонённых-tp010) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#переход-на-именованные-dto).

## Предусловия

Авторизованный доступ к двум категориям. Категория А содержит два активных товара с оборотами 100 и 300, категория Б — один активный товар с оборотом 200. Заказы и отмены за фиксированный период подтверждены; отмен нет.

## Входные данные

`GET /api/unit-economics-1c/yandex-market/reports/unit-profit` с `group_by=subject`, `daily_details=1`, `page=2`, `page_size=25` и датами фикстуры.

## Шаги

Получить групповой ответ и сравнить строки категорий и общий итог с товарным режимом и исходным групповым ответом на той же фикстуре.

## Ожидаемый результат

В `rows` две категории с оборотами 400 и 200 и итог 600 в `totals`. Сохраняются остальные показатели категорий и полноты из эталона. `group_by` равно `subject`, `daily_details` равно `false`, `pagination.enabled` равно `false`, `pagination.page` равно `1`, а `category_rows` равно `[]`.

Автотест — [`test_categories`](../../../../tests/web/routers/test_yandex_reports.py).
