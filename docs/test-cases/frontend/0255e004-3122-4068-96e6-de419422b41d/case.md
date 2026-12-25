---
allureid: 0255e004-3122-4068-96e6-de419422b41d
task: codex/feature-toggle-redirect
type: automated
---

# AE03 · Прямая ссылка FastAPI сохраняет адрес при переходе в React (Р3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/ozon-analyzer-redirect.spec.ts).

## Предусловия

A назначен и вошёл только на FastAPI. React-origin настроен.

## Данные

Прямая ссылка `L` + `S?tag=a&tag=b#details`.

## Шаги

1. Открыть ссылку и обновить открывшуюся страницу React.

## Ожидаемый результат

После перехода и обновления виден рабочий React-анализатор с общей сессией A. `S`, оба `tag` и `#details` сохраняются.
