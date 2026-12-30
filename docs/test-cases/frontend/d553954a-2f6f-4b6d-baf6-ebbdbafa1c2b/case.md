---
allureid: d553954a-2f6f-4b6d-baf6-ebbdbafa1c2b
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Повтор идентификатора в порядке

[План · R4](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#возврат-карточки-ozon-и-выделение-общих-хуков) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#возврат-ozon-и-общие-хуки)

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

Открыть «Экономику» ЯМ на тестовых данных. До открытия задать порядок в localStorage по ключу `checkstock.yandex.unitEconomics.blockOrder.v1`. При проверке переноса использовать чистый профиль.

## Входные данные

Сохранён JSON-массив ["chart","chart","calculator"]. Данные всех блоков доступны.

## Шаги

Открыть товар и раскрыть историю.

## Ожидаемый результат

Показаны ровно calculator, chart, history в исходном порядке. История открывается, повторов нет.
