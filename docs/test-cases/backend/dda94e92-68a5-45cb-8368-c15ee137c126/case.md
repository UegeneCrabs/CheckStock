---
allureid: dda94e92-68a5-45cb-8368-c15ee137c126
task: codex/ff-import-unmatched-items
type: automated
---

# B03. Нумерация и колонка количества · К2, К3

[План](../../../tasks/codex/ff-import-unmatched-items/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#backend)

Автотест — [tests/web/routers/test_stock_mutations.py](../../../../tests/web/routers/test_stock_mutations.py#L294).

## Предусловия

В изолированной БД для `rimili` на `OZON` есть только A (`1001`, «Товар A») и B (`1002`, «Товар B»). На ФФ «Тест» у них соответственно 10 и 5 шт. Пользователь вошёл в тестовую сессию. Перед отправкой зафиксировать остатки, поставки, историю операций, журнал действий и сохранённые результаты запросов.

## Входные данные

`fulfillment=Тест`, `marketplace=OZON`, `note=Поставка 17`. В `file` передать `rows.xlsx` со служебным текстом в строках 1–9. Строка 10 содержит `ARTICLE, BARCODE, OZON, WB`. Строка 11 пустая. В строке 12 оба кода пустые, количества 90 и 99. В строке 13 указать NEG без штрихкода, 80 и число `-2` (при текстовом вводе использовать знак `-`, U+002D). В строке 14 указать U и текст `0014`, 70 и текст `3,9`.

## Шаги

1. Отправить `POST /stock/rimili/upload-ff-stock` с полем `preview=1` без токена и заголовка `Idempotency-Key`.
2. Сопоставить строки 11–14 с полями пропусков, отрицательных значений и итогами.
3. Сравнить HTTP-статус, JSON и состояние БД с ожидаемыми значениями. Проверить логи тестового окружения.

## Ожидаемый результат

HTTP 200, `ok=true`. В `preview` есть `preview=true` и непустой `confirmation_token`. Поля `report` нет.

Колонка `WB` сохраняет приоритет для количества, хотя выбрана площадка `OZON` и её колонка расположена раньше. В `unmatched_items` только `{"source_row":14,"article":"U","barcode":"0014","quantity":3}`. В `negative_skipped` только `{"article":"NEG","quantity":-2}`.

`total_rows=1`, `source_quantity=3`, `unmatched=1`, `unmatched_quantity=3`, `added_quantity=0`, `items=[]`.

Все пять снимков совпадают с исходными. В логах нет массива пропусков.
