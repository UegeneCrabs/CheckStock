---
allureid: 12d49bee-c8e5-426e-8d29-b89749ae2888
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К7 · Нулевая строка без активности

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Границы фоновой загрузки»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#границы-фоновой-загрузки)

## Предусловия

Подготовить [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) и [условия повторной загрузки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#условия-повторной-загрузки).

## Входные данные

У 9001 нет артикула, расход, показы и клики равны нулю. Заменить U нулевой строкой CPC, счётчики получены. В этом цикле нет других причин перечитывать D.

## Шаги

1. Выполнить штатный запуск на полностью закрытой истории.
2. Сверить запросы по D и прибыль A с контрольным запуском без строки.

## Ожидаемый результат

Новых запросов к Seller или Performance из-за этой строки нет. Прибыль A 4 547,12 ₽, нет потерянных сумм.

[Автотест](../../../../tests/economics/test_ozon_advertising_breakdown.py) · `12d49bee-c8e5-426e-8d29-b89749ae2888`
