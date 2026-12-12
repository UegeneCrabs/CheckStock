---
allureid: 2ccd5852-f315-4a0a-9ffe-91d9fda916b6
task: codex/ozon-history-coverage-zero
type: automated
---

# К2. Исходные позиции и конверсии разных SKU

[План](../../../tasks/codex/ozon-history-coverage-zero/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-history-coverage-zero/test-cases.md) · [Автотест test_differing_sku_metrics](../../../../tests/infrastructure/test_ozon_history_repository.py)

## Предусловия

За 05.12.2026 в одном кабинете подтверждены оба SKU артикула A. Обход отчёта завершён.

## Данные

У SKU 1 позиция 12, конверсия 8%, 3 корзины, 10 показов всего и 5 показов карточки. У SKU 2 позиция 19, конверсия 10%, 4 корзины, 20 показов всего и 6 показов карточки.

## Шаги

1. Сохранить обе строки в тестовой публикации за 05.12.
2. Получить историю A за 14 дней по 12.12.2026.
3. Проверить поля дня 05.12 и объекты списка `funnel_skus` в JSON.

## Ожидаемый результат

Общие `search_position` и `cart_conversion` равны `null`. В `funnel_skus` ровно две записи с полями `sku`, `search_position`, `cart_conversion`. Для `"1"` возвращены 12 и 8, для `"2"` возвращены 19 и 10. Суммы `carts=7`, `total_views=30`, `card_views=11`. В `partial_fields` отсутствует `funnel`.
