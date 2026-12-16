---
allureid: 772b2b6a-1633-429d-87fc-41889b73096b
task: codex/feature-toggle-redirect
type: automated
---

# BA05 · Вход на FastAPI предшествует проверке назначения анализатора (Р3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../tests/web/routers/test_ozon_analytics.py).

## Предусловия

Флаг назначен A, React-origin настроен, legacy-cookie отсутствует или сессия завершена.

## Данные

GET `S?week=2026-12-09` как документ с `Accept: text/html`.

## Шаги

1. Запросить страницу без следования редиректам.

## Ожидаемый результат

`303` с `Location: /login`.
