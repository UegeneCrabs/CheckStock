---
allureid: 0c11ef7d-e9ef-43dc-a0c0-e2cf038d7617
task: codex/ozon-unit-economics-table
type: automated
---

# С1. Нули Ozon у работающего товара

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#сервер) · [Автотест](../../../../tests/web/test_ozon_stock_sources.py)

## Предусловия

Изолировать временную БД и внешние источники. Использовать настоящую сборку полной таблицы без `article`, без вызовов Ozon и подмены `stock`. D — текущий московский день. В тестовой сессии открыт доступ к таблице.

## Данные

У X в A успешная проверка `stocks` завершена точно в момент обновления карточки. По FBS, rFBS и FBO записей нет. На одном складе ФФ есть 3 шт. За D−20…D подтверждены обе схемы заказов, после отмен заказано 42 шт. По свежему снимку в пути 7 шт.

## Шаги

1. Сохранить одинаковые метки времени каталога и проверки `stocks` с одной временной зоной. Записать остаток ФФ, заказы и поставку.
2. Выполнить `GET /api/unit-economics-1c/ozon?period_days=7&stock=in_stock`. Проверить включение X в выборку и его числовые поля.

## Ожидаемый результат

HTTP 200. У X `stock_paused=false`. Поля `total`, `fbs`, `fbo`, `fulfillment`, `days`, `inbound` равны `(3, 0, 0, 3, 1.5, 7)`. Оба нуля переданы числами. В `fulfillment_locations` один склад с 3 шт., `average_daily_orders=2`.
