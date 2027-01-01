---
allureid: 4b678289-a1df-4c8c-acd2-363e170ba266
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К3, К4 · FastAPI · настоящий пропуск

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Интерфейс Ozon»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#интерфейс-ozon)

## Предусловия

Войти в тестовую учётную запись с доступом к S. Использовать [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) и соответствующие ответы Ozon.

## Входные данные

Шаблонная таблица `ui=legacy`, полный `GET /api/unit-economics-1c/ozon` за D−1…D. На D нет `all_products`, U есть в обе даты. Для обеих дат повторить входы A. Сохранённой резервной прибыли нет. Во втором ответе восстановить обязательный отчёт с расходом A 1 000 ₽ за D, оставив U без привязки.

## Шаги

1. Открыть `/sales/unit-economics-1c/ozon?ui=legacy&date_from=2026-12-28&date_to=2026-12-29`. Дождаться HTTP 200 от полного `GET /api/unit-economics-1c/ozon`. В `products` найти A магазина S.
2. Сверить `economics_7d.margin_coverage`, `roi_coverage` и `daily` в ответе с числами в ячейках маржи и ROI периода. Проверить те же поля и ячейки после обновления с восстановленным отчётом за D.

## Ожидаемый результат

До восстановления оба покрытия содержат `complete=false`, `days=1`, `expected_days=2`, только D в `missing_dates`, `partial_dates` пуст. В `daily` за D прибыль отсутствует, в `missing` есть `advertising_spend`. В строке A отображаются 4 547,12 ₽ и 151,57% за доступный день. У этих двух ячеек нет отдельной звёздочки или подсказки о неполноте периода. После восстановления в обоих покрытиях `complete=true`, учтены два дня, пропущенных и частичных дат нет. В тех же ячейках 9 094,24 ₽ и 151,57%. Реклама остаётся частичной из-за U.

[Автотест](../../../../tests/web/ozon_margin.cjs) · `4b678289-a1df-4c8c-acd2-363e170ba266`
