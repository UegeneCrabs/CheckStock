---
allureid: 33073c2b-eaaa-49ce-b18c-de5849ab8ac9
task: codex/ff-import-unmatched-items
type: automated
---

# B15. Нет токена · К6

[План](../../../tasks/codex/ff-import-unmatched-items/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#backend)

Автотест — [tests/web/routers/test_stock_mutations.py](../../../../tests/web/routers/test_stock_mutations.py#L496).

## Предусловия

В изолированной БД для `rimili` на `WB` есть только A (`1001`, «Товар A») и B (`1002`, «Товар B»). На ФФ «Тест» у них соответственно 10 и 5 шт. Пользователь вошёл в тестовую сессию. Перед отправкой зафиксировать остатки, поставки, историю операций, журнал действий и сохранённые результаты запросов.

## Входные данные

`fulfillment=Тест`, `marketplace=WB`, `note=Поставка 17`. В поле `file` передать книгу `stock.xlsx`. На первом листе воспроизвести [контрольный лист](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#контрольный-лист) с текстовыми кодами и пустыми строками. Новый `Idempotency-Key` — случайный UUID, ранее не использованный этим пользователем.

## Шаги

1. Отправить `POST /stock/rimili/upload-ff-stock` с ключом, без полей `preview` и `confirmation_token`.
2. Сверить отказ в начислении и проверить отсутствие записи по переданному ключу.
3. Сравнить HTTP-статус, JSON и состояние БД с ожидаемыми значениями. Проверить логи тестового окружения.

## Ожидаемый результат

HTTP 400, `ok=false`, `error="Сначала проверьте количество и подтвердите внесение"`. Новый ключ свободен. В ответе нет `preview`, `report`, `confirmation_token` и `unmatched_items`. Все пять снимков совпадают с исходными. В логах нет массива пропусков.
