---
allureid: 39fbb581-c12e-413a-858e-89457746654a
task: codex/ozon-price-recovery
type: automated
---

# H15 · Неверный запрос минимума (К5, К8)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_prices.py) · `tests/web/routers/test_ozon_prices.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

База `/api/unit-economics-1c/ozon/prices`. Запросы JSON с `Accept: application/json`. По умолчанию у автора есть активная сессия и доступ к экономике и магазину TRIS. Товар A-17 в работе. Для обычного POST `/preview` использовать `{"store":"TRIS","article":"A-17","target_field":"base_price","target_price":"1100"}`. Для `/{id}/confirm?store=TRIS` передавать `{"confirmed":true}`, для `/{id}/check?store=TRIS` — `{}`.

## Данные

К обычному запросу preview добавить minimum_only=true. Поле new_min_price полностью отсутствует.

## Шаги

1. Передать этот объект как JSON в POST /preview. Оставить положительный target_price и доступную пару.
2. Сопоставить число операций и резервов до и после ответа, проверить обращения к источникам данных.
3. Сравнить HTTP-статус, JSON и сохранённые данные до и после запросов. Проверить журнал обращений к Ozon.

## Ожидаемый результат

HTTP 422 из-за отсутствия обязательного минимума. Сервер не подставляет текущий минимум и не создаёт план изменения цены. Ни вызова Ozon, ни резервирования нет.
