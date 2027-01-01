---
allureid: 62c5b44b-130f-4bb1-97a8-c24dd64adbf9
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К7 · Клики при нулевой сумме

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Границы фоновой загрузки»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#границы-фоновой-загрузки)

## Предусловия

Подготовить [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) и [условия повторной загрузки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#условия-повторной-загрузки).

## Входные данные

У CPC 15 показов, 2 клика и 0 ₽. Вместо U строка 9001 без артикула с нулевым расходом. Показы и клики соответственно 15 и 2. Полные счётчики приняты на D.

## Шаги

1. Запустить синхронизацию после появления связи 9001 → A.
2. Сравнить трафик A и денежные суммы по дню с результатом после второго запуска.

## Ожидаемый результат

В трафик A дополнительно вошли 15 показов и 2 клика ровно один раз. Сумма CPC A 1 200 ₽, прибыль 4 547,12 ₽. Новых расходов и дублирования счётчиков нет.

[Автотест](../../../../tests/economics/test_ozon_advertising_breakdown.py) · `62c5b44b-130f-4bb1-97a8-c24dd64adbf9`
