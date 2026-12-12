---
allureid: 9ae8779b-502d-49ac-bc86-d58092a4a39d
task: codex/ozon-history-coverage-zero
type: automated
---

# К2. Подтверждённые нули при неизвестной позиции

[План](../../../tasks/codex/ozon-history-coverage-zero/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-history-coverage-zero/test-cases.md) · [Автотест test_confirmed_zero_counters](../../../../tests/infrastructure/test_ozon_history_repository.py)

## Предусловия

У A одна подтверждённая строка по SKU 1 в завершённом отчёте. Общий `mapping_complete=false`.

## Данные

За 05.12.2026 в отчёте явно указаны нулевые корзины, показы всего, показы карточки и конверсия. Позиция отсутствует.

## Шаги

1. Подготовить в тестовой БД каталог и дневной отчёт.
2. Запросить историю A за 14 дней по 12.12.2026.
3. Сверить числовые поля и значение отсутствующей позиции за 05.12.

## Ожидаемый результат

В ответе `carts=0`, `total_views=0`, `card_views=0`, `cart_conversion=0`, `search_position=null`. В `partial_fields` отсутствует `funnel`, детализация `funnel_skus` пуста.
