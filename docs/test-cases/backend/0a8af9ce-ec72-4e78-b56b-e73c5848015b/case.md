---
allureid: 0a8af9ce-ec72-4e78-b56b-e73c5848015b
task: codex/yandex-unit-economics-toggle
type: automated
---

# B09 · JSON возвращает товар из доступного кабинета (AC5)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). В кабинете S есть тестовый товар SKU. У A есть доступ к S и действует FastAPI-сессия.

## Данные

A назначен. `GET P?data=1&store=S&article=SKU&period_days=14`.

## Шаги

1. Открыть указанный адрес от A на FastAPI.
2. Проверить статус, тип ответа и идентификаторы товара.

## Ожидаемый результат

Ответ `200` с `application/json` без `Location`. Тело содержит `ok: true` и `product` с `store_slug` S и `article` SKU.
