---
allureid: c7d86482-a193-4998-af42-3e306789f2fa
task: codex/ozon-new-product-storage-margin
type: automated
---

# К8 · Последний день новизны

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L901)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

У новинки X нет собственной суммы. В D заказано 4 шт. FBO. В отчёте от 14.12 по X нет заказов и расходов, по магазину 30,868 ₽ на 2,5 ожидаемого выкупа. Дневные параметры и покрытие полные. Первый положительный остаток на Ozon 29.11, первый заказ 20.12. На момент чтения 21.12 товар уже обычный.

## Шаги

1. В D после обеих выгрузок открыть `GET /api/unit-economics-1c/ozon?store=A&article=X`. Проверить `product.storage`, `new_product_costs` и `current_economics.calculation`.
2. Передать исходные данные карточки в `POST /api/unit-economics-1c/ozon/calculator/calculate?store=A&article=X` без правок. Сравнить хранение и `result` с текущей экономикой.
3. После закрытия D прочитать этот же день в `product.economics_7d.daily` и в `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7`.

## Ожидаемый результат

20.12 `is_new=true`, возраст 21 календарный день. При чтении 21.12 сохраняется оценка за 20.12. Хранение 12,35 ₽. В `issues` есть `storage_estimated`, в `missing` нет `storage_amount`. Прибыль 635,30 ₽, на штуку 317,65 ₽, маржа 31,77%. История даёт те же сумму дня и процент, `storage_estimated=true`. Сумма входит в итог с пометкой о неполноте.
