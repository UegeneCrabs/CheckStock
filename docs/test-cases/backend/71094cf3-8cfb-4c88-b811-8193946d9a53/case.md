---
allureid: 71094cf3-8cfb-4c88-b811-8193946d9a53
task: codex/ozon-price-recovery
type: automated
---

# H14 · Недопустимый формат ответа (К5, К8)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_prices.py) · `tests/web/routers/test_ozon_prices.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

База `/api/unit-economics-1c/ozon/prices`. Запросы JSON с `Accept: application/json`. По умолчанию у автора есть активная сессия и доступ к экономике и магазину TRIS. Товар A-17 в работе. Для обычного POST `/preview` использовать `{"store":"TRIS","article":"A-17","target_field":"base_price","target_price":"1100"}`. Для `/{id}/confirm?store=TRIS` передавать `{"confirmed":true}`, для `/{id}/check?store=TRIS` — `{}`.

## Данные

Собственный действующий prepared. Корректное согласие в JSON. Заголовок Accept-Encoding содержит `identity;q=0, gzip;q=0, *;q=0`.

## Шаги

1. Отправить confirm со строгим запретом кодировок, не позволяя клиенту переписать заголовок.
2. Прочитать историю отдельным обычным запросом с допустимой кодировкой и проверить статус операции.
3. Сравнить HTTP-статус, JSON и сохранённые данные до и после запросов. Проверить журнал обращений к Ozon.

## Ожидаемый результат

HTTP 406, в Vary включён Accept-Encoding. Сохранился prepared без времени отправки, нет claim, сетевых обращений и импорта.
