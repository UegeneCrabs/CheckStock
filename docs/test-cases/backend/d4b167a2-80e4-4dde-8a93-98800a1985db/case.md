---
allureid: d4b167a2-80e4-4dde-8a93-98800a1985db
task: codex/ff-import-unmatched-items
type: automated
---

# B05. Границы каталога · К1, К3

[План](../../../tasks/codex/ff-import-unmatched-items/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#backend)

Автотест — [tests/web/routers/test_stock_mutations.py](../../../../tests/web/routers/test_stock_mutations.py#L343).

## Предусловия

В изолированной БД на OZON магазина `tris` есть только A. X присутствует только на WB магазина `tris`, Y только на OZON магазина `rimili`. Псевдонимов нет. Пользователь вошёл в тестовую сессию. Перед отправкой зафиксировать остатки, поставки, историю операций, журнал действий и сохранённые результаты запросов.

## Входные данные

`fulfillment=Тест`, `marketplace=OZON`, `note=Поставка 17`. Для поля `file` создать `stock.xlsx` с заголовком `ARTICLE, BARCODE, QTY` в строке 1. В строках 2–4 указать `["A","",2]`, `["X","",3]` и `["Y","",4]`.

## Шаги

1. Отправить `POST /stock/tris/upload-ff-stock` с полем `preview=1` без токена и заголовка `Idempotency-Key`.
2. Сравнить распознанные артикулы и пропуски с тремя изолированными каталогами.
3. Сравнить HTTP-статус, JSON и состояние БД с ожидаемыми значениями. Проверить логи тестового окружения.

## Ожидаемый результат

HTTP 200, `ok=true`. В `preview` есть `preview=true` и непустой `confirmation_token`. Поля `report` нет.

`total_rows=3`, `source_quantity=9`, `matched_source_quantity=added_quantity=2`. В `items` только A с 2 шт. В `unmatched_items` подряд `{"source_row":3,"article":"X","barcode":"","quantity":3}` и `{"source_row":4,"article":"Y","barcode":"","quantity":4}`. `unmatched=2`, `unmatched_quantity=7`.

Все пять снимков совпадают с исходными. В логах нет массива пропусков.
