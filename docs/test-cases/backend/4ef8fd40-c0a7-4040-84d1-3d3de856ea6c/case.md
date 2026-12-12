---
allureid: 4ef8fd40-c0a7-4040-84d1-3d3de856ea6c
task: codex/ozon-history-coverage-zero
type: automated
---

# К1. Незавершённый обход отчёта при заполненных метриках

[План](../../../tasks/codex/ozon-history-coverage-zero/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-history-coverage-zero/test-cases.md) · [Автотест test_incomplete_traversal](../../../../tests/infrastructure/test_ozon_history_repository.py)

## Предусловия

В тестовом кабинете у A один ожидаемый SKU 1. В отчёте присутствуют все пять показателей.

## Данные

За 05.12.2026 сохранено 7 корзин, 100 показов всего, 8 показов карточки, позиция 21 и конверсия 8%. В снимке `traversal_complete=false`.

## Шаги

1. Сохранить строку SKU 1 и признак незавершённого обхода.
2. Прочитать историю A за 14 дней по 12.12.2026.
3. Проверить корзины и качество данных за 05.12.

## Ожидаемый результат

Число `carts=7` видно в ответе. `partial_fields` содержит `funnel`, несмотря на присутствие всех пяти чисел.
