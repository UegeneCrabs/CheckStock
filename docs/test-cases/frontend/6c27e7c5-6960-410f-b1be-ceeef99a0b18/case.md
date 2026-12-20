---
allureid: 6c27e7c5-6960-410f-b1be-ceeef99a0b18
task: codex/feature-toggle-redirect
type: automated
---

# NAV02 · История операций использует первый кабинет текущего пользователя (Р1)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/react-header-navigation.spec.ts).

## Предусловия

React-сессия подтверждена. В профиле A указан `first_store_slug=qa-warehouse-2`, в стенде есть другой кабинет.

## Данные

«Сток» → «История операций». Адрес `L/stock/qa-warehouse-2/operations`.

## Шаги

1. Открыть меню, прочитать абсолютный адрес ссылки и нажать её.
2. Проверить страницу и выбранный магазин.

## Ожидаемый результат

Обычная ссылка ведёт на указанный абсолютный адрес. FastAPI показывает историю именно `qa-warehouse-2`.
