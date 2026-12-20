---
allureid: 1565aa54-1f45-485e-abb9-77d0d5c865de
task: codex/ozon-unit-economics-table
type: automated
---

# К2. Неизвестный остаток при известном спросе

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#интерфейс) · [Автотест](../../../../tests/web/ozon_stock_table.cjs)

## Предусловия

Тестовая сессия с доступом к `/sales/unit-economics-1c/ozon` на основном сайте. Использовать реальные шаблоны, стили и скрипты, локальный ответ `GET /api/unit-economics-1c/ozon` без `article`. Отслеживать сеть и ошибки консоли.

## Данные

Порядок чисел в `stock` — `total`, `fbs`, `fbo`, `fulfillment`, `days`, `inbound`. Для ответа `stock=all` у X `stock_paused=false`, передано (null, null, null, null, null, 7), `fulfillment_locations=[]`, покрытие 21/21, `orders_21d=42`, `average_daily_orders=2`. Полные поставки имеют `inbound_partial=false`, `inbound_state=awaiting_acceptance`.

## Шаги

1. Открыть страницу и выбрать «Все» в фильтре товаров. Дождаться полного ответа для `stock=all`.
2. Найти X, проверить все ячейки группы и подсказку поступлений.

## Ожидаемый результат

В строке пять отдельных прочерков и число 7 в последней колонке. Спрос известен, но оценка дней и общий остаток отсутствуют. Нет ложного нуля или оценки 3,5 дня по поставке.
