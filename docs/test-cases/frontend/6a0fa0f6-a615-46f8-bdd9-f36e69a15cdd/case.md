---
allureid: 6a0fa0f6-a615-46f8-bdd9-f36e69a15cdd
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Некорректная ширина «-80»

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md) · КП 4

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

Активны React-сессия и флаг ЯМ. В таблице есть товар A магазина S. Использовать тестовые ответы API v2 за выбранный период. Ключ ширины в localStorage — `checkstock.yandex.unitEconomics.drawerWidth.v1`.

## Данные

Записать в ключ строку «-80» перед загрузкой страницы.

## Шаги

Открыть товар, измерить ширину. Нажать ArrowLeft на ручке и перезагрузить страницу. Снова открыть товар.

## Ожидаемый результат

Сначала ширина и резерв равны 550 px. Нет ошибки или частичного разбора строки. После нажатия и повторного открытия ширина 566 px, ключ содержит «566».
