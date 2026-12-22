---
allureid: f5529b3c-e9ef-4ad4-9ea9-a8dd5c489dca
task: codex/ozon-new-product-storage-margin
type: automated
---

# К8 · Средняя по всему магазину и одно округление

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L874)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

У новинки X нет собственной суммы. В D заказано 4 шт. FBO. В отчёте от 14.12 по X нет заказов и расходов, по магазину 30,868 ₽ на 2,5 ожидаемого выкупа. Возраст на D равен 7 дням. Дневные параметры и покрытие полные. За 14.11…13.12 по B расход 20,004 ₽ и (4−1) × 50% = 1,5, по C расход 8 ₽ и 2 × 50% = 1, по E без заказов 2,864 ₽ и 0. Все строки из A. В другом магазине сумма иная. В карточке выбран один X.

## Шаги

1. В D после обеих выгрузок открыть `GET /api/unit-economics-1c/ozon?store=A&article=X`. Проверить `product.storage`, `new_product_costs` и `current_economics.calculation`.
2. Передать исходные данные карточки в `POST /api/unit-economics-1c/ozon/calculator/calculate?store=A&article=X` без правок. Сравнить хранение и `result` с текущей экономикой.
3. После закрытия D прочитать этот же день в `product.economics_7d.daily` и в `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7`.

## Ожидаемый результат

В карточке `storage.fbs_only_zero=false`, `new_product_costs.storage` содержит период отчёта, `expenses=30.868`, `expected_units=2.5`. Деление 30,868 / 2,5 даёт 12,3472 ₽, без округления исходных строк. В Юните `storage_amount=12.35`. Хранение 12,35 ₽. В `issues` есть `storage_estimated`, в `missing` нет `storage_amount`. Прибыль 635,30 ₽, на штуку 317,65 ₽, маржа 31,77%. История даёт те же сумму дня и процент, `storage_estimated=true`. Сумма входит в итог с пометкой о неполноте.
