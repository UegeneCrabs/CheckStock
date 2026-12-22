---
allureid: 6f6ae404-d2f2-4a31-b3ff-905cf4462052
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-F02 · Неизвестный код параметра остаётся видимой причиной (КП3)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md)

[Автотест](../../../../frontend/tests/integration/yandex-economics-v2.test.tsx).

## Предусловия

Действуют React-сессия и флаг ЯМ. Каталог и склад содержат одну активную строку A/S.

## Данные

Пакетный ответ за `2026-10-01`–`2026-10-03` содержит `margin: 120`, `roi: 12` и компактное `coverage` с `complete: false`, `days: 3`, `expected_days: 3`, `missing_parameters: {"2026-10-02": ["future_fee"]}`, `unavailable_dates: []`. Код `future_fee` отсутствует в словаре клиента.

## Шаги

Открыть таблицу и посмотреть подсказку неполного значения ROI за период.

## Ожидаемый результат

Подсказка «Не учтены / неизвестны» содержит дату 2 октября и резервную подпись, по которой можно опознать `future_fee`. Вычисленные значения `120 ₽` и `12%` видны. Сообщение о днях, исключённых из суммы, не появляется.
