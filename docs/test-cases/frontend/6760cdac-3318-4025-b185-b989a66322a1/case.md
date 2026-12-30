---
allureid: 6760cdac-3318-4025-b185-b989a66322a1
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Сенсорное изменение ширины

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md) · КП 3, 4

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

Активны React-сессия и флаг ЯМ. В таблице есть товар A магазина S. Использовать тестовые ответы API v2 за выбранный период. Ключ ширины в localStorage — `checkstock.yandex.unitEconomics.drawerWidth.v1`.

## Данные

Сенсорный указатель, окно 1440 px, сохранено 560. Открыта карточка.

## Шаги

Коснуться ручки, сдвинуть палец влево на 80 CSS px, отпустить. Новым касанием прокрутить тело вертикально.

## Ожидаемый результат

Шторка расширена до 640 px, правая граница на месте. До отпускания сохранено 560, после него 640. Прокрутка тела работает и ширина не меняется.
