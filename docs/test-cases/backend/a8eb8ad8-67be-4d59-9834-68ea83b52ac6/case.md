---
allureid: a8eb8ad8-67be-4d59-9834-68ea83b52ac6
task: codex/ozon-history-coverage-zero
type: automated
---

# К2. Два SKU с одинаковыми позицией и конверсией

[План](../../../tasks/codex/ozon-history-coverage-zero/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-history-coverage-zero/test-cases.md) · [Автотест test_equal_sku_metrics](../../../../tests/infrastructure/test_ozon_history_repository.py)

## Предусловия

SKU 1 и SKU 2 однозначно связаны с A в одном кабинете за 05.12.2026. В завершённом отчёте на каждый приходится одна строка.

## Данные

SKU 1 имеет 3 корзины, 10 показов всего и 5 показов карточки. SKU 2 имеет 4 корзины, 20 показов всего и 6 показов карточки. У обоих позиция 12 и конверсия 8%.

## Шаги

1. Сохранить связи SKU и публикацию за 05.12.
2. Получить историю A за 14 дней по 12.12.2026.
3. Проверить итоговые счётчики, позицию, конверсию и детализацию за 05.12.

## Ожидаемый результат

В ответе `carts=7`, `total_views=30`, `card_views=11`, `search_position=12`, `cart_conversion=8`. Список `funnel_skus` пуст, в `partial_fields` отсутствует `funnel`.
