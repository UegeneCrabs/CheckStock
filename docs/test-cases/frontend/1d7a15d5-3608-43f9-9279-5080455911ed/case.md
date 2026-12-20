---
allureid: 1d7a15d5-3608-43f9-9279-5080455911ed
task: codex/yandex-unit-economics-toggle
type: automated
---

# E09 · После входа другим аккаунтом React заново выбирает версию страницы (AC3, AC4)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../frontend/tests/e2e/yandex-economics-redirect.spec.ts).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). В FastAPI действует сессия A. В React отсутствует сессия. У B флаг выключен и есть действующая тестовая учётная запись.

## Данные

FastAPI-сессия A с флагом, React-сессии нет. Из FastAPI открыть P с периодом и войти в React как B без флага.

## Шаги

1. Открыть `FastAPI + P?Q#details` и дождаться штатной формы входа React.
2. На этой форме войти от имени B. Проверить новый персональный ответ со значением `false`.
3. Дождаться HTML FastAPI и сверить конечный адрес и период.

## Ожидаемый результат

После входа B возвращается исходный P со всеми парами Q, `#details` и одним `ui=legacy` на FastAPI. FastAPI использует сессию A и отдаёт `200` с шаблонной страницей ЯМ, без нового перехода на React.
