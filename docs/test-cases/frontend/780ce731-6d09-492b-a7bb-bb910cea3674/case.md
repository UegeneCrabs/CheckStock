---
allureid: 780ce731-6d09-492b-a7bb-bb910cea3674
task: codex/feature-toggles
type: automated
---

# FU1 · Неверный тип значения (AC5)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../frontend/tests/unit/feature-toggles/api.test.ts)

## Предусловия

Frontend unit. Тестируемые API, store и hook работают с управляемыми сетевыми ответами и событиями. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

GET отвечает `200` с `enabled:"true"`.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Вызвать API-клиент, завершить тестовый сетевой запрос указанным ответом и проверить запрос, результат или ошибку.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

Ошибка чтения, hook выдаёт `false`.
