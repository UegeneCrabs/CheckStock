---
allureid: 1b2ab7ef-c082-4bab-b1ff-e26a9232bf26
task: codex/ozon-price-recovery
type: automated
---

# H06 · Проверка через check без worker (К2, К5, К7, К8)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_prices.py) · `tests/web/routers/test_ozon_prices.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

База `/api/unit-economics-1c/ozon/prices`. Запросы JSON с `Accept: application/json`. По умолчанию у автора есть активная сессия и доступ к экономике и магазину TRIS. Товар A-17 в работе. Для обычного POST `/preview` использовать `{"store":"TRIS","article":"A-17","target_field":"base_price","target_price":"1100"}`. Для `/{id}/confirm?store=TRIS` передавать `{"confirmed":true}`, для `/{id}/check?store=TRIS` — `{}`.

## Данные

Нет worker, настроек доступа к Ozon и сети. У своей uncertain с резервом sent_at=T, проверка в T+900. В журнале сохранены причина, квитанция и наблюдение.

## Шаги

1. Выполнить POST check, перечитать БД. Не восстанавливая токен, снова вызвать check и затем confirm того же UUID.
2. Сравнить все ответы по UUID, состоянию, полям времени и наблюдению, проверить освобождение и наличие запущенных задач.
3. Сравнить HTTP-статус, JSON и сохранённые данные до и после запросов. Проверить журнал обращений к Ozon.

## Ожидаемый результат

HTTP 200 с closed_unconfirmed во всех трёх ответах, тот же UUID и сохранённые доказательства. С первого запроса резерв отсутствует. Повторы не обновляют запись и не получают реквизиты для внешнего вызова. Ни запусков отправки, ни сетевых запросов нет.
