---
allureid: 324a6dcc-5cd7-4d30-ae53-5036a507088a
task: codex/yandex-unit-economics-toggle
type: automated
---

# E08 · React сохраняет прямой адрес и открывает вёрстку ЯМ с общей сессией

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Текущий план](../../../tasks/codex/yandex-unit-economics-react-layout/plan.md#критерии-приёмки) · [Текущие сценарии](../../../tasks/codex/yandex-unit-economics-react-layout/test-cases.md)

[Автотест](../../../../frontend/tests/e2e/yandex-economics-redirect.spec.ts).

[План v2 и критерии](../../../tasks/codex/yandex-unit-economics-api-v2/plan.md#критерии-приёмки) · [Краткие сценарии v2](../../../tasks/codex/yandex-unit-economics-api-v2/test-cases.md)

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). У A включён флаг и действует сессия с FastAPI.

## Данные

Данные для API v2 заданы в [Общие тестовые данные](../../../tasks/codex/yandex-unit-economics-api-v2/test-cases.md#тестовые-данные).

Открыть `FastAPI + P?Q#details` под A.

## Шаги

1. Перейти на `FastAPI + P?Q#details` под A.
2. Дождаться чтения персональных флагов. Проверить адрес и содержимое таблицы React.

## Ожидаемый результат

Персональный ответ A содержит `true` для ключа ЯМ. Открывается `React + P?Q#details` с общей сессией A. В query сохранены `period_days=14`, `date_from=2026-10-01`, `date_to=2026-10-03` и `tag=a%2Bb&tag=&tag=c` в исходном порядке. Фрагмент равен `#details`. Видны шапка Яндекс Маркета, строка `ym-e2e-sku` и строка итогов. Активен диапазон 1–3 октября, и запрос расчёта использует обе даты.
