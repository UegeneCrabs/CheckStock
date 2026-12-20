---
allureid: b9e1d5c6-f1cc-4602-a93b-85cda1d9a35b
task: codex/feature-toggle-redirect
type: automated
---

# AE07 · Возврат анализатора открывает вход при отсутствии legacy-сессии (Р3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/ozon-analyzer-redirect.spec.ts).

## Предусловия

B с выключенным флагом вошёл только на `U`.

## Данные

Прямой `U` + `S?tag=a#details`.

## Шаги

1. Открыть адрес и дождаться входа на FastAPI.
2. Войти как B и проверить итог.

## Ожидаемый результат

Возврат ведёт к штатному `L/login`, а после входа открывается стартовая страница B на FastAPI.
