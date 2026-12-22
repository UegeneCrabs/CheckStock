---
allureid: 0c96cc3b-a7a9-4053-a11e-42a246885228
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-F10 · Полное компактное покрытие не показывает предупреждение (КП3)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md)

[Автотест](../../../../frontend/tests/integration/yandex-economics-v2.test.tsx).

## Предусловия

Действуют React-сессия и флаг ЯМ. Каталог и склад дают успешные ответы для A/S.

## Данные

Пакетный расчёт за семь дней содержит `margin: 150`, `roi: 15`, `coverage: {"complete": true, "days": 7, "expected_days": 7, "missing_parameters": {}, "unavailable_dates": []}`. Дубли покрытия и сообщения периода отсутствуют.

## Шаги

Открыть таблицу и проверить значения и подсказки маржи и ROI за период для A.

## Ожидаемый результат

В ячейках видны `150 ₽` и `15%`. Отметок и подсказок о неполноте у этих ячеек нет.
