---
allureid: f3937129-10f5-44b9-b2ad-a63334457c37
task: codex/ff-import-unmatched-items
type: automated
---

# B11. Сессия отсутствует · К6

[План](../../../tasks/codex/ff-import-unmatched-items/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#backend)

Автотест — [tests/web/routers/test_stock_mutations.py](../../../../tests/web/routers/test_stock_mutations.py#L442).

## Предусловия

В изолированной БД для `rimili` на `WB` есть только A (`1001`, «Товар A») и B (`1002`, «Товар B»). На ФФ «Тест» у них соответственно 10 и 5 шт. Отправлять через приложение с действующим middleware аутентификации. В клиенте нет сессионной cookie. Перед отправкой зафиксировать остатки, поставки, историю операций, журнал действий и сохранённые результаты запросов.

## Входные данные

`fulfillment=Тест`, `marketplace=WB`, `note=Поставка 17`. В поле `file` передать книгу `stock.xlsx`. На первом листе воспроизвести [контрольный лист](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#контрольный-лист) с текстовыми кодами и пустыми строками.

## Шаги

1. Отправить `POST /stock/rimili/upload-ff-stock` с полем `preview=1` без токена и заголовка `Idempotency-Key`.
2. Проверить отказ в доступе и убедиться, что в JSON не раскрыты сведения из файла.
3. Сравнить HTTP-статус, JSON и состояние БД с ожидаемыми значениями. Проверить логи тестового окружения.

## Ожидаемый результат

HTTP 401, `ok=false`, `error="Требуется вход в систему"`. Кодов товаров и количеств в теле нет. В ответе нет `preview`, `report`, `confirmation_token` и `unmatched_items`. Все пять снимков совпадают с исходными. В логах нет массива пропусков.
