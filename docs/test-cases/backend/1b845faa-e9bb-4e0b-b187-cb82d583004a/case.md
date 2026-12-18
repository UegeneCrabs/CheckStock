---
allureid: 1b845faa-e9bb-4e0b-b187-cb82d583004a
task: codex/ff-import-unmatched-items
type: automated
---

# B07. Только нулевые пропуски · К2, К3, К4

[План](../../../tasks/codex/ff-import-unmatched-items/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#backend)

Автотест — [tests/web/routers/test_stock_mutations.py](../../../../tests/web/routers/test_stock_mutations.py#L379).

## Предусловия

В изолированной БД для `rimili` на `WB` есть только A (`1001`, «Товар A») и B (`1002`, «Товар B»). На ФФ «Тест» у них соответственно 10 и 5 шт. Пользователь вошёл в тестовую сессию. Перед отправкой зафиксировать остатки, поставки, историю операций, журнал действий и сохранённые результаты запросов.

## Входные данные

`fulfillment=Тест`, `marketplace=WB`, `note=Поставка 17`. Для поля `file` создать `stock.xlsx` с заголовком `ARTICLE, BARCODE, QTY` в строке 1. В строках 2–5 записать `["A","",8]`, `["N0","",0]`, `["N1","",null]` и `["N2","","нет"]`. В строке 4 оставить ячейку количества пустой.

## Шаги

1. Отправить `POST /stock/rimili/upload-ff-stock` с полем `preview=1` без токена и заголовка `Idempotency-Key`.
2. Проверить наличие трёх отдельных элементов при нулевой сумме, их типы и итог по A.
3. Сравнить HTTP-статус, JSON и состояние БД с ожидаемыми значениями. Проверить логи тестового окружения.

## Ожидаемый результат

HTTP 200, `ok=true`. В `preview` есть `preview=true` и непустой `confirmation_token`. Поля `report` нет.

`total_rows=4`, `source_quantity=matched_source_quantity=added_quantity=8`. В `items` только A с 8 шт. `negative_skipped=[]`. В `unmatched_items` подряд идут N0, N1 и N2 с номерами 3, 4 и 5. У каждого `barcode=""` и целое `quantity=0`. `unmatched=3`, `unmatched_quantity=0`.

Все пять снимков совпадают с исходными. В логах нет массива пропусков.
