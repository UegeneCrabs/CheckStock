---
allureid: 8aa78895-1274-436f-9d11-847ee44de69f
task: codex/feature-toggle-redirect
type: automated
---

# BA03 · Сбой чтения назначения оставляет анализатор FastAPI доступным (Р3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../tests/web/routers/test_ozon_analytics.py).

## Предусловия

React-origin настроен. Фикстура вызывает ошибку чтения назначения в хранилище для A.

## Данные

GET `S?week=2026-12-09` с действительной legacy-сессией A.

## Шаги

1. Запросить страницу без следования редиректам.

## Ожидаемый результат

`200` с HTML анализатора на `L`.
