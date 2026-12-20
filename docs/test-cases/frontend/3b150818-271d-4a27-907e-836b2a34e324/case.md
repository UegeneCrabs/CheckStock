---
allureid: 3b150818-271d-4a27-907e-836b2a34e324
task: codex/ozon-unit-economics-table
type: automated
---

# К4. Полностью неизвестные количества

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#интерфейс) · [Автотест](../../../../tests/web/ozon_stock_table.cjs)

## Предусловия

Тестовая сессия с доступом к `/sales/unit-economics-1c/ozon` на основном сайте. Использовать реальные шаблоны, стили и скрипты, локальный ответ `GET /api/unit-economics-1c/ozon` без `article`. Отслеживать сеть и ошибки консоли.

## Данные

Порядок чисел в `stock` — `total`, `fbs`, `fbo`, `fulfillment`, `days`, `inbound`. Сервер для `stock=all` вернул единственный товар U с `stock_paused=false`, (null, null, null, null, null, null), `fulfillment_locations=[]`, `inbound_partial=true`, `inbound_state=unavailable`, неполным покрытием заказов и неизвестным спросом.

## Шаги

1. Открыть страницу и выбрать «Все» в фильтре товаров. Дождаться ответа, содержащего U.
2. Сравнить ячейки единственной строки с шестью ячейками «Итого». Проверить счётчик и состояние списка.

## Ожидаемый результат

Видна одна строка U и «Итого · 1». В обеих строках все шесть значений показаны прочерками. Нет нулей, «≥» и сообщения о пустом списке.
