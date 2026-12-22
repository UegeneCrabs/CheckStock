---
allureid: 6a53afc5-ba2f-4720-bf85-aea5645da2a6
task: codex/ozon-new-product-storage-margin
type: automated
---

# К1, К7 · Известная сумма в старом снимке

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L1103)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

Первый положительный остаток X был за 40 дней до D. В D заказано 4 шт. FBS, FBO в окне нет. Обе схемы подтверждены за 30 дней. В полном отчёте от 14.12 есть строка X из каталога с нулевыми расходами и без суммы на штуку. Для этого случая сохранить в исходном снимке `inputs.storage_amount=7`. Поправок нет. В более позднюю дату Юнит правомерно получает ноль.

## Шаги

1. 21.12 запросить `GET /api/unit-economics-1c/ozon?store=A&article=X&period_days=7` и найти D в `product.economics_7d.daily`.
2. Запросить `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7` и сопоставить дату, сумму и признаки с днём таблицы.

## Ожидаемый результат

В D действуют 7 ₽. За день 646 ₽ и 32,3%, `storage_estimated=false`. Данные сегодняшней карточки не затирают установленную сумму, в БД остаётся 7 ₽.
