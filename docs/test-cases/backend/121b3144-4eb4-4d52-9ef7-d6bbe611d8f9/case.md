---
allureid: 121b3144-4eb4-4d52-9ef7-d6bbe611d8f9
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К6, К7 · Расход и возврат с нулевой суммой

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Повторное сопоставление»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#повторное-сопоставление)

## Предусловия

Подготовить [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) и [условия повторной загрузки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#условия-повторной-загрузки).

## Входные данные

Без артикула +59,94 и −59,94 ₽ по разным SKU одного вида. Вместо U задать два факта CPC по 9001 и 9002. В дневной SQLite принятая версия имеет отдельные исключения разных знаков.

## Шаги

1. При нулевом `unallocated_kopecks` подтвердить две исходные строки по отдельности.
2. Добавить связи 9001 → A и 9002 → B. Выполнить повтор дважды и перечитать детали и суммы.

## Ожидаемый результат

Положительный факт перенесён A, отрицательный B. По CPC 1 259,94 ₽ и −59,94 ₽, всего 1 200 ₽. Прибыль A 4 487,18 ₽, B 5 512,82 ₽. Не осталось ненулевых непривязанных строк, второй запуск даёт те же числа.

[Автотест](../../../../tests/economics/test_ozon_advertising_breakdown.py) · `121b3144-4eb4-4d52-9ef7-d6bbe611d8f9`
