---
allureid: 600a9200-7b65-4504-b20a-5db3856f4269
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К3, К4 · Ошибка после успешной версии

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Пропуски и качество расчёта»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#пропуски-и-качество-расчёта)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

После принятого CPC с U более поздняя ошибка обновления. Для D есть последняя успешная версия, затем `error` с более поздним `attempted_at`. Не заменять снимок пустым.

## Шаги

1. Перечитать A после ошибки по ранее принятой версии.
2. Сверить итог D…D, историю и ДРР за тот же день.

## Ожидаемый результат

Расход 2 952,88 ₽ принят для маржи, ROI 151,57%, прибыль 4 547,12 ₽. В `issues` есть `advertising_partial`, рекламного пропуска в `missing` нет. У обоих покрытий `complete=false`, D в `partial_dates`, вне `missing_dates`. В истории `margin` в `stale_fields`. Для ДРР устаревшая дата исключена.

[Автотест](../../../../tests/economics/test_ozon_margin.py) · `600a9200-7b65-4504-b20a-5db3856f4269`
