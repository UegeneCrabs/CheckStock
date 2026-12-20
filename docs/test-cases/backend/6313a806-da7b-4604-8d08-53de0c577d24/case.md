---
allureid: 6313a806-da7b-4604-8d08-53de0c577d24
task: codex/yandex-unit-economics-toggle
type: automated
---

# B10 · JSON сохраняет ошибку неполного диапазона дат (AC5)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Есть действующая FastAPI-сессия A и настроен React-origin.

## Данные

A назначен. `GET P?data=1&date_from=2026-10-01` без `date_to`.

## Шаги

1. Открыть указанный адрес от A на FastAPI.
2. Проверить статус и тело ответа.

## Ожидаемый результат

Ответ `400` с `application/json`, без `Location`, с телом `{ "ok": false, "error": "Укажите обе даты периода" }`.
