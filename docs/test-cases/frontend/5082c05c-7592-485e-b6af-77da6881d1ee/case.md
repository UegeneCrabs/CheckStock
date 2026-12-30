---
allureid: 5082c05c-7592-485e-b6af-77da6881d1ee
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Ошибка записи настроек

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md) · КП 4

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

Активны React-сессия и флаг ЯМ. В таблице есть товар A магазина S. Использовать тестовые ответы API v2 за выбранный период. Ключ ширины в localStorage — `checkstock.yandex.unitEconomics.drawerWidth.v1`.

## Данные

Окно 1440 px. Разрешить чтение «600», запретить запись ключа.

## Шаги

Открыть товар, нажать ArrowLeft, затем потянуть до 700 px и отпустить. Прочитать ключ, переключить подробности.

## Ожидаемый результат

Последовательно видны 600, 616 и 700 px. Сбой записи не откатывает текущую ширину и не блокирует управление. В хранилище осталось «600».
