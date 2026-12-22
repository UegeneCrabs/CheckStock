---
allureid: 736f3c5b-4274-49ce-837f-ce80af1dd63c
task: codex/ozon-new-product-storage-margin
type: automated
---

# К3, К4 · Окно без заказов у старого товара

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L522)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

Возраст X по первому остатку 40 дней. Все 30 дней подтверждены обеими схемами, заказов нет. В полном отчёте X есть с нулевыми расходами и пустой суммой на штуку. Реклама за D подтверждена, 40 ₽.

## Шаги

1. В D после обеих выгрузок открыть `GET /api/unit-economics-1c/ozon?store=A&article=X`. Проверить `product.storage`, `new_product_costs` и `current_economics.calculation`.
2. Передать исходные данные карточки в `POST /api/unit-economics-1c/ozon/calculator/calculate?store=A&article=X` без правок. Сравнить хранение и `result` с текущей экономикой.
3. После закрытия D прочитать этот же день в `product.economics_7d.daily` и в `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7`.

## Ожидаемый результат

`storage.fbs_only_zero=false`. В Юните нет суммы, в дне нет основания записать ноль хранения. При `expected_buyouts=0` прибыль и `margin_rub` равны −40 ₽, `margin_percent=null`, оценка не отмечена.
