---
allureid: 22f0f41a-0a32-4a49-ab57-88893dd2b5dd
task: codex/yandex-unit-economics-toggle
type: automated
---

# B06 · Параметр ui=legacy выбирает шаблон при включённом флаге (AC2, AC3)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Использовать действующую FastAPI-сессию A и корректные даты Q.

## Данные

A назначен, React-origin настроен. `GET P?Q&ui=legacy`.

## Шаги

1. Открыть `P?Q&ui=legacy` на FastAPI.
2. Проверить статус, заголовок страницы и `periodMode`, `periodFrom`, `periodTo` из конфигурации HTML.

## Ожидаемый результат

Ответ `200` с HTML юнит-экономики Яндекс Маркета и без `Location`. Режим периода `custom`, даты `2026-10-01` и `2026-10-03`.
