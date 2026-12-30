---
allureid: 7c717239-999d-48f5-84d8-74d32b960973
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# История временно отсутствует

[План · R4](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#возврат-карточки-ozon-и-выделение-общих-хуков) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#возврат-ozon-и-общие-хуки)

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

Открыть «Экономику» ЯМ на тестовых данных. До открытия задать порядок в localStorage по ключу `checkstock.yandex.unitEconomics.blockOrder.v1`. При проверке переноса использовать чистый профиль.

## Входные данные

Сохранён порядок history, calculator, chart. У A есть дни, у B нет дней.

## Шаги

Открыть A, затем B, поменять у B местами chart и calculator. Вернуться к A после перезагрузки.

## Ожидаемый результат

У B нет дневной секции и недоступных целей переноса. Само скрытие не меняет ключ. После перестановки сохранён полный массив history, chart, calculator. У A все три секции в этом порядке.
