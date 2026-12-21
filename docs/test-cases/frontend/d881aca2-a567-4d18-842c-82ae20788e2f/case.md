---
allureid: d881aca2-a567-4d18-842c-82ae20788e2f
task: codex/yandex-unit-economics-react-layout
type: automated
---

# F06 · Успешный пустой расчёт показывает пустую таблицу (КП7)

[План v2 и критерии](../../../tasks/codex/yandex-unit-economics-api-v2/plan.md#критерии-приёмки) · [Краткие сценарии v2](../../../tasks/codex/yandex-unit-economics-api-v2/test-cases.md)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-react-layout/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-react-layout/test-cases.md)

[Автотест Vitest](../../../../frontend/tests/integration/yandex-economics-layout.test.tsx).

## Предусловия

Сессия A и включённый флаг. Все группы могут возвращать успешные ответы.

## Данные

[Общие тестовые данные](../../../tasks/codex/yandex-unit-economics-api-v2/test-cases.md#тестовые-данные). Каталог и склад содержат N/S без активности, расчёт возвращает `ok: true` и `calculations: []` с метаданными периода.

## Шаги

1. Открыть страницу и дождаться ответа трёх групп. Прочитать состояние рабочей области.

## Ожидаемый результат

Видно сообщение об отсутствии результатов, запросы завершены. Товар N не становится строкой таблицы. Индикатор загрузки и сообщение об ошибке исчезают.
