---
allureid: e90d532e-ae6a-457d-a699-6a30e1b19e28
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Акции выбранного товара

[План · R2](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#возврат-карточки-ozon-и-выделение-общих-хуков) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#возврат-ozon-и-общие-хуки)

[Автотест](../../../../frontend/tests/integration/ozon-calculator-layout.test.tsx)

## Предусловия

Открыть React Ozon без флага макета. Все ответы API подменить, записывать запросы, исключить реальные операции.

## Входные данные

GOGOL/A-17, одна акция «Весна» с ценой 870 ₽. Первый ответ /promotions — 502.

## Шаги

Открыть экономику, затем «Акции». Задержать ответ, вернуть ошибку, повторить и раскрыть акцию.

## Ожидаемый результат

До выбора вкладки запросов акций нет. Загрузка сменяется ошибкой. Оба GET /promotions содержат store=GOGOL и article=A-17. После повтора видны «Весна», 870 ₽ и детали. Вступления в акцию и записи цены нет.
