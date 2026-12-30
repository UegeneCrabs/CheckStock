---
allureid: 8e0cd079-2ccc-441c-9807-c07974aa23de
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Доступный разделитель

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md) · КП 3, 4

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

Активны React-сессия и флаг ЯМ. В таблице есть товар A магазина S. Использовать тестовые ответы API v2 за выбранный период. Ключ ширины в localStorage — `checkstock.yandex.unitEconomics.drawerWidth.v1`.

## Данные

Окно 1440 px, ширина области W, сохранено 560.

## Шаги

Перейти Tab на ручку и изучить дерево доступности. Нажать ArrowLeft, ArrowRight, Home, ArrowRight, End, ArrowLeft. После каждого шага измерить ширину, резерв и прочитать ключ.

## Ожидаемый результат

Фокус на именованном вертикальном separator с минимумом 360, максимумом W − 420 и текущим размером. Последовательность 576, 560, 360, 360, W − 420, W − 420 px. Значение для скринридера, резерв и сохранённая ширина совпадают с фактической. Вкладка не меняется.
