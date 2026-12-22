---
allureid: b7f0e7f2-1b75-4e43-8339-c3a4ea001912
task: codex/ozon-new-product-storage-margin
type: automated
---

# К9, К1 · Цепочка правок без оценки новинки

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/web/routers/test_ozon_storage_api.py#L237)

## Предусловия

Есть права на активный X в A. Использовать `POST /api/unit-economics-1c/ozon/calculator/calculate?store=A&article=X` с `values` и последовательными `edits`. Передавать результат предыдущего успешного запроса как следующие `values`. Все расходы известны, реклама 20 ₽ на единицу, исходная цена 1 000 ₽ и закупка 400 ₽.

## Входные данные

`storage_amount=null`, `storage_fbs_only_zero=true`, `storage_manual=false`, `new_product_costs=null`.

## Шаги

1. Рассчитать исходный сценарий, затем передать правки `seller_price=1100` и `purchase=410`. Зафиксировать прибыль на штуку P.
2. Внести `storage_amount=15.50`, затем изменить цену до 1 150 ₽. Сравнить с расчётом без правки хранения при той же цене.
3. Передать `field=storage_amount`, `value=null`. Повторить расчёт с пустым `edits`.

## Ожидаемый результат

HTTP 200 на каждом шаге. До правки хранение 0 ₽. После ввода `storage_manual=true`, прибыль P − 15,50 ₽. Сумма сохраняется при смене цены. После очистки и повторного расчёта `storage_manual=false`, `storage_amount=0`, `storage_fbs_only_zero=true`, цена 1 150 ₽, закупка 410 ₽. Прибыль снова совпадает с контролем. Нет записи цены, расходов или поправок.
