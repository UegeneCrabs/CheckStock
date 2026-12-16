---
allureid: 8ceb9251-4089-4114-9b10-d98a6fe48d20
task: codex/feature-toggles
type: automated
---

# FU1 · Личное чтение (AC4, AC5)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../frontend/tests/unit/feature-toggles/api.test.ts)

## Предусловия

Frontend unit. Тестируемые API, store и hook работают с управляемыми сетевыми ответами и событиями. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

API-клиент читает флаги, сеть отдаёт `alpha:true`.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Вызвать API-клиент, завершить тестовый сетевой запрос указанным ответом и проверить запрос, результат или ошибку.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

GET отправлен на `/static/checkstock-ui/api/ui/feature-toggles` с same-origin credentials, получено логическое `true`.
