---
allureid: b144c2aa-061c-409c-b46d-1649a2242265
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К5 · Недельный калькулятор при U в cpo_all

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Независимые правила рекламы и доступа»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#независимые-правила-рекламы-и-доступа)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

За неделю только на D есть суммы A и U в `cpo_all`. За остальные шесть дней T−7…T−1 подтвердить нулевые оборот и расходы. Общий ТО после отмен 20 000 ₽, эффективный выкуп 50%, неизвестных отмен нет.

## Шаги

1. Получить полную карточку A за D и открыть данные `calculator` за семь закрытых дней.
2. Сверить расходы блоков, их ДРР и рекламную неделю с дневной маржой A.

## Ожидаемый результат

`advertising_week.complete=false`, D в частичных датах. `advertising_week.spend`, `total_drr`, `order_spend` и `orders.drr` равны `null`. В `click_spend` остаётся 1 200 ₽, ДРР блока 12%. Прибыль за D по-прежнему 4 547,12 ₽ без пометки.

[Автотест](../../../../tests/ozon/test_drr.py) · `b144c2aa-061c-409c-b46d-1649a2242265`
