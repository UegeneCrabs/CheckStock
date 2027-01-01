---
allureid: 109ec6c8-21ce-49c9-aad8-7d88659e343e
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К4 · Прибыль для агентов

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Отчёты и выборка»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#отчёты-и-выборка)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

`profit` за D по S с разбиением на страницы по товару.

## Шаги

1. Запросить `profit` для Ozon за D, последовательно прочитать обе страницы с одинаковым отбором по S и датам.
2. Сверить возвращённые строки с P и `context.website_totals`.

## Ожидаемый результат

A и B по одному разу, прибыль 4 547,12 и 5 452,88 ₽, у обеих строк `margin_complete=true`. Итог до пагинации 10 000 ₽, ROI 200%, `margin_complete=true`. Нет `daily_calculations` и вычета U. `orders_complete` определяется заказами.

[Автотест](../../../../tests/web/test_ozon_margin_api.py) · `109ec6c8-21ce-49c9-aad8-7d88659e343e`
