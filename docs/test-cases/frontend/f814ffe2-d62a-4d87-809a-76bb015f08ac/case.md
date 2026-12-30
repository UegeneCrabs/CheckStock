---
allureid: f814ffe2-d62a-4d87-809a-76bb015f08ac
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Параметры и переход к связанному товару

[План · R2](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#возврат-карточки-ozon-и-выделение-общих-хуков) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#возврат-ozon-и-общие-хуки)

[Автотест](../../../../frontend/tests/integration/ozon-calculator-layout.test.tsx)

## Предусловия

Открыть React Ozon без флага макета. Все ответы API подменить, записывать запросы, исключить реальные операции.

## Входные данные

У GOGOL/A-17 закупка 400 ₽. В /related один доступный в каталоге B-18 того же магазина с закупкой 510 ₽. Период 7 дней.

## Шаги

Открыть «Параметры», затем «Связанные товары». Перейти к B-18 и открыть его параметры.

## Ожидаемый результат

Сначала показаны 400 ₽. GET /related для GOGOL/A-17 идёт только при выборе вкладки. Новая карточка запрошена с store=GOGOL, article=B-18, period_days=7 и stock=all. Шапка и 510 ₽ принадлежат B-18.
