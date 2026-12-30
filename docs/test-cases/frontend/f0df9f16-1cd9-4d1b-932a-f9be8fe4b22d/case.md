---
allureid: f0df9f16-1cd9-4d1b-932a-f9be8fe4b22d
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Неполный ответ калькулятора

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md) · КП 1, 2

[Автотест](../../../../frontend/tests/integration/yandex-calculator.test.tsx)

## Предусловия

Активны React-сессия и флаг ЯМ. В таблице есть товар A магазина S. Использовать тестовые ответы API v2 за выбранный период.

## Данные

calculator_values содержит только fulfillment_cost 0, values содержит purchase_price 555 и fulfillment_cost 40. В result только roi 0, margin отсутствует.

## Шаги

Открыть карточку, затем раскрыть подробности и сверить те же строки.

## Ожидаемый результат

ФФ 0 ₽, закупка и чистая прибыль «—», ROI 0 % без отрицательного выделения. Нет подстановки 555 или 40 из соседнего объекта и вычисленного итога.
