---
allureid: 5b589e70-156e-405b-9b46-107ce8a6705c
task: codex/feature-toggle-redirect
type: automated
---

# BA04 · Параметр ui=legacy выбирает анализатор FastAPI при включённом флаге (Р3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../tests/web/routers/test_ozon_analytics.py).

## Предусловия

A назначен, React-origin настроен.

## Данные

GET `S?week=2026-12-09&ui=legacy` с legacy-сессией A.

## Шаги

1. Запросить страницу и проверить первый ответ.

## Ожидаемый результат

`200` с HTML анализатора на `L` и без `Location` на React.
