---
allureid: d0e526ee-3a1e-4ecb-b179-00493da7bcfa
task: codex/ozon-new-product-storage-margin
type: automated
---

# К3, К7 · Нет исходной загрузки заказов за D

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L622)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

В D−1 у старого X есть FBS, в D нет строк и подтверждений `ozon_order_days` и `economics_source_days`. Полный отчёт с нулевой строкой X доступен. В D известна реклама 40 ₽, нет сохранённых результатов.

## Шаги

1. 21.12 запросить `GET /api/unit-economics-1c/ozon?store=A&article=X&period_days=7` и найти D в `product.economics_7d.daily`.
2. Запросить `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7` и сопоставить дату, сумму и признаки с днём таблицы.

## Ожидаемый результат

В D нет права на ноль FBS. `orders=null`, `expected_buyouts=null`, в `missing` есть `orders_count`. В графике `orders_count`, `margin_rub` и `margin_percent` пусты. Ни ноль, ни −40 ₽ не добавлены к итогу.
