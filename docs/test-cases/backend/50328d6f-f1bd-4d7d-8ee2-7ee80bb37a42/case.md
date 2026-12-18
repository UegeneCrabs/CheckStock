---
allureid: 50328d6f-f1bd-4d7d-8ee2-7ee80bb37a42
task: codex/ff-import-unmatched-items
type: automated
---

# B17. Принять XLSX · К1, К6

[План](../../../tasks/codex/ff-import-unmatched-items/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#backend)

Автотест — [tests/web/routers/test_stock_mutations.py](../../../../tests/web/routers/test_stock_mutations.py#L523).

## Предусловия

В изолированной БД для `rimili` на `WB` есть только A (`1001`, «Товар A») и B (`1002`, «Товар B»). На ФФ «Тест» у них соответственно 10 и 5 шт. Пользователь вошёл в тестовую сессию. Перед отправкой зафиксировать остатки, поставки, историю операций, журнал действий и сохранённые результаты запросов.

## Входные данные

`fulfillment=Тест`, `marketplace=WB`, `note=Поставка 17`. В поле `file` передать книгу `stock.xlsx`. На первом листе воспроизвести [контрольный лист](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#контрольный-лист) с текстовыми кодами и пустыми строками. Новый `Idempotency-Key` — случайный UUID, ранее не использованный этим пользователем. Во всех запросах использовать одно имя и те же байты файла.

## Шаги

1. Отправить `POST /stock/rimili/upload-ff-stock` с `preview=1` без ключа. Получить 200, `ok=true`, итоги 343/323 и 6 пропусков на 20 шт. Сохранить `preview.confirmation_token` и убедиться, что в БД изменений нет.
2. Повторить POST с прежними данными формы, полученным `confirmation_token` и новым ключом в заголовке. Поля `preview` и `unmatched_items` не передавать.
3. Сопоставить поля `report` с ранее полученным `preview`, сверить остатки, историю, журнал действий и сохранённый результат. Просмотреть логи.

## Ожидаемый результат

HTTP 200, `ok=true`. В `report` остаются `table_title="stock.xlsx"`, `unmatched=6`, `unmatched_quantity=20` и следующие данные. `total_rows=8`, `source_quantity=343`, `matched_source_quantity=323`, `added_quantity=323`, `matched=2`, `applied=2`, `negative_skipped=[]`. В `items` только A с 200 шт. и B со 123 шт., со своими названиями и штрихкодами из каталога. У двух объектов `items` сохранён состав полей `article`, `barcode`, `name`, `quantity`. По сравнению с объектом предпросмотра в отчёте отсутствуют только `preview`, `confirmation_token` и `unmatched_items`.

Остатки A и B стали 210 и 128 шт. На пропущенные позиции записей остатков нет. Появились ровно одна поставка, одна операция `delivery` только для A и B и одна связанная запись журнала действий. Для ключа в `stock_mutation_requests` сохранены статус 200 и тот же JSON. В отчёте, истории, сохранённом ответе, журнале и логах нет `unmatched_items` и значений пропущенных кодов.
