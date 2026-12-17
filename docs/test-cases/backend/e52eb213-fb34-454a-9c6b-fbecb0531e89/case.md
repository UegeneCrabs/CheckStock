---
allureid: e52eb213-fb34-454a-9c6b-fbecb0531e89
task: codex/ozon-price-recovery
type: automated
---

# H11 · Нет явного согласия (К5, К8)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_prices.py) · `tests/web/routers/test_ozon_prices.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

База `/api/unit-economics-1c/ozon/prices`. Запросы JSON с `Accept: application/json`. По умолчанию у автора есть активная сессия и доступ к экономике и магазину TRIS. Товар A-17 в работе. Для обычного POST `/preview` использовать `{"store":"TRIS","article":"A-17","target_field":"base_price","target_price":"1100"}`. Для `/{id}/confirm?store=TRIS` передавать `{"confirmed":true}`, для `/{id}/check?store=TRIS` — `{}`.

## Данные

У автора есть действующий prepared с неизменившимися условиями. Зарегистрировать UUID и время updated_at.

## Шаги

1. Передать на POST confirm этого UUID JSON {"confirmed":false} вместо согласия.
2. Прочитать прежнюю операцию и обе таблицы резервов. Убедиться, что исполнитель не начал обработку.
3. Сравнить HTTP-статус, JSON и сохранённые данные до и после запросов. Проверить журнал обращений к Ozon.

## Ожидаемый результат

HTTP 422 по полю confirmed. Прежний prepared и время обновления сохранены, нет резервирования, импорта или запуска отправителя.
