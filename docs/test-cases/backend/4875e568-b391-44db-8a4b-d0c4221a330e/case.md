---
allureid: 4875e568-b391-44db-8a4b-d0c4221a330e
task: codex/yandex-unit-economics-toggle
type: automated
---

# B08 · Список JSON обходит чтение флага, в том числе с ui=legacy (AC5)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Зафиксировать дату приложения в Москве `2026-10-04`. В доступном кабинете S и недоступном H завести по одному товару. Ограничить список доступных кабинетов на действующей границе проверки доступа. Фикстура чтения назначения регистрирует и отклоняет любую попытку чтения, сохраняя работу остального хранилища.

## Данные

A назначен. `GET P?data=1&Q` и тот же запрос с `&ui=legacy`; чтение флага недоступно.

## Шаги

1. От имени A открыть на FastAPI `P?data=1&Q` и `P?data=1&Q&ui=legacy`.
2. Сравнить оба HTTP-ответа и убедиться, что фикстура чтения назначения не срабатывала.

## Ожидаемый результат

Оба ответа `200` с `application/json`, совпадающими телами и без `Location`. В JSON `ok: true`, `products` содержит пару `store_slug` S и `article` SKU, товары H отсутствуют. `period_mode: "custom"`, `period_days: 3`, `period_from: "2026-10-01"`, `period_to` и `last_complete_day` равны `"2026-10-03"`.
