---
allureid: d96bfd04-1c3e-49e5-88d0-2b2d8fe31feb
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К1, К2, К4, К5 · FastAPI · прибыль и итог

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Интерфейс Ozon»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#интерфейс-ozon)

## Предусловия

Войти в тестовую учётную запись с доступом к S. Использовать [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) и соответствующие ответы Ozon.

## Входные данные

Шаблонная таблица `ui=legacy`, полный `GET /api/unit-economics-1c/ozon` за D. У A и B есть данные за T, привязка рекламы частичная. Имена товаров и артикулы допускают однозначный поиск B. За T повторить входы D в открытой версии. Показывать колонки текущей экономики, экономики периода и рекламы.

## Шаги

1. Открыть `/sales/unit-economics-1c/ozon?ui=legacy&date_from=2026-12-29&date_to=2026-12-29`. Дождаться успешного полного `GET /api/unit-economics-1c/ozon` за выбранные даты. Выбрать магазин S.
2. В `products` найти A и B. Сверить текущие значения, покрытие периода и рекламную сводку с ячейками товаров и итогами.
3. Оставить поиском только B, проверить итог, затем очистить поиск.

## Ожидаемый результат

HTTP 200. За T у обоих товаров `current_economics.complete=true` и `daily_complete=true`. За D у `economics_7d.margin_coverage` и `roi_coverage` один полный день, списки пропущенных и частичных дат пусты. У A `advertising.spend_summary.complete=false`. За T видны маржи на штуку 1 515,71 и 2 726,44 ₽, ROI 151,57% и 272,64%. За D видны 4 547,12 и 5 452,88 ₽. В итогах 10 000 ₽ и 200%, при отборе B — 5 452,88 ₽ и 272,64%, после сброса снова 10 000 ₽. У маржи и ROI нет звёздочки или предупреждения «Расчёт неполный». Дополнительного вычета и строки нет. В столбце затрат A сохраняется звёздочка у 2 952,88 ₽.

[Автотест](../../../../tests/web/ozon_margin.cjs) · `d96bfd04-1c3e-49e5-88d0-2b2d8fe31feb`
