---
allureid: 65acc7da-4117-444f-a74a-817e99530fd7
task: codex/ozon-unit-economics-table
type: automated
---

# К2, К3. Нулевой спрос

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#интерфейс) · [Автотест](../../../../tests/web/ozon_stock_table.cjs)

## Предусловия

Тестовая сессия с доступом к `/sales/unit-economics-1c/ozon` на основном сайте. Использовать реальные шаблоны, стили и скрипты, локальный ответ `GET /api/unit-economics-1c/ozon` без `article`. Отслеживать сеть и ошибки консоли.

## Данные

Порядок чисел в `stock` — `total`, `fbs`, `fbo`, `fulfillment`, `days`, `inbound`. Товар X не приостановлен. В `stock` передано (3, 0, 0, 3, 0, 0), `period_days=21`, `coverage.complete=true`, покрыт 21 день из 21, `orders_21d=0`, `average_daily_orders=0`. Снимок поставок полный. Полные поставки имеют `inbound_partial=false`, `inbound_state=awaiting_acceptance`.

## Шаги

1. Открыть страницу и дождаться строк. Закрыть автоматически открывшуюся карточку, если она видна. Прокрутить таблицу до группы «Остатки».
2. Сверить числовые ячейки. Навести указатель на «Хватит, дней» и на количество в пути.

## Ожидаемый результат

В строке «3 · 0 · 0 · 3 · 0 · 0». Для срока указан подтверждённый нулевой спрос за 21 день, без сообщения о пропущенных датах. Количество в пути равно 0 без префикса «≥».
