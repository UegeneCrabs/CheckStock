---
allureid: 42442ffc-df0f-492c-8453-a482bb532438
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К3, К4 · Отбор в сводке агентов

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Отчёты и выборка»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#отчёты-и-выборка)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

`profit-summary` по S. Кроме A и B есть товар с нулевым ТО и товар без цены. Добавить C с положительным остатком, полным расчётом, нулём заказов и собственной рекламой 40 ₽. У F есть положительный `orders_amount`, но нет цены продавца. У всех четырёх `orders_complete=true`.

## Шаги

1. Получить `profit-summary` для `marketplace=OZON` за D с полным покрытием заказов.
2. В `rows` найти S, сверить `current` с полным списком `profit`. Повторить на контрольном наборе без товара с пропуском цены.

## Ожидаемый результат

`ordered_products_report_margin=10000`, `margin_included_products=2`. При отсутствии цены `margin_excluded_products=1`, `margin_complete=false`. После удаления этой строки исключено 0, `margin_complete=true`, сумма та же. Нулевой ТО не увеличивает ни один счётчик.

[Автотест](../../../../tests/web/test_ozon_margin_api.py) · `42442ffc-df0f-492c-8453-a482bb532438`
