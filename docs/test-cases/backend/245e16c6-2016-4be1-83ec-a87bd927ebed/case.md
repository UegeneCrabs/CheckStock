---
allureid: 245e16c6-2016-4be1-83ec-a87bd927ebed
task: codex/ozon-price-recovery
type: automated
---

# H13 · Товар отсутствует (К5, К8)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_prices.py) · `tests/web/routers/test_ozon_prices.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

База `/api/unit-economics-1c/ozon/prices`. Запросы JSON с `Accept: application/json`. По умолчанию у автора есть активная сессия и доступ к экономике и магазину TRIS. Товар A-17 в работе. Для обычного POST `/preview` использовать `{"store":"TRIS","article":"A-17","target_field":"base_price","target_price":"1100"}`. Для `/{id}/confirm?store=TRIS` передавать `{"confirmed":true}`, для `/{id}/check?store=TRIS` — `{}`.

## Данные

TRIS доступен, артикул MISSING-93 отсутствует в каталоге, соседний A-17 существует.

## Шаги

1. Передать в preview вместо A-17 значение MISSING-93, оставив остальные поля корректными.
2. Сравнить данные по обоим артикулам с исходным состоянием и число зарегистрированных сетевых действий.
3. Сравнить HTTP-статус, JSON и сохранённые данные до и после запросов. Проверить журнал обращений к Ozon.

## Ожидаемый результат

HTTP 404 с detail=not_found. Не создан план для неизвестной позиции, не выбран соседний товар, нет резерва и импорта.
