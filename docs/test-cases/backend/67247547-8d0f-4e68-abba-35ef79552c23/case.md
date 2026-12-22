---
allureid: 67247547-8d0f-4e68-abba-35ef79552c23
task: codex/ozon-new-product-storage-margin
type: automated
---

# К9 · Некорректная поправка хранения

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/web/routers/test_ozon_storage_api.py#L319)

## Предусловия

Есть права на активный X в A. Использовать `POST /api/unit-economics-1c/ozon/calculator/calculate?store=A&article=X` с `values` и последовательными `edits`. Передавать результат предыдущего успешного запроса как следующие `values`. Все расходы известны, реклама 20 ₽ на единицу, исходная цена 1 000 ₽ и закупка 400 ₽.

## Входные данные

В исходном наборе есть ноль FBS. Зафиксировать исходные данные товара и журнал.

## Шаги

1. Передать `edits` с `field=storage_amount` и строкой `abc` в `value`.
2. Проверить ошибку, повторить корректный запрос с исходными данными и сверить журнал.

## Ожидаемый результат

Первый ответ HTTP 422 с ошибкой поля, без принятого результата. Повторный ответ HTTP 200, хранение 0 ₽ без ручной правки. Состояние товара и журнал прежние.
