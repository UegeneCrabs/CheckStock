---
allureid: eee89db0-5ad8-4167-81af-0049de753104
task: codex/ozon-new-product-storage-margin
type: automated
---

# К4 · Без заказов и снимка маржи

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L760)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК проверяется поведение без снимка маржи. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

За D обе схемы закрыты без заказов. Убрать дневной снимок маржи. Реклама по обязательным источникам подтверждена с нулевой суммой.

## Шаги

1. 21.12 запросить `GET /api/unit-economics-1c/ozon?store=A&article=X&period_days=7` и найти D в `product.economics_7d.daily`.
2. Запросить `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7` и сопоставить дату, сумму и признаки с днём таблицы.

## Ожидаемый результат

В дневном расчёте `expected_buyouts=0`, `profit=0`. Точка `margin_rub=0` сохраняется, `margin_percent=null`, `storage_estimated=false`. Не появляется новый снимок.
