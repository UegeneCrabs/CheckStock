---
allureid: e3c2caaa-3433-4c66-9efb-d3b774e5cc31
task: codex/feature-toggles
type: automated
---

# FU1 · Административная запись (AC4)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../frontend/tests/unit/feature-toggles/api.test.ts)

## Предусловия

Frontend unit. Тестируемые API, store и hook работают с управляемыми сетевыми ответами и событиями. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

API-клиент сохраняет `alpha=[2,3]`.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Вызвать API-клиент, завершить тестовый сетевой запрос указанным ответом и проверить запрос, результат или ошибку.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

PUT отправлен на `/static/checkstock-ui/api/admin/feature-toggles/alpha` с JSON `{"enabled_user_ids":[2,3]}` и same-origin credentials.
