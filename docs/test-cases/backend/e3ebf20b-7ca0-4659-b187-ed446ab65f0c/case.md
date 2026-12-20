---
allureid: e3ebf20b-7ca0-4659-b187-ed446ab65f0c
task: codex/feature-toggle-redirect
type: automated
---

# BA08 · Запрос будущей недели через прокси сохраняет серверную валидацию (Р5)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../tests/web/routers/test_ozon_analytics.py).

## Предусловия

Сессия React A активна, время зафиксировано на 16.12.2026 МСК.

## Данные

GET `X/analyzer?week=2026-12-28`.

## Шаги

1. Отправить запрос с React Host, UI cookie и `Accept: application/json`.

## Ожидаемый результат

`422` JSON с `detail: invalid_period`.
