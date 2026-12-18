---
allureid: 141bd3c5-272e-4ddf-87ce-2fb730f785ef
task: codex/ff-import-unmatched-items
type: automated
---

# B06. Ни одного совпадения · К2, К4, К5

[План](../../../tasks/codex/ff-import-unmatched-items/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#backend)

Автотест — [tests/web/routers/test_stock_mutations.py](../../../../tests/web/routers/test_stock_mutations.py#L363).

## Предусловия

В изолированной БД для `rimili` на `WB` есть только A (`1001`, «Товар A») и B (`1002`, «Товар B»). На ФФ «Тест» у них соответственно 10 и 5 шт. Пользователь вошёл в тестовую сессию. Перед отправкой зафиксировать остатки, поставки, историю операций, журнал действий и сохранённые результаты запросов.

## Входные данные

`fulfillment=Тест`, `marketplace=WB`, `note=Поставка 17`. Для поля `file` создать `stock.xlsx` с заголовком `ARTICLE, BARCODE, QTY` в строке 1. В строках 2–14 указать по 1 шт. Для номера строки N использовать артикул `U-N` и текстовый штрихкод из `000` и десятичной записи N. В строке 14 вместо этих кодов записать текст `<код>&"А"` с 120 буквами Z в конце и текстовый штрихкод из 40 нулей и цифр 14.

## Шаги

1. Отправить `POST /stock/rimili/upload-ff-stock` с полем `preview=1` без токена и заголовка `Idempotency-Key`.
2. Разобрать JSON, пройти все элементы массива и посимвольно сопоставить коды, в особенности у последнего элемента.
3. Сравнить HTTP-статус, JSON и состояние БД с ожидаемыми значениями. Проверить логи тестового окружения.

## Ожидаемый результат

HTTP 200, `ok=true`. В `preview` есть `preview=true` и непустой `confirmation_token`. Поля `report` нет.

`total_rows=13`, `source_quantity=13`, `matched=applied=matched_source_quantity=added_quantity=0` и `items=[]`. Массив `unmatched_items` содержит 13 объектов с целыми `source_row` от 2 до 14 по порядку и целым `quantity=1` у каждого. Все строки `article` и `barcode` совпадают с ячейками, включая длину, спецсимволы и ведущие нули последней строки. `unmatched=unmatched_quantity=13`.

Все пять снимков совпадают с исходными. В логах нет массива пропусков.
