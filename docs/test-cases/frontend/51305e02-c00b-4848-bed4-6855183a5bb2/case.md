---
allureid: 51305e02-c00b-4848-bed4-6855183a5bb2
task: codex/feature-toggles
type: automated
---

# FU3 · Начало выхода (AC5)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../frontend/tests/unit/feature-toggles/store.test.ts)

## Предусловия

Frontend unit. Тестируемые API, store и hook работают с управляемыми сетевыми ответами и событиями. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

При `alpha:true` запустить logout и удерживать его HTTP-ответ.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Подать события сессии и ответы в указанном порядке. Проверить состояния сразу после смены сессии и после поздних ответов.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

Hook выдаёт `false` уже во время logout.
