---
allureid: e81875cb-1973-46f1-800c-e523cb4c7c21
task: codex/ozon-new-product-storage-margin
type: automated
---

# К8, К4 · Новинка без заказов с положительным остатком

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L945)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

Остаток X на Ozon с D−7. Заказов за все 30 подтверждённых дней нет. Полный отчёт с нулевой строкой X, по магазину 30,868 ₽ на 2,5 выкупа. Расходы на рекламу D известны.

## Шаги

1. В D после обеих выгрузок открыть `GET /api/unit-economics-1c/ozon?store=A&article=X`. Проверить `product.storage`, `new_product_costs` и `current_economics.calculation`.
2. Передать исходные данные карточки в `POST /api/unit-economics-1c/ozon/calculator/calculate?store=A&article=X` без правок. Сравнить хранение и `result` с текущей экономикой.
3. После закрытия D прочитать этот же день в `product.economics_7d.daily` и в `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7`.

## Ожидаемый результат

`storage.fbs_only_zero=false`. В Юните восстановлена сценарная оценка 12,35 ₽. В дне `expected_buyouts=0`, `profit=−40`, `margin_percent=null`. В истории −40 ₽ без `storage_estimated` в причинах и без признака использования средней.
