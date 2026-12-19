---
allureid: 779bc0c3-1a2c-4c8f-9394-a5f26054f250
task: codex/feature-toggle-redirect
type: automated
---

# FI03 · Ошибка чтения флагов в React ведёт на FastAPI (КП2)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../frontend/tests/integration/ozon-economics-redirect.test.tsx).

## Предусловия

Фикстура подтверждает сессию A в React. Адрес FastAPI настроен.

## Данные

React `P?Q#details`, `/api/ui/feature-toggles` отвечает `500`.

## Шаги

1. Открыть React по прямому URL.
2. Вернуть `500` для чтения флагов и проверить адрес междоменного перехода.

## Ожидаемый результат

Запрошен адрес FastAPI `P` с исходными параметрами `Q`, `ui=legacy` и `#details`. Страница Ozon в React не появляется.
