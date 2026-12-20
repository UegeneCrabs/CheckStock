---
allureid: 9f179c47-12b9-4a29-a2ed-509e42ef6d71
task: codex/ozon-unit-economics-table
type: automated
---

# С1. Все источники остатка неизвестны

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#сервер) · [Автотест](../../../../tests/web/test_ozon_stock_sources.py)

## Предусловия

Изолировать временную БД и внешние источники. Использовать настоящую сборку полной таблицы без `article`, без вызовов Ozon и подмены `stock`. D — текущий московский день. В тестовой сессии открыт доступ к таблице.

## Данные

Карточка X в A обновлена позже последней успешной синхронизации `stocks`. Нет строк X в `mp_stock` и `ff_stock`. По полному окну D−20…D есть 42 шт. заказов после отмен. Свежая поставка X содержит 7 ещё не принятых единиц.

## Шаги

1. Записать карточку, статусы источников, заказы и поставку. Оставить регистры остатков для X пустыми.
2. Запросить `GET /api/unit-economics-1c/ozon?period_days=7&stock=all`. Сверить флаг приостановки и `stock` пары A/X.

## Ожидаемый результат

HTTP 200. Строка есть, `stock_paused=false`. На этой рабочей строке `total`, `fbs`, `fbo`, `fulfillment`, `days` присутствуют и равны `null`, `fulfillment_locations=[]`. `coverage.complete=true`, `period_days=21`, `orders_21d=42`, `average_daily_orders=2`, `inbound=7`, `inbound_partial=false`.
