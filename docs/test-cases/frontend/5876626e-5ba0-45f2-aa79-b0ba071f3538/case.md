---
allureid: 5876626e-5ba0-45f2-aa79-b0ba071f3538
task: codex/feature-toggles
type: automated
---

# FU2 · Флаг включён (AC2, AC5)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../frontend/tests/unit/feature-toggles/useFeatureToggle.test.tsx)

## Предусловия

Frontend unit. Тестируемые API, store и hook работают с управляемыми сетевыми ответами и событиями. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

GET завершён с `alpha:true`.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Прочитать флаг через hook до или после ответа в соответствии со сценарием.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

Hook для `alpha` выдаёт `true`.
