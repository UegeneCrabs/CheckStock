---
allureid: 2b1fce0d-9237-4c93-98e7-8c037d611058
task: codex/ozon-history-coverage-zero
type: automated
---

# К2. Полный набор значений без списка метрик

[План](../../../tasks/codex/ozon-history-coverage-zero/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-history-coverage-zero/test-cases.md) · [Автотест test_extended_values_without_metrics_metadata](../../../../tests/infrastructure/test_ozon_history_repository.py)

## Предусловия

За 05.12.2026 в тестовом кабинете сохранён завершённый отчёт без ключа `metrics`. У A есть единственная подтверждённая строка SKU 1.

## Данные

В строке 0 корзин, 100 показов всего, 8 показов карточки, позиция 21 и конверсия 0%. Общий `mapping_complete=false`.

## Шаги

1. Записать в тестовой БД отчёт без списка названий метрик.
2. Прочитать историю A за 14 дней по 12.12.2026.
3. Сверить числовые поля и признаки качества точки 05.12.

## Ожидаемый результат

Возвращены `carts=0`, `total_views=100`, `card_views=8`, `search_position=21`, `cart_conversion=0`. В `partial_fields` отсутствует `funnel`.
