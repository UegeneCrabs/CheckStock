---
allureid: c7f4ec37-7346-41c6-97a1-094a42173a4c
task: codex/ozon-new-product-storage-margin
type: automated
---

# К8 · Первый обычный день

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L914)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

У X нет собственной суммы. В D заказано 4 шт. FBO. В отчёте от 14.12 по X нет заказов и расходов, по магазину 30,868 ₽ на 2,5 ожидаемого выкупа. Дневные параметры и покрытие полные. Первое положительное наличие 28.11, первый заказ 20.12. Более поздние данные о заказах не сокращают возраст.

## Шаги

1. В D после обеих выгрузок открыть `GET /api/unit-economics-1c/ozon?store=A&article=X`. Проверить `product.storage`, `new_product_costs` и `current_economics.calculation`.
2. Передать исходные данные карточки в `POST /api/unit-economics-1c/ozon/calculator/calculate?store=A&article=X` без правок. Сравнить хранение и `result` с текущей экономикой.
3. После закрытия D прочитать этот же день в `product.economics_7d.daily` и в `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7`.

## Ожидаемый результат

`is_new=false`, возраст 22 дня, `storage.fbs_only_zero=false`, в Юните нет суммы. При успешном чтении `inputs.storage_amount=null`, в `missing` есть `storage_amount`. При двух ожидаемых выкупах нет прибыли и процента. В истории `margin_rub=null`, `margin_percent=null`, `storage_estimated=false`. Пропуск не добавляет денег в итог.
