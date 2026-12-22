---
allureid: 29829ff6-2a86-4df0-ab65-da16efcf57a4
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-F03 · Маржа и ROI сегодня показывают разные причины (КП3)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md)

[Автотест](../../../../frontend/tests/integration/yandex-economics-v2.test.tsx).

## Предусловия

Действуют React-сессия и флаг ЯМ. Для каталога и склада вернуть успешные ответы с товаром A/S.

## Данные

В `current_economics` задать `complete: false`, `margin: 120`, `roi: null`, `day_profit: 120`, `expected_buyouts: 1`, `day_purchase_value: null`. `issues.margin` содержит причину «Не учтены / неизвестны: фулфилмент», `issues.roi` — «Не учтены / неизвестны: закупочная цена». Для экономики периода дать полное компактное покрытие.

## Шаги

Открыть страницу. В строке A проверить ячейки и подсказки маржи и ROI в группе «Текущая экономика».

## Ожидаемый результат

Видна вычисленная маржа `120 ₽`, ROI показывает прочерк. Причина про фулфилмент присутствует только у маржи, причина про закупочную цену — только у ROI. Полное покрытие экономики за период сохраняется.
