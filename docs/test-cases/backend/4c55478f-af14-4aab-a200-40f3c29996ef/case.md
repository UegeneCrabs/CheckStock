---
allureid: 4c55478f-af14-4aab-a200-40f3c29996ef
task: codex/ozon-new-product-storage-margin
type: automated
---

# К4, К3 · Неизвестная реклама при нуле выкупов

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L773)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

Обе схемы закрыты пустыми за D. Нет полной обязательной рекламы CPO, CPC известна. Сохранённых итогов нет.

## Шаги

1. 21.12 запросить `GET /api/unit-economics-1c/ozon?store=A&article=X&period_days=7` и найти D в `product.economics_7d.daily`.
2. Запросить `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7` и сопоставить дату, сумму и признаки с днём таблицы.

## Ожидаемый результат

`expected_buyouts=0`, в `missing` есть `advertising_spend`. `profit`, `margin_rub` и `margin_percent` пусты. Нет пометки оценки хранения или ложного нуля.
