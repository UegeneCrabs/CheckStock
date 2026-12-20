---
allureid: 3521f041-42ff-4d57-9fd0-c4cafa69d51d
task: codex/ozon-unit-economics-table
type: automated
---

# С1. Нет свежего снимка поставок

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#сервер) · [Автотест](../../../../tests/web/test_ozon_stock_sources.py)

## Предусловия

Изолировать временную БД и внешние источники. Использовать настоящую сборку полной таблицы без `article`, без вызовов Ozon и подмены `stock`. D — текущий московский день. В тестовой сессии открыт доступ к таблице.

## Данные

У X в A FBS 8, FBO 10, ФФ 3 и 42 шт. заказов за полностью подтверждённые 21 сутки. Снимок активной поставки с известным составом и 7 непринятыми единицами имеет статус `ok`, пустую ошибку и `last_success` на секунду старше предела свежести `INBOUND_SCHEDULE.stale_after_seconds`.

## Шаги

1. Подготовить просроченный снимок до первого чтения выборки, исключить обновление внешними заданиями.
2. Выполнить `GET /api/unit-economics-1c/ozon?period_days=7&stock=in_stock`. Проверить значения X и признаки доступности поставок в таблице.

## Ожидаемый результат

HTTP 200. `inbound=null`, `inbound_partial=true`, `inbound_state=unavailable`. Прежние 7 шт. не выданы как известная часть. `total=21`, `fbs=8`, `fbo=10`, `fulfillment=3`, `days=10.5`. Покрытие заказов полное.
