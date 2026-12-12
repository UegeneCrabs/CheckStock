---
allureid: 23a7672d-8000-4b70-9fa2-d5a510f4c7b3
task: codex/ozon-history-coverage-zero
type: automated
---

# К2. У товара нет строки на выбранную дату

[План](../../../tasks/codex/ozon-history-coverage-zero/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-history-coverage-zero/test-cases.md) · [Автотест test_no_article_row_for_day](../../../../tests/infrastructure/test_ozon_history_repository.py)

## Предусловия

Оба дневных отчёта кабинета завершены. Товары A и B есть в каталоге и относятся к разным SKU.

## Данные

За 04.12.2026 у A было 8 корзин. В публикации за 05.12.2026 есть только B с 14 корзинами.

## Шаги

1. Записать в тестовой БД оба дневных отчёта.
2. Получить историю A за 14 дней по 12.12.2026.
3. Сопоставить последовательные точки 04.12 и 05.12.

## Ожидаемый результат

За 04.12 `carts=8`. За 05.12 все пять полей `carts`, `total_views`, `card_views`, `search_position`, `cart_conversion` равны `null`. Значения B и предыдущего дня не подставляются.
