---
allureid: 25346388-d8ec-4158-9532-270f9cc43fee
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К3 · Неизвестны заказы

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Пропуски и качество расчёта»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#пропуски-и-качество-расчёта)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

За D нет фактов, подтверждения и допуска заказов. Есть U. Убрать D из `confirmed_days` и `eligible_days`, оставить снимок расходов и известный выкуп.

## Шаги

1. Прочитать A за D без сохранённого результата.
2. Сопоставить диагностику маржи при наличии и отсутствии U.

## Ожидаемый результат

`orders` и `expected_buyouts` равны `null`, `missing` содержит `orders_count`. Дневной расход известен, но нет базы для расчёта рекламы на единицу, прибыли и ROI. Нет ложного убытка −2 952,88 ₽ или причины `advertising_partial`.

[Автотест](../../../../tests/economics/test_ozon_margin.py) · `25346388-d8ec-4158-9532-270f9cc43fee`
