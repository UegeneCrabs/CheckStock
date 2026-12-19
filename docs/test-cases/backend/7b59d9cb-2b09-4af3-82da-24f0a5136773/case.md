---
allureid: 7b59d9cb-2b09-4af3-82da-24f0a5136773
task: codex/feature-toggle-redirect
type: automated
---

# BA02 · Ненастроенный React-origin оставляет анализатор FastAPI доступным (Р3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../tests/web/routers/test_ozon_analytics.py).

## Предусловия

A назначен. `CHECKSTOCK_UI_ORIGIN` отсутствует.

## Данные

GET `S` с действительной legacy-сессией A.

## Шаги

1. Запросить страницу как документ без следования редиректам и проверить шаблон.

## Ожидаемый результат

`200` с HTML анализатора на `L`.
