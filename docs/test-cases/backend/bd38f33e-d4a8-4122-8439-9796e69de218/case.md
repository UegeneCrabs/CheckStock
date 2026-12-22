---
allureid: bd38f33e-d4a8-4122-8439-9796e69de218
task: codex/ozon-new-product-storage-margin
type: automated
---

# К3, К7 · Нет исходного снимка дня

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/web/routers/test_ozon_storage_history.py#L45)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК проверяется поведение без снимка маржи. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

Первый положительный остаток X был за 40 дней до D. В D заказано 4 шт. FBS, FBO в окне нет. Обе схемы подтверждены за 30 дней. В полном отчёте от 14.12 есть строка X из каталога с нулевыми расходами и без суммы на штуку. Удалить из набора только исходный снимок D. Для D+1 все входы доступны. В D заказов больше нуля, реклама подтверждена.

## Шаги

1. 21.12 запросить `GET /api/unit-economics-1c/ozon?store=A&article=X&period_days=7` и найти D в `product.economics_7d.daily`.
2. Запросить `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7` и сопоставить дату, сумму и признаки с днём таблицы.

## Ожидаемый результат

В `missing` есть `snapshot`. Для D прибыль и процент отсутствуют, `storage_estimated=false`. Не создан снимок на D, сегодняшние затраты не перенесены в прошлое.
