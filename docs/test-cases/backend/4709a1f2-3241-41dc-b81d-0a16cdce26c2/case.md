---
allureid: 4709a1f2-3241-41dc-b81d-0a16cdce26c2
task: codex/yandex-unit-economics-toggle
type: automated
---

# B11 · JSON сохраняет запрет на товар из чужого кабинета (AC5)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Подготовить существующий кабинет H с товаром HIDDEN-SKU. Ограничить доступ A на действующей границе проверки кабинетов, чтобы S входил в список доступных, а H не входил.

## Данные

A назначен. `GET P?data=1&store=H&article=HIDDEN-SKU&period_days=14`.

## Шаги

1. Открыть указанный адрес от A на FastAPI.
2. Проверить статус и тело ответа.

## Ожидаемый результат

Ответ `403` с `application/json`, без `Location`, с телом `{ "ok": false, "error": "Нет доступа к магазину" }`. Данные кабинета и товара в ответе отсутствуют.
