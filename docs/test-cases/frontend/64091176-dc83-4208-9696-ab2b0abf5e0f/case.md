---
allureid: 64091176-dc83-4208-9696-ab2b0abf5e0f
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Общий выбор в профиле

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md) · КП 4

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

Активны React-сессия и флаг ЯМ. В таблице есть товар A магазина S. Использовать тестовые ответы API v2 за выбранный период. Ключ ширины в localStorage — `checkstock.yandex.unitEconomics.drawerWidth.v1`.

## Данные

Окно 1440 px, один профиль и origin, товары A и B магазина S и C магазина T.

## Шаги

Перетащить до 682 px и отпустить. Проверить ключ. Закрыть и открыть A, затем B и C. Перезагрузить страницу и снова открыть C.

## Ожидаемый результат

В localStorage строка «682» без единиц. После каждого открытия показан выбранный товар, ширина и резерв равны 682 px.
