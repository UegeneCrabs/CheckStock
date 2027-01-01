---
allureid: d0a8cbfa-2346-4c74-90c7-6d5385eef93b
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К3 · При нуле выкупов нет обязательного отчёта

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Пропуски и качество расчёта»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#пропуски-и-качество-расчёта)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

У A нет заказов, есть U в CPC и часть собственных сумм. Нет `all_products`. Закрыть FBO и FBS без заказов, не задавать `daily_profit_rub`. Подтвердить положительный исторический остаток A за D для включения в P независимо от расхода.

## Шаги

1. Сравнить день A при полном наборе отчётов и после удаления `all_products`.
2. Проверить результат в детализации прибыли и графике без резервной цифры.

## Ожидаемый результат

При полном наборе прибыль −2 952,88 ₽. При пропуске `expected_buyouts=0`, `advertising_spend=null`, в `missing` остаётся `advertising_spend`, в детализации `available=false`, `complete=false`. Прибыль и `margin_rub` отсутствуют.

[Автотест](../../../../tests/economics/test_ozon_margin.py) · `d0a8cbfa-2346-4c74-90c7-6d5385eef93b`
