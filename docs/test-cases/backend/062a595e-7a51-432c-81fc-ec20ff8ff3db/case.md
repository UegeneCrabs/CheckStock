---
allureid: 062a595e-7a51-432c-81fc-ec20ff8ff3db
task: codex/ozon-new-product-storage-margin
type: automated
---

# К8, К9, К6 · Ручное хранение вместо средней

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L1137)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

У новинки X нет собственной суммы. В D заказано 4 шт. FBO. В отчёте от 14.12 по X нет заказов и расходов, по магазину 30,868 ₽ на 2,5 ожидаемого выкупа. Возраст на D равен 7 дням. Дневные параметры и покрытие полные. В дневном снимке логистика 100 ₽ с `logistics_estimated`. В журнале поправка к хранению −5 ₽.

## Шаги

1. 21.12 запросить `GET /api/unit-economics-1c/ozon?store=A&article=X&period_days=7` и найти D в `product.economics_7d.daily`.
2. Запросить `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7` и сопоставить дату, сумму и признаки с днём таблицы.
3. Сопоставить со вторым набором без поправки при тех же входах.

## Ожидаемый результат

С поправкой прибыль 670 ₽ и 33,5%, в `issues` нет `storage_estimated`. В истории `storage_estimated=false`, `logistics_estimated=true`. Без поправки возвращаются средняя 12,35 ₽, прибыль 635,30 ₽ и 31,77%, обе пометки присутствуют независимо.
