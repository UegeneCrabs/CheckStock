---
allureid: 515017e7-f388-4a6a-b5b4-07301ccb4377
task: codex/ozon-unit-economics-table
type: automated
---

# С7. Полная отмена при открытом дне

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md#заказы-за-сегодня) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#заказы-за-сегодня) · [Автотест](../../../../tests/web/test_ozon_stock_today.py)

## Предусловия

Изолированная база SQLite или PostgreSQL. Включены публикации Ozon и gzip. Доступны тестовые магазины A и при необходимости B. Базовый путь API — /api/unit-economics-1c/ozon.

## Данные

Для X оформлено 8 шт. сегодня и отменены все 8. День D определяется по Москве. Цена единицы 100 ₽.

## Шаги

1. Подготовить указанные строки заказов и состояния дня в БД.
2. Прочитать строку товара в полном отчёте. Сверить оборот и количество для маржи.

## Ожидаемый результат

HTTP 200. Проверять поле `products[].current_economics.net_orders_count`. Осталось 0 шт., оборот 0 ₽, для маржи остаётся 8.
