---
allureid: a69c9db9-6ee1-4392-b67a-88a034795eb2
task: codex/ozon-history-coverage-zero
type: automated
---

# К2. Старый снимок только с корзинами

[План](../../../tasks/codex/ozon-history-coverage-zero/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-history-coverage-zero/test-cases.md) · [Автотест test_legacy_carts_only](../../../../tests/infrastructure/test_ozon_history_repository.py)

## Предусловия

В каталоге Ozon у A указан SKU 1. В изолированной БД доступен старый снимок за 05.12.2026.

## Данные

В снимке нет списка `metrics`. Единственная строка A содержит SKU 1 и `carts=2`. Поля показов, позиции и конверсии отсутствуют.

## Шаги

1. Сохранить публикацию старого формата.
2. Получить историю A за 14 дней по 12.12.2026.
3. Проверить все пять полей в точке 05.12.

## Ожидаемый результат

За 05.12 получено `carts=2`. Поля `total_views`, `card_views`, `search_position` и `cart_conversion` равны `null`. Данные отсутствующих метрик не вычисляются из числа корзин.
