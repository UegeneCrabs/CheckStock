---
allureid: fb25ea49-0b12-4b15-a353-566b0f4b59d6
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# К7 · Доступность настроек графика

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#ревью-компонентов-ям) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#ревью-компонентов-ям) · [Автотест](../../../../frontend/tests/integration/calculator-preview.test.tsx)

## Предусловия

Открыта вкладка экономики ЯМ.

## Входные данные

Пустой список, день без показателей, затем день с нулём заказов.

## Шаги

Последовательно показать три набора данных. При нуле нажать настройки.

## Ожидаемый результат

В первых двух состояниях видна заглушка без кнопки настроек. При нуле кнопка открывает связанную панель показателей.
