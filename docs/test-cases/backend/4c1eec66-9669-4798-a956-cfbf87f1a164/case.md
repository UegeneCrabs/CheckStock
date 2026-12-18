---
allureid: 4c1eec66-9669-4798-a956-cfbf87f1a164
task: codex/ff-import-unmatched-items
type: automated
---

# B24. Нет обязательного поля · К6

[План](../../../tasks/codex/ff-import-unmatched-items/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#backend)

Автотест — [tests/web/routers/test_stock_mutations.py](../../../../tests/web/routers/test_stock_mutations.py#L669).

## Предусловия

В изолированной БД для `rimili` на `WB` есть только A (`1001`, «Товар A») и B (`1002`, «Товар B»). На ФФ «Тест» у них соответственно 10 и 5 шт. Пользователь вошёл в тестовую сессию. Перед отправкой зафиксировать остатки, поставки, историю операций, журнал действий и сохранённые результаты запросов.

## Входные данные

`marketplace=WB`, `note=Поставка 17`. Исключить поле `fulfillment` целиком. В поле `file` передать книгу `stock.xlsx`. На первом листе воспроизвести [контрольный лист](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#контрольный-лист) с текстовыми кодами и пустыми строками.

## Шаги

1. Отправить `POST /stock/rimili/upload-ff-stock` с полем `preview=1` без токена и заголовка `Idempotency-Key`.
2. Сверить путь к ошибочному полю в JSON валидации.
3. Сравнить HTTP-статус, JSON и состояние БД с ожидаемыми значениями. Проверить логи тестового окружения.

## Ожидаемый результат

HTTP 422. Массив `detail` содержит ошибку отсутствующего обязательного поля с `loc=["body","fulfillment"]`. Ответ не содержит сведений о товарах. В ответе нет `preview`, `report`, `confirmation_token` и `unmatched_items`. Все пять снимков совпадают с исходными. В логах нет массива пропусков.
