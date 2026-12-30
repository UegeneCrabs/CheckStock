---
allureid: 0d66ac98-7037-4b87-9b35-b23aaa797775
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Резервные данные и предупреждения

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md) · КП 1, 5

[Автотест](../../../../frontend/tests/integration/yandex-calculator.test.tsx)

## Предусловия

Активны React-сессия и флаг ЯМ. В таблице есть товар A магазина S. Использовать тестовые ответы API v2 за выбранный период.

## Данные

FBY. В values задать purchase_price 0, fulfillment_cost null, logistics_total 0. В result передать margin −125, roi −25 и две строки «Нет данных по ФФ» и «Расчёт неполный».

## Шаги

Открыть расчёт, прочитать сводку и включить подробности. Сравнить значения и предупреждения в двух режимах.

## Ожидаемый результат

В шапке FBY. Закупка и логистика равны 0 ₽, ФФ «—». Прибыль −125 ₽ и ROI −25 % выделены как отрицательные. Оба сообщения целиком рядом со сводкой, без замены пропусков нулями.
