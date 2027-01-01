---
allureid: 8739f1a3-079c-4bc5-b14d-4bf7a73680f9
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К4 · Детализация для агентов

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Отчёты и выборка»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#отчёты-и-выборка)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

`ozon-profit-details` за D с фильтром A.

## Шаги

1. Запросить детализацию A за D, найти в ответе дневные вычисления.
2. Сопоставить `daily_calculations`, строку, `context.website_totals` и дневную детализацию P с тем же отбором.

## Ожидаемый результат

Одна строка, за D реклама 2 952,88 ₽, на выкуп 984,29 ₽, прибыль 4 547,12 ₽. `available=true`, `complete=true`, диагностика пуста. Строка и итог полны, в обоих `margin=4547.12`, отсутствует дополнительный расход.

[Автотест](../../../../tests/web/test_ozon_margin_api.py) · `8739f1a3-079c-4bc5-b14d-4bf7a73680f9`
