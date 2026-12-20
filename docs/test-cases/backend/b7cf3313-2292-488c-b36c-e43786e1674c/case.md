---
allureid: b7cf3313-2292-488c-b36c-e43786e1674c
task: codex/ozon-unit-economics-table
type: automated
---

# С1. Приостановка и отбор

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#сервер) · [Автотест](../../../../tests/web/test_ozon_stock_sources.py)

## Предусловия

Изолировать временную БД и внешние источники. Использовать настоящую сборку полной таблицы без `article`, без вызовов Ozon и подмены `stock`. D — текущий московский день. В тестовой сессии открыт доступ к таблице.

## Данные

У X магазина A успешная синхронизация `stocks` завершена в момент обновления карточки. Нет строк ненулевых FBO, FBS, rFBS и ФФ. Есть заказ за D−1, чтобы X не был исключён как неактивный. По свежей поставке ожидается 7 шт.

## Шаги

1. Сохранить карточку, подтверждения остатков, заказ и поставку.
2. Запросить `GET /api/unit-economics-1c/ozon?period_days=7&stock=all`, затем заменить `stock` последовательно на `out_of_stock`, `working` и `in_stock`.
3. Найти X во всех четырёх списках и проверить полный блок `stock` в возвращённых строках.

## Ожидаемый результат

Все ответы HTTP 200. В `all` и `out_of_stock` X присутствует по одному разу, `stock_paused=true`. В `stock` поля `total`, `fbs`, `fbo`, `fulfillment`, `days`, `inbound` равны `(0, 0, 0, 0, null, null)`, `fulfillment_locations=[]`, `period_days=21`, `orders_21d`, `average_daily_orders` и `coverage` равны `null`, `inbound_partial=true`, `inbound_state=unavailable`. В `working` и `in_stock` X отсутствует.
