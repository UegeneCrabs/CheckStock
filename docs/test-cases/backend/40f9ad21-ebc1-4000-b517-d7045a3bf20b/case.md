---
allureid: 40f9ad21-ebc1-4000-b517-d7045a3bf20b
task: codex/ff-import-unmatched-items
type: automated
---

# B12. Обязательное примечание · К6

[План](../../../tasks/codex/ff-import-unmatched-items/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#backend)

Автотест — [tests/web/routers/test_stock_mutations.py](../../../../tests/web/routers/test_stock_mutations.py#L456).

## Предусловия

В изолированной БД для `rimili` на `WB` есть только A (`1001`, «Товар A») и B (`1002`, «Товар B»). На ФФ «Тест» у них соответственно 10 и 5 шт. Пользователь вошёл в тестовую сессию. Перед отправкой зафиксировать остатки, поставки, историю операций, журнал действий и сохранённые результаты запросов.

## Входные данные

`fulfillment=Тест`, `marketplace=WB`, `note="   "`. Кавычки обозначают границы трёх пробелов. В поле `file` передать книгу `stock.xlsx`. На первом листе воспроизвести [контрольный лист](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#контрольный-лист) с текстовыми кодами и пустыми строками.

## Шаги

1. Отправить `POST /stock/rimili/upload-ff-stock` с полем `preview=1` без токена и заголовка `Idempotency-Key`.
2. Сверить ошибку для пробельного примечания при заполненных остальных полях.
3. Сравнить HTTP-статус, JSON и состояние БД с ожидаемыми значениями. Проверить логи тестового окружения.

## Ожидаемый результат

HTTP 400, `ok=false`. Поле `error` требует указать примечание к операции. В ответе нет `preview`, `report`, `confirmation_token` и `unmatched_items`. Все пять снимков совпадают с исходными. В логах нет массива пропусков.
