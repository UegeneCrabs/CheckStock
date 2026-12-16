---
allureid: d86bf87a-82ad-4e70-a082-d90374c9180a
task: codex/feature-toggles
type: automated
---

# FU4 · Сохранение собственного назначения (AC2, AC5)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../frontend/tests/unit/feature-toggles/useFeatureToggle.test.tsx)

## Предусловия

Frontend unit. Тестируемые API, store и hook работают с управляемыми сетевыми ответами и событиями. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

ID 1 сохраняет `alpha=[1]` при прежнем `false`.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Вызвать указанное событие обновления и прочитать флаг у всех указанных потребителей.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

Оба потребителя hook получают `true` после подтверждения API.
