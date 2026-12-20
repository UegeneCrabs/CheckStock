---
allureid: f9efe289-e8c6-47f7-b6ec-c1a956983062
task: codex/yandex-unit-economics-toggle
type: automated
---

# V04 · Ошибка чтения флагов при действующей сессии возвращает на FastAPI (AC3)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../frontend/tests/integration/yandex-economics-redirect.test.tsx).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Проверка сессии возвращает действующий профиль. Только запрос персональных флагов завершится ошибкой.

## Данные

Сессия B подтверждена. Запрос флагов для `P?Q#details` завершается `500`.

## Шаги

1. Открыть `React + P?Q#details` и дождаться подтверждения сессии B.
2. Завершить чтение флагов ответом `500`.
3. Зафиксировать внешнюю навигацию и её адрес.

## Ожидаемый результат

После ошибки React один раз заменяет адрес на `FastAPI + P` с теми же парами Q, `#details` и одним `ui=legacy`. Страница штатного входа React не открывается.
