---
allureid: b6de5744-51cd-4811-8763-93aedfb61817
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К3 · Нет снимка selected

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Пропуски и качество расчёта»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#пропуски-и-качество-расчёта)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

Нет принятой версии `selected`. По другим видам известно 2 200 ₽ и есть U в `cpc`. Удалить только снимок указанного источника и его факты из проверочных данных. Нет сразу `cpo_selected` и `cpo_combo`. По другим источникам оставить суммы A и разместить U один раз.

## Шаги

1. Прочитать сводку A по доступным видам и рассчитать D напрямую и с `defaults`.
2. Проверить `daily` и покрытия экономики за D…D без сохранённого резервного итога.

## Ожидаемый результат

Известные 2 200 ₽ остаются в рекламной сводке, полнота ложна. В расчёте дня `advertising_spend`, `inputs.advertising_amount`, маржа, прибыль и ROI равны `null`. В `missing` есть `advertising_spend` и `advertising_amount`, в `issues` есть `advertising_partial`. Полнота ложна, D в `missing_dates` обоих покрытий, сумма периода отсутствует.

[Автотест](../../../../tests/economics/test_ozon_margin.py) · `b6de5744-51cd-4811-8763-93aedfb61817`
