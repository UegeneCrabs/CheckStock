---
allureid: 6a5ab2f6-7f62-419e-a7eb-7a542e08bae6
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К3 · Нет снимка all_products

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Пропуски и качество расчёта»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#пропуски-и-качество-расчёта)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

Нет принятой версии `all_products`. По другим видам известно 1 952,88 ₽ и есть U в `cpc`. Удалить только снимок указанного источника и его факты из проверочных данных. По другим источникам оставить суммы A и разместить U один раз.

## Шаги

1. Прочитать сводку A по доступным видам и рассчитать D напрямую и с `defaults`.
2. Проверить `daily` и покрытия экономики за D…D без сохранённого резервного итога.

## Ожидаемый результат

Известные 1 952,88 ₽ остаются в рекламной сводке, полнота ложна. В расчёте дня `advertising_spend`, `inputs.advertising_amount`, маржа, прибыль и ROI равны `null`. В `missing` есть `advertising_spend` и `advertising_amount`, в `issues` есть `advertising_partial`. Полнота ложна, D в `missing_dates` обоих покрытий, сумма периода отсутствует.

[Автотест](../../../../tests/economics/test_ozon_margin.py) · `6a5ab2f6-7f62-419e-a7eb-7a542e08bae6`
