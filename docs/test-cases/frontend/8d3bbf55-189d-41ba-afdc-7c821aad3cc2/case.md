---
allureid: 8d3bbf55-189d-41ba-afdc-7c821aad3cc2
task: codex/ozon-unit-economics-table
type: automated
---

# К2, К6. Приостановленный товар

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#интерфейс) · [Автотест](../../../../tests/web/ozon_stock_table.cjs)

## Предусловия

Тестовая сессия с доступом к `/sales/unit-economics-1c/ozon` на основном сайте. Использовать реальные шаблоны, стили и скрипты, локальный ответ `GET /api/unit-economics-1c/ozon` без `article`. Отслеживать сеть и ошибки консоли.

## Данные

Порядок чисел в `stock` — `total`, `fbs`, `fbo`, `fulfillment`, `days`, `inbound`. В ответах `out_of_stock` и `all` есть товар Z с `stock_paused=true`, полями (0, 0, 0, 0, null, null), `period_days=21`, `orders_21d=null`, `average_daily_orders=null`, `coverage=null`, `inbound_partial=true`, `inbound_state=unavailable`. В `all` дополнительно есть работающий X с 21 шт.

## Шаги

1. Открыть страницу, выбрать «Без остатков» и дождаться ответа. Проверить строку Z и подсказки.
2. Переключиться на «Все». Сверить Z рядом с X. Вернуться к «С остатками», для которого сервер возвращает только X.

## Ожидаемый результат

В двух режимах, где Z присутствует, его строка показана один раз и содержит «0 · 0 · 0 · 0 · — · —». В подсказках нет вымышленных заказов, числа в пути или префикса «≥» для прочерка. В режиме «С остатками» Z отсутствует, группа X сохранена.
