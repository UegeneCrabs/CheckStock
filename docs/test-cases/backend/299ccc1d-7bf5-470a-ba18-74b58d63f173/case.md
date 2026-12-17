---
allureid: 299ccc1d-7bf5-470a-ba18-74b58d63f173
task: codex/ozon-price-recovery
type: automated
---

# H01 · Личная история при чужом резерве (К1, К8)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_prices.py) · `tests/web/routers/test_ozon_prices.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

База `/api/unit-economics-1c/ozon/prices`. Запросы JSON с `Accept: application/json`. По умолчанию у автора есть активная сессия и доступ к экономике и магазину TRIS. Товар A-17 в работе. Для обычного POST `/preview` использовать `{"store":"TRIS","article":"A-17","target_field":"base_price","target_price":"1100"}`. Для `/{id}/confirm?store=TRIS` передавать `{"confirmed":true}`, для `/{id}/check?store=TRIS` — `{}`.

## Данные

У автора 11 один prepared без отправки. Коллега 12 владеет активной операцией на ту же пару. К ней относятся отличимые UUID, имя, время отправки и сумма 1273 ₽.

## Шаги

1. От имени 11 выполнить GET ?store=TRIS&article=A-17 и просмотреть все поля, в том числе вложенные и сведения о пользователе.
2. Проверить при тех же правах историю коллеги для сравнения и подтвердить, что у обоих видна фактическая занятость пары.
3. Сравнить HTTP-статус, JSON и сохранённые данные до и после запросов. Проверить журнал обращений к Ozon.

## Ожидаемый результат

Оба ответа HTTP 200 и price_change_in_progress=true. В первом items содержит только собственный prepared с verification_deadline_at=null. В нём нет чужих UUID, автора, времени, дедлайна или суммы. Активная операция видна только своему автору, GET ничего не изменил и не обращался к Ozon.
