---
allureid: 611b1a37-83f2-47d7-b25e-f9c5764a2715
task: codex/ozon-unit-economics-table
type: automated
---

# С1. Нет заказов при полном покрытии

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#сервер) · [Автотест](../../../../tests/web/test_ozon_stock_sources.py)

## Предусловия

Изолировать временную БД и внешние источники. Использовать настоящую сборку полной таблицы без `article`, без вызовов Ozon и подмены `stock`. D — текущий московский день. В тестовой сессии открыт доступ к таблице.

## Данные

У X в A FBS 8, FBO 10, ФФ 3. За все 21 сутки по D включительно проверки FBO и FBS успешны, закрытые дни финализированы. Единственные 3 заказанные единицы отменены полностью. Свежий успешный снимок поставок пуст.

## Шаги

1. Сохранить полный набор подтверждений с отменой и пустой снимок поставок.
2. Выполнить `GET /api/unit-economics-1c/ozon?period_days=7&stock=in_stock`. Сверить числовые поля и признаки полноты у X.

## Ожидаемый результат

HTTP 200. `stock.total=21`, `coverage.complete=true`, покрыт 21 день из 21, пропусков нет. `orders_21d=0`, `average_daily_orders=0`, `days=0`, `inbound=0`, `inbound_partial=false`, `inbound_state=awaiting_acceptance`. Все четыре нуля переданы числами.
