---
allureid: e820b196-7f10-4dbc-845f-53fc72edd944
task: codex/ozon-new-product-storage-margin
type: automated
---

# К8, К3 · Неполный отчёт для средней

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L989)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

X — новинка с четырьмя FBO в D, без своей суммы. Применить изменение к обычному набору магазина за 14.12. Новый отчёт за 14.12 имеет `partial` и 29 дат. За 07.12 сохранён полный отчёт со средней 17 ₽.

## Шаги

1. В D после обеих выгрузок открыть `GET /api/unit-economics-1c/ozon?store=A&article=X`. Проверить `product.storage`, `new_product_costs` и `current_economics.calculation`.
2. Передать исходные данные карточки в `POST /api/unit-economics-1c/ozon/calculator/calculate?store=A&article=X` без правок. Сравнить хранение и `result` с текущей экономикой.
3. После закрытия D прочитать этот же день в `product.economics_7d.daily` и в `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7`.

## Ожидаемый результат

`new_product_costs.storage` отсутствует или пусто, Юнит не подставляет сумму. При успешном чтении `inputs.storage_amount=null`, в `missing` есть `storage_amount`. При двух ожидаемых выкупах нет прибыли и процента. В истории `margin_rub=null`, `margin_percent=null`, `storage_estimated=false`. Пропуск не добавляет денег в итог.
