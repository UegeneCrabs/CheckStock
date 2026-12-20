---
allureid: 7ebc122a-8fcc-4fb5-a205-ea3af1e9bd9b
task: codex/feature-toggle-redirect
type: automated
---

# AE01 · Из меню React назначенный пользователь открывает рабочий анализатор (Р3, Р5)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/ozon-analyzer-redirect.spec.ts).

## Предусловия

У A и FastAPI, и React сессии, флаг включён. В предыдущем экране React открыт `/stock`.

## Данные

«Аналитика» → «Ozon» → «Анализатор».

## Шаги

1. Открыть пункт, проверить экран, обновить вкладку.
2. Нажать «Назад», затем «Вперёд».

## Ожидаемый результат

Анализатор и его тестовая строка видны на `U` + `S`, включая обновление и «Вперёд». «Назад» возвращает на исходный экран React.
