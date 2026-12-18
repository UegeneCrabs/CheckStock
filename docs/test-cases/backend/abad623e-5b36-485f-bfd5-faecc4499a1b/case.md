---
allureid: abad623e-5b36-485f-bfd5-faecc4499a1b
task: codex/ff-import-unmatched-items
type: automated
---

# B04. Все строки распознаны · К3, К4

[План](../../../tasks/codex/ff-import-unmatched-items/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#backend)

Автотест — [tests/web/routers/test_stock_mutations.py](../../../../tests/web/routers/test_stock_mutations.py#L326).

## Предусловия

В изолированной БД для `rimili` на `WB` есть только A (`1001`, «Товар A») и B (`1002`, «Товар B»). На ФФ «Тест» у них соответственно 10 и 5 шт. Пользователь вошёл в тестовую сессию. У A и B есть дополнительный общий штрихкод `9000`. Псевдоним `A-OLD` и дополнительный штрихкод `1007` принадлежат только A. Перед отправкой зафиксировать остатки, поставки, историю операций, журнал действий и сохранённые результаты запросов.

## Входные данные

`fulfillment=Тест`, `marketplace=WB`, `note=Поставка 17`. Для поля `file` создать `stock.xlsx` с заголовком `ARTICLE, BARCODE, QTY` в строке 1. Заполнить строки 2–4 массивами `["A","9000",2]`, `["A-OLD","",3]` и `["","1007",4]`.

## Шаги

1. Отправить `POST /stock/rimili/upload-ff-stock` с полем `preview=1` без токена и заголовка `Idempotency-Key`.
2. Сверить число исходных строк, число разных артикулов и итог по A.
3. Сравнить HTTP-статус, JSON и состояние БД с ожидаемыми значениями. Проверить логи тестового окружения.

## Ожидаемый результат

HTTP 200, `ok=true`. В `preview` есть `preview=true` и непустой `confirmation_token`. Поля `report` нет.

`total_rows=3`, `source_quantity=matched_source_quantity=added_quantity=9`, `matched=applied=1`. Единственный элемент `items` содержит артикул A, название «Товар A», основной штрихкод `"1001"` и количество 9. У B прибавки нет. `unmatched_items=[]`, `unmatched=unmatched_quantity=0`.

Все пять снимков совпадают с исходными. В логах нет массива пропусков.
