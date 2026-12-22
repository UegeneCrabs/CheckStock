---
allureid: 2d7abc38-4578-479f-9c55-80a2b765e6dd
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-F04 · Маржа за период видна при неизвестной базе ROI (КП3, КП5)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md)

[Автотест](../../../../frontend/tests/integration/yandex-economics-v2.test.tsx).

## Предусловия

Действуют React-сессия и флаг ЯМ. В магазине есть одна активная строка A/S с количеством выкупов больше нуля.

## Данные

Пакетный расчёт за три дня содержит `margin: 90`, `profit: 90`, `roi: null`, `roi_purchase_value: null`, `coverage.complete: false`, `days: 3`, `expected_days: 3`, код `purchase_price` за 2 октября в `missing_parameters` и пустой `unavailable_dates`.

## Шаги

Открыть страницу. Сверить маржу и ROI в строке A и строке «Итого» в группе экономики за период.

## Ожидаемый результат

В строке товара и в итогах видна маржа `90 ₽`, в обеих ячейках ROI стоит прочерк. Подсказка товара сохраняет причину отсутствия закупочной базы за 2 октября.
