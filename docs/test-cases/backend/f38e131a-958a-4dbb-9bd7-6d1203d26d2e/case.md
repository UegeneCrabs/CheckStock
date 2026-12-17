---
allureid: f38e131a-958a-4dbb-9bd7-6d1203d26d2e
task: codex/ozon-price-recovery
type: automated
---

# H07 · Изоляция чужого UUID (К8)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_prices.py) · `tests/web/routers/test_ozon_prices.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

База `/api/unit-economics-1c/ozon/prices`. Запросы JSON с `Accept: application/json`. По умолчанию у автора есть активная сессия и доступ к экономике и магазину TRIS. Товар A-17 в работе. Для обычного POST `/preview` использовать `{"store":"TRIS","article":"A-17","target_field":"base_price","target_price":"1100"}`. Для `/{id}/confirm?store=TRIS` передавать `{"confirmed":true}`, для `/{id}/check?store=TRIS` — `{}`.

## Данные

Пользователи 11 и 12 имеют доступ к TRIS. UUID операции пользователя 12 известен проверяющему, резерв этой просроченной записи ещё не снят. Worker остановлен.

## Шаги

1. Под сессией 11 отправить check и confirm UUID пользователя 12 с корректным магазином.
2. Сопоставить ошибки с ответами для отсутствующего UUID. Проверить состояние операции 12 и владельца обеих таблиц.
3. Сравнить HTTP-статус, JSON и сохранённые данные до и после запросов. Проверить журнал обращений к Ozon.

## Ожидаемый результат

Для постороннего UUID оба HTTP 404 с detail=not_found без сведений о существовании записи, как и для отсутствующего UUID. Нет закрытия чужой операции по этому URL, захвата, внешних чтений или записи.
