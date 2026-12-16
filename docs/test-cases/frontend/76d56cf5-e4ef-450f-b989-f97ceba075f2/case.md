---
allureid: 76d56cf5-e4ef-450f-b989-f97ceba075f2
task: codex/feature-toggles
type: automated
---

# FU1 · Административное чтение (AC1, AC4)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../frontend/tests/unit/feature-toggles/api.test.ts)

## Предусловия

Frontend unit. Тестируемые API, store и hook работают с управляемыми сетевыми ответами и событиями. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

API-клиент читает каталог управления, сеть возвращает валидные users и toggles.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Вызвать API-клиент, завершить тестовый сетевой запрос указанным ответом и проверить запрос, результат или ошибку.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

GET отправлен на `/static/checkstock-ui/api/admin/feature-toggles`, клиент отдаёт каталог.
