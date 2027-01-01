---
allureid: 274325ea-2d2f-445e-8d39-94faa611e27b
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К4 · Выгрузка XLSX

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Отчёты и выборка»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#отчёты-и-выборка)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

Из подробного отчёта S за D с размером страницы 1 запросить XLSX.

## Шаги

1. Получить `GET /sales/unit-economics-1c/ozon/reports/unit-profit.xlsx` с `daily_details=true&page=2&page_size=1`, S и D…D.
2. Открыть оба листа. Сверить заголовки с контролем без U, проверить числовые ячейки и диагностику для A и B.

## Ожидаемый результат

HTTP 200. На листе «Юниточная прибыль Ozon» сразу под заголовком один итог 10 000 ₽, ROI 200%, «Полный расчёт» истинен, даты пропусков пусты. Обе товарные строки присутствуют. На «Расчёт по дням Ozon» по одной записи на товар. A имеет прибыль 4 547,12 ₽ и рекламу 2 952,88 ₽, B — 5 452,88 ₽ и 0 ₽. Нет нового столбца, строки U или кода неполноты в днях.

[Автотест](../../../../tests/web/test_ozon_margin_api.py) · `274325ea-2d2f-445e-8d39-94faa611e27b`
