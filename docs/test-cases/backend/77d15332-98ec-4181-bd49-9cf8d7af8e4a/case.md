---
allureid: 77d15332-98ec-4181-bd49-9cf8d7af8e4a
task: codex/ff-import-unmatched-items
type: automated
---

# B16. Нет ключа операции · К6

[План](../../../tasks/codex/ff-import-unmatched-items/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#backend)

Автотест — [tests/web/routers/test_stock_mutations.py](../../../../tests/web/routers/test_stock_mutations.py#L509).

## Предусловия

В изолированной БД для `rimili` на `WB` есть только A (`1001`, «Товар A») и B (`1002`, «Товар B»). На ФФ «Тест» у них соответственно 10 и 5 шт. Пользователь вошёл в тестовую сессию. Перед отправкой зафиксировать остатки, поставки, историю операций, журнал действий и сохранённые результаты запросов.

## Входные данные

`fulfillment=Тест`, `marketplace=WB`, `note=Поставка 17`. В поле `file` передать книгу `stock.xlsx`. На первом листе воспроизвести [контрольный лист](../../../tasks/codex/ff-import-unmatched-items/test-cases.md#контрольный-лист) с текстовыми кодами и пустыми строками.

## Шаги

1. Отправить `POST /stock/rimili/upload-ff-stock` с `preview=1` без ключа. Получить 200, `ok=true`, итоги 343/323 и 6 пропусков на 20 шт. Сохранить `preview.confirmation_token` и убедиться, что в БД изменений нет.
2. Подтвердить тем же запросом с теми же байтами файла и токеном из проверки. Убрать `preview`, заголовок `Idempotency-Key` и массив пропусков не отправлять.
3. Сравнить HTTP-статус, JSON и состояние БД с ожидаемыми значениями. Проверить логи тестового окружения.

## Ожидаемый результат

Подтверждение возвращает HTTP 400, `ok=false`. В `error` указано, что требуется `Idempotency-Key` длиной 16–128 символов. В ответе нет `preview`, `report`, `confirmation_token` и `unmatched_items`. Все пять снимков совпадают с исходными. В логах нет массива пропусков.
