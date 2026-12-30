---
allureid: ec0895f4-4960-4ad1-951c-c1590f276905
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Повреждённый JSON порядка

[План · R4](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#возврат-карточки-ozon-и-выделение-общих-хуков) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#возврат-ozon-и-общие-хуки)

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

Открыть «Экономику» ЯМ на тестовых данных. До открытия задать порядок в localStorage по ключу `checkstock.yandex.unitEconomics.blockOrder.v1`. При проверке переноса использовать чистый профиль.

## Входные данные

В ключе порядка незавершённый JSON `[`. Есть история.

## Шаги

Открыть карточку, перенести history вверх и перезагрузить.

## Ожидаемый результат

До переноса порядок calculator, chart, history. После него сохранён корректный массив calculator, history, chart, который восстановлен без ошибки.
