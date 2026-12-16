---
allureid: 6a95d864-870e-4393-92b2-a04fffcd125b
task: codex/feature-toggles
type: automated
---

# FU2 · Начальная загрузка (AC5)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../frontend/tests/unit/feature-toggles/useFeatureToggle.test.tsx)

## Предусловия

Frontend unit. Тестируемые API, store и hook работают с управляемыми сетевыми ответами и событиями. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

Компонент запрашивает `alpha` до первого ответа.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Прочитать флаг через hook до или после ответа в соответствии со сценарием.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

Hook выдаёт `false`.
