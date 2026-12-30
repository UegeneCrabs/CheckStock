---
allureid: 4c6a24e4-1862-4289-b251-9d95908d2615
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Приоритет результата при отсутствии полей калькулятора

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md) · КП 1, 2

[Автотест](../../../../frontend/tests/integration/yandex-calculator.test.tsx)

## Предусловия

Активны React-сессия и флаг ЯМ. В таблице есть товар A магазина S. Использовать тестовые ответы API v2 за выбранный период.

## Данные

Без calculator_values передать values.purchase_price 470, calculator_result.margin 17, result.margin 888 и result.roi 80.

## Шаги

Открыть товар и сопоставить закупку со сводкой. Переключить подробности.

## Ожидаемый результат

Закупка 470 ₽, прибыль 17 ₽ и ROI «—» в обоих режимах. Значения 888 и 80 не подмешаны.
