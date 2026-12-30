---
allureid: 31aca340-49bb-4110-86a0-0c62891741e1
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# К6 · Черновик подробного расчёта

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#ревью-компонентов-ям) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#ревью-компонентов-ям) · [Автотест](../../../../frontend/tests/integration/calculator-preview.test.tsx)

## Предусловия

Открыт макет ЯМ с подробностями.

## Входные данные

Скидка СПП 13,5 %, категория «Посуда для кухни».

## Шаги

Ввести скидку, выбрать категорию, выключить и включить подробности. Закрыть и заново открыть карточку.

## Ожидаемый результат

Скрытые поля недоступны. После раскрытия оба значения сохранены. После нового открытия снова 10 % и «Техника для кухни».
