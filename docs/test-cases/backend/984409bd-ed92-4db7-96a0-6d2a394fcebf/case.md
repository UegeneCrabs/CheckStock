---
allureid: 984409bd-ed92-4db7-96a0-6d2a394fcebf
task: codex/ozon-new-product-storage-margin
type: automated
---

# К9, К8 · Явный ноль в сценарии со средней

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/web/routers/test_ozon_storage_api.py#L271)

## Предусловия

Есть права на активный X в A. Использовать `POST /api/unit-economics-1c/ozon/calculator/calculate?store=A&article=X` с `values` и последовательными `edits`. Передавать результат предыдущего успешного запроса как следующие `values`. Все расходы известны, реклама 20 ₽ на единицу, исходная цена 1 000 ₽ и закупка 400 ₽.

## Входные данные

У новинки `storage_fbs_only_zero=false`, `new_product_costs.storage` содержит 30,868 ₽ на 2,5 единицы. Вручную хранение ещё не задано.

## Шаги

1. Получить исходный расчёт. Передать правку `storage_amount=0`.
2. Повторно рассчитать после изменения закупки. Затем очистить только хранение через `value=null`.

## Ожидаемый результат

HTTP 200. Ручной ноль сохраняется с `storage_manual=true`, увеличивает прибыль на единицу на 12,35 ₽. Очистка восстанавливает среднюю 12,35 ₽ с `storage_manual=false`, сохраняет изменённую закупку.
