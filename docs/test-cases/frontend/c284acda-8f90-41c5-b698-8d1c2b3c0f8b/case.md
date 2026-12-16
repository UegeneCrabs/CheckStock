---
allureid: c284acda-8f90-41c5-b698-8d1c2b3c0f8b
task: codex/feature-toggle-redirect
type: automated
---

# NAV03 · История операций без кабинета открывает отказ в доступе FastAPI (Р1)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/react-header-navigation.spec.ts).

## Предусловия

Профиль React и сессия FastAPI активны, `first_store_slug=null`.

## Данные

«Сток» → «История операций».

## Шаги

1. Открыть меню, проверить ссылку и последовать по ней.

## Ожидаемый результат

Ссылка ведёт на `L/access-denied`, а страница FastAPI показывает, что доступных магазинов нет.
