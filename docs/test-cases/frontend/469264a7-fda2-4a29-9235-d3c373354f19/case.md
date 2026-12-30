---
allureid: 469264a7-fda2-4a29-9235-d3c373354f19
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Отмена жеста

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md) · КП 3, 4

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

Активны React-сессия и флаг ЯМ. В таблице есть товар A магазина S. Использовать тестовые ответы API v2 за выбранный период. Ключ ширины в localStorage — `checkstock.yandex.unitEconomics.drawerWidth.v1`.

## Данные

Окно 1440 px, сохранено 580. Включены подробности.

## Шаги

Потянуть до 720 px, вызвать pointercancel, двигать указатель и отпустить. Начать новый жест вправо на 20 px и завершить.

## Ожидаемый результат

После отмены ширина и резерв снова 580 px, ключ остаётся 580. По журналу setItem до следующего жеста записей ключа ширины нет. Движение до нового захвата ничего не меняет. Подробности открыты. Новый жест сохраняет 560 px.
