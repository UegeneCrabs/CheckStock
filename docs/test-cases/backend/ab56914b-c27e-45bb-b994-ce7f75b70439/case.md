---
allureid: ab56914b-c27e-45bb-b994-ce7f75b70439
task: codex/ozon-new-product-storage-margin
type: automated
---

# К9 · Старый запрос калькулятора

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/web/routers/test_ozon_storage_api.py#L302)

## Предусловия

Есть права на активный X в A. Использовать `POST /api/unit-economics-1c/ozon/calculator/calculate?store=A&article=X` с `values` и последовательными `edits`. Передавать результат предыдущего успешного запроса как следующие `values`. Все расходы известны, реклама 20 ₽ на единицу, исходная цена 1 000 ₽ и закупка 400 ₽.

## Входные данные

Передать `storage_amount=6` без ключа `storage_fbs_only_zero`, без средней магазина.

## Шаги

1. Рассчитать без правок.
2. Передать прежние входы и `edits` с изменением `seller_price` до 1 100 ₽.

## Ожидаемый результат

Оба ответа HTTP 200, `storage_amount=6`, в `result.missing` нет хранения. Отсутствие нового поля не заставляет применять ноль.
