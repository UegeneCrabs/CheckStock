---
allureid: bc70c3b3-49b4-4476-a304-c75c7bd96f20
task: codex/ozon-unit-economics-table
type: automated
---

# К4. Нулевой знаменатель

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#интерфейс) · [Автотест](../../../../tests/web/ozon_stock_table.cjs)

## Предусловия

Тестовая сессия с доступом к `/sales/unit-economics-1c/ozon` на основном сайте. Использовать реальные шаблоны, стили и скрипты, локальный ответ `GET /api/unit-economics-1c/ozon` без `article`. Отслеживать сеть и ошибки консоли.

## Данные

Порядок чисел в `stock` — `total`, `fbs`, `fbo`, `fulfillment`, `days`, `inbound`. Единственный рабочий X имеет (3, 0, 0, 3, 0, 0), `coverage.complete=true`, `period_days=21`, `orders_21d=0`, `average_daily_orders=0`. Полные поставки имеют `inbound_partial=false`, `inbound_state=awaiting_acceptance`.

## Шаги

1. Открыть страницу и дождаться строк. Закрыть автоматически открывшуюся карточку, если она видна. Прокрутить таблицу до группы «Остатки».
2. Прочитать соседние ячейки «Хватит, дней» в строке X и в «Итого · 1». Проверить также все количества.

## Ожидаемый результат

У X «3 · 0 · 0 · 3 · 0 · 0», в итоге «3 · 0 · 0 · 3 · — · 0». Для отношения 3 к нулевой сумме спроса показан только прочерк. Количества с подтверждённым нулём сохранены.
