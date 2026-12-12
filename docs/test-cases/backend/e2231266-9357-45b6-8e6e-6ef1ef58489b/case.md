---
allureid: e2231266-9357-45b6-8e6e-6ef1ef58489b
task: codex/ozon-history-coverage-zero
type: automated
---

# К1. В отчёте отсутствует второй подтверждённый SKU

[План](../../../tasks/codex/ozon-history-coverage-zero/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-history-coverage-zero/test-cases.md) · [Автотест test_missing_expected_sku](../../../../tests/infrastructure/test_ozon_history_repository.py)

## Предусловия

В каталоге Ozon у артикула A указан SKU 1. В этом же кабинете есть отправление с `ordered_at=2026-12-05T12:00:00+03:00`. В его `raw_json.products` один товар содержит `sku=2` и `offer_id=A`. Дата по UTC совпадает с днём отчёта.

## Данные

Обход за 05.12 завершён. В дневном отчёте присутствует только SKU 1 артикула A с 4 корзинами и 0 показов карточки.

## Шаги

1. Сохранить каталог и отправление в тестовой БД.
2. Опубликовать дневной отчёт без SKU 2.
3. Получить историю A за 14 дней по 12.12.2026 и проверить дату 05.12.

## Ожидаемый результат

В точке `carts=4`, в `partial_fields` есть `funnel`. Поле `card_views` равно `null`, поскольку ноль по SKU 1 не подтверждает нулевую сумму по обоим SKU.
