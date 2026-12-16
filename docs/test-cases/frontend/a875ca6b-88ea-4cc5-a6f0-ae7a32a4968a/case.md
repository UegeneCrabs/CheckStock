---
allureid: a875ca6b-88ea-4cc5-a6f0-ae7a32a4968a
task: codex/feature-toggles
type: automated
---

# FU2 · Неизвестный ключ (AC2, AC5)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../frontend/tests/unit/feature-toggles/useFeatureToggle.test.tsx)

## Предусловия

Frontend unit. Тестируемые API, store и hook работают с управляемыми сетевыми ответами и событиями. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

Ответ содержит только `alpha:true`, компонент спрашивает `missing`.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Прочитать флаг через hook до или после ответа в соответствии со сценарием.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

Hook выдаёт `false`.
