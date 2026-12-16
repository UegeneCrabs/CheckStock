---
allureid: 370671e4-8a5a-48ad-a126-328f82fbe1a6
task: codex/feature-toggles
type: automated
---

# FU2 · Восстановление после ошибки (AC5)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../frontend/tests/unit/feature-toggles/useFeatureToggle.test.tsx)

## Предусловия

Frontend unit. Тестируемые API, store и hook работают с управляемыми сетевыми ответами и событиями. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

При `alpha:true` обновление завершается ошибкой, повтор отвечает `alpha:true`.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Прочитать флаг через hook до или после ответа в соответствии со сценарием.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

Hook выдаёт `false` после ошибки и снова `true` после успешного повтора.
