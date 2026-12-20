---
allureid: 6251fe10-2aa5-441a-b433-c350bacd4e5a
task: codex/yandex-unit-economics-toggle
type: automated
---

# B12 · JSON сохраняет ошибку отсутствующего товара (AC5)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). S доступен A. В кабинете есть SKU, а MISSING-SKU отсутствует.

## Данные

A назначен. `GET P?data=1&store=S&article=MISSING-SKU&period_days=14`.

## Шаги

1. Открыть указанный адрес от A на FastAPI.
2. Проверить статус и тело ответа.

## Ожидаемый результат

Ответ `404` с `application/json`, без `Location`, с телом `{ "ok": false, "error": "Товар не найден" }`.
