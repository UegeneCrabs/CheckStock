---
allureid: f0f225ac-2d0c-4dbf-ae92-631f4a211e79
task: codex/feature-toggle-redirect
type: automated
---

# BA07 · Прокси отдаёт JSON анализатора с нормализованной неделей (Р3, Р5)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../tests/web/routers/test_ozon_analytics.py).

## Предусловия

A имеет действительную React-сессию и назначение. Часы стенда зафиксированы.

## Данные

GET `X/analyzer?week=2026-12-09` с UI cookie и `Accept: application/json`.

## Шаги

1. Вызвать прокси с `Host` React. Сравнить ответ с прямым JSON FastAPI для той же сессии и недели.

## Ожидаемый результат

`200` JSON с `ok=true`, `week` от `2026-12-07` до `2026-12-13`, `period_from` и `period_to` на его границах. `rows` содержат только доступные кабинеты, `today` соответствует часам стенда. Прямой JSON сохраняет тот же контракт.
