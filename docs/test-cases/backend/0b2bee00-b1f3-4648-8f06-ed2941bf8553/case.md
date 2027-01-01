---
allureid: 0b2bee00-b1f3-4648-8f06-ed2941bf8553
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К7 · Показы без расхода

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Границы фоновой загрузки»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#границы-фоновой-загрузки)

## Предусловия

Подготовить [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) и [условия повторной загрузки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#условия-повторной-загрузки).

## Входные данные

У CPC 15 показов, 0 кликов и 0 ₽. Вместо U строка 9001 без артикула с нулевым расходом. Показы и клики соответственно 15 и 0. Полные счётчики приняты на D.

## Шаги

1. Запустить синхронизацию после появления связи 9001 → A.
2. Сравнить трафик A и денежные суммы по дню с результатом после второго запуска.

## Ожидаемый результат

В трафик A дополнительно вошли 15 показов и ноль кликов ровно один раз. Сумма CPC A 1 200 ₽, прибыль 4 547,12 ₽. Новых расходов и дублирования счётчиков нет.

[Автотест](../../../../tests/economics/test_ozon_advertising_breakdown.py) · `0b2bee00-b1f3-4648-8f06-ed2941bf8553`
