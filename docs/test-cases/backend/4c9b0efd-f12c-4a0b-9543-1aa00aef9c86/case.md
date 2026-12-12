---
allureid: 4c9b0efd-f12c-4a0b-9543-1aa00aef9c86
task: codex/ozon-history-coverage-zero
type: automated
---

# К1. Повтор строки SKU в дневном отчёте

[План](../../../tasks/codex/ozon-history-coverage-zero/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-history-coverage-zero/test-cases.md) · [Автотест test_duplicate_sku_counted_once](../../../../tests/infrastructure/test_ozon_history_repository.py)

## Предусловия

Для A подтверждён SKU 1. Обход публикации завершён, в отчёте нет строк других SKU.

## Данные

В отчёте за 05.12.2026 строка A с SKU 1 и 3 корзинами дважды записана с одинаковыми значениями.

## Шаги

1. Подготовить публикацию с двумя экземплярами строки.
2. Запросить историю A за 14 дней по 12.12.2026.
3. Проверить сумму за 05.12 и признаки качества.

## Ожидаемый результат

Сумма корзин равна 3. Дубликат учитывается один раз, `partial_fields` содержит `funnel`.
