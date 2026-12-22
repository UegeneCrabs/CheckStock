---
allureid: ac57c577-a2b2-41f4-804d-dfdfd22396f1
task: codex/ozon-new-product-storage-margin
type: automated
---

# К8, К6 · Средняя численно равна нулю

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L1048)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

У новинки X нет собственной суммы. В D заказано 4 шт. FBO. В отчёте от 14.12 по X нет заказов и расходов, по магазину 30,868 ₽ на 2,5 ожидаемого выкупа. Возраст на D равен 7 дням. Дневные параметры и покрытие полные. Для всего магазина заменить расходы отчёта на подтверждённые нули, сумму ожидаемых выкупов оставить 2,5.

## Шаги

1. В D после обеих выгрузок открыть `GET /api/unit-economics-1c/ozon?store=A&article=X`. Проверить `product.storage`, `new_product_costs` и `current_economics.calculation`.
2. Передать исходные данные карточки в `POST /api/unit-economics-1c/ozon/calculator/calculate?store=A&article=X` без правок. Сравнить хранение и `result` с текущей экономикой.
3. После закрытия D прочитать этот же день в `product.economics_7d.daily` и в `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7`.

## Ожидаемый результат

`storage.fbs_only_zero=false`. В Юните 0 ₽ именно по средней. В дне `storage_amount=0` и `storage_estimated` в `issues`. В истории `margin_rub=660`, `margin_percent=33`, `storage_estimated=true`. Признак отражает происхождение числа.
