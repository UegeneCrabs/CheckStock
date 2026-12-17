---
allureid: 9a189b8d-3718-4234-95c3-ace566121234
task: codex/ozon-price-recovery
type: automated
---

# H08 · Недоступный магазин (К8)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_prices.py) · `tests/web/routers/test_ozon_prices.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

База `/api/unit-economics-1c/ozon/prices`. Запросы JSON с `Accept: application/json`. По умолчанию у автора есть активная сессия и доступ к экономике и магазину TRIS. Товар A-17 в работе. Для обычного POST `/preview` использовать `{"store":"TRIS","article":"A-17","target_field":"base_price","target_price":"1100"}`. Для `/{id}/confirm?store=TRIS` передавать `{"confirmed":true}`, для `/{id}/check?store=TRIS` — `{}`.

## Данные

Пользователю оставлен доступ к GOGOL, доступ к TRIS отозван. В TRIS есть собственный ранее подготовленный UUID.

## Шаги

1. Запросить для TRIS /limits, историю и preview. Обратиться к check и confirm известного UUID с query store=TRIS.
2. Сверить отказы и проверить из контрольного подключения, что состояние прежнего плана не изменилось.
3. Сравнить HTTP-статус, JSON и сохранённые данные до и после запросов. Проверить журнал обращений к Ozon.

## Ожидаемый результат

Каждый маршрут возвращает 403 с detail=forbidden, без данных кабинета или товара. Не появились новая операция, резерв и внешние запросы.
