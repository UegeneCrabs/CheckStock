---
allureid: 094a7bad-6b02-419b-9a36-19e6b3110027
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К5 · Недельный калькулятор при U в cpc

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Независимые правила рекламы и доступа»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#независимые-правила-рекламы-и-доступа)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

За неделю только на D есть суммы A и U в `cpc`. За остальные шесть дней T−7…T−1 подтвердить нулевые оборот и расходы. Общий ТО после отмен 20 000 ₽, эффективный выкуп 50%, неизвестных отмен нет.

## Шаги

1. Получить полную карточку A за D и открыть данные `calculator` за семь закрытых дней.
2. Сверить расходы блоков, их ДРР и рекламную неделю с дневной маржой A.

## Ожидаемый результат

`advertising_week.complete=false`, D в частичных датах. `advertising_week.spend`, `total_drr`, `click_spend` и `clicks.drr` равны `null`. В `order_spend` остаётся 1 752,88 ₽, ДРР блока 17,5288%. Прибыль за D по-прежнему 4 547,12 ₽ без пометки.

[Автотест](../../../../tests/ozon/test_drr.py) · `094a7bad-6b02-419b-9a36-19e6b3110027`
