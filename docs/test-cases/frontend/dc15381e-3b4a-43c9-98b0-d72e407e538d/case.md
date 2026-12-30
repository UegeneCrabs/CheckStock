---
allureid: dc15381e-3b4a-43c9-98b0-d72e407e538d
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Потеря захвата указателя

[План · R5](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#возврат-карточки-ozon-и-выделение-общих-хуков) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#возврат-ozon-и-общие-хуки)

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

Использовать тестовый стенд ЯМ с измеримой .ue1c-page и журналом записей localStorage. Штатный ключ — `checkstock.yandex.unitEconomics.drawerWidth.v1`.

## Входные данные

Ширина 580 px при окне 1440 px, журнал записей ключа ширины очищен.

## Шаги

Начать жест, довести до 700 px, потерять захват (lostpointercapture), затем отпустить указатель.

## Ожидаемый результат

Предпросмотр отменён, панель и резерв снова 580 px. До нового захвата нет записи, включая повторную запись 580.
