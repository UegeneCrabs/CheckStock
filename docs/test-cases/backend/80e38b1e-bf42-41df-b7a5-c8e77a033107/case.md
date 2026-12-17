---
allureid: 80e38b1e-bf42-41df-b7a5-c8e77a033107
task: codex/ozon-price-recovery
type: automated
---

# H03 · GET при просрочке (К2, К7, К8)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_prices.py) · `tests/web/routers/test_ozon_prices.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

База `/api/unit-economics-1c/ozon/prices`. Запросы JSON с `Accept: application/json`. По умолчанию у автора есть активная сессия и доступ к экономике и магазину TRIS. Товар A-17 в работе. Для обычного POST `/preview` использовать `{"store":"TRIS","article":"A-17","target_field":"base_price","target_price":"1100"}`. Для `/{id}/confirm?store=TRIS` передавать `{"confirmed":true}`, для `/{id}/check?store=TRIS` — `{}`.

## Данные

Worker остановлен. У собственной uncertain есть фактический резерв и sent_at=10:00:00 UTC, hold свободен. Часы показывают 10:15:05, сеть отключена.

## Шаги

1. Зафиксировать текст payload, state и обе таблицы резервов. Получить GET ?store=TRIS&article=A-17 дважды с интервалом 30 секунд.
2. Сравнить оба ответа, времена в БД и владельца, проверить число обращений к внешнему клиенту.
3. Сравнить HTTP-статус, JSON и сохранённые данные до и после запросов. Проверить журнал обращений к Ozon.

## Ожидаемый результат

Оба HTTP 200 содержат price_change_in_progress=true и личную запись со сроком 10:15:00 UTC. Ни одна запись не изменена, updated_at не сдвинут. GET не обращается к Ozon и не запускает восстановление.
