---
allureid: a5a6feb0-29fa-4e44-94a2-ae1f175ce716
task: codex/feature-toggle-redirect
type: automated
---

# NAV09 · Выход из шапки завершает общую сессию (Р2)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/react-header-navigation.spec.ts).

## Предусловия

A пользуется `U` и `L` в одном браузере с общей сессией.

## Данные

Кнопка «Выйти» в шапке React, проверочный экран `L/stock`.

## Шаги

1. Выйти на `U`.
2. Открыть защищённый React-адрес, затем `L/stock`.

## Ожидаемый результат

React и FastAPI открывают форму входа при повторном обращении к защищённым адресам.
