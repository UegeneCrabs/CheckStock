---
allureid: abdbe46c-ad92-4257-9026-21ddb3f27b9b
task: codex/ozon-history-coverage-zero
type: automated
---

# К1. Семь показателей артикула 824852970 за 5 декабря

[План](../../../tasks/codex/ozon-history-coverage-zero/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-history-coverage-zero/test-cases.md) · [Автотест test_complete_article_history](../../../../tests/infrastructure/test_ozon_history_repository.py)

## Предусловия

У артикула `824852970` кабинета `rockkiddo` одна подтверждённая строка SKU. Обход отчёта за 05.12.2026 UTC завершён, общий `mapping_complete=false`.

## Данные

На 05.12 в тестовых отправлениях приходится 101 заказанная штука после отмен и 68 проданных. Дневной отчёт содержит 308 корзин, 24 054 показа всего, 1 883 показа карточки, позицию 38,283909 и конверсию 21,44%.

## Шаги

1. Записать в изолированную БД товар, отправления и дневной отчёт.
2. Получить историю `rockkiddo` по артикулу `824852970` за 14 дней по 12.12.2026 включительно.
3. Проверить окно истории и данные точки за 05.12.2026.

## Ожидаемый результат

В ответе 21 дата, включая неделю сравнения. За 05.12 значения `orders_count=101`, `sales_units=68`, `carts=308`, `total_views=24054`, `card_views=1883`, `search_position=38.283909`, `cart_conversion=21.44`. В `partial_fields` отсутствует `funnel`.
