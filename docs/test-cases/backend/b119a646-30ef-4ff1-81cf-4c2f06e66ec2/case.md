---
allureid: b119a646-30ef-4ff1-81cf-4c2f06e66ec2
task: codex/ozon-unit-economics-table
type: automated
---

# С7. Факт заказов при нулевом остатке

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md#исправления-по-пяти-замечаниям-ревью) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#исправления-после-ревью) · [Автотест](../../../../tests/web/test_ozon_stock_today.py)

## Предусловия

Изолированные SQLite и PostgreSQL. Тестовая сессия с доступом к магазинам. Путь /api/unit-economics-1c/ozon, день определяется по Москве. Доступны журнал загрузок и кеш публикаций.

## Данные

A/X виден благодаря недавнему заказу. FBO, FBS и ФФ по нулям. Сегодня 8 шт., 3 отмены.

## Шаги

1. Запросить полную таблицу, /metrics и /products с фильтрами all и out_of_stock.
2. Сверить флаг паузы и текущую экономику. Проверить отбор in_stock и полную отмену.

## Ожидаемый результат

В каждой видимой строке stock_paused=true и 5 шт. База маржи и оборот пусты, в in_stock строки нет. При полной отмене 0. Проверять поле `current_economics.net_orders_count` в ответах HTTP 200.
