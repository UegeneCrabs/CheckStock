---
allureid: 0d86d54b-aafc-4565-bc98-4d2ba52de3dd
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Сужение окна во время жеста

[План · R5](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#возврат-карточки-ozon-и-выделение-общих-хуков) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#возврат-ozon-и-общие-хуки)

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

Использовать тестовый стенд ЯМ с измеримой .ue1c-page и журналом записей localStorage. Штатный ключ — `checkstock.yandex.unitEconomics.drawerWidth.v1`.

## Входные данные

Окно 1440 px, сохранено 580 px. Включён учёт записей.

## Шаги

Потянуть до 700 px, до отпускания сузить окно до 1050 px. Отпустить и вернуть 1440 px.

## Ожидаемый результат

Захват снят, ручка скрыта в узком режиме. После возврата ширина 580 px, ни одной записи от прерванного жеста.
