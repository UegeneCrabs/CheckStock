---
allureid: a57f3ff5-c89b-47e2-b307-4e752e59b27a
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К1, К2, К4 · Показатели таблицы

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Экономика и история»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#экономика-и-история)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

GET E/metrics за D с актуальными данными T. В каждом дне есть U. Для T повторить входы дня D с текущими ценами, известными расходами, заказами и принятыми открытыми отчётами `finalized=false`. На каждую дату приходится по одному U. У B нет своих расходов.

## Шаги

1. Запросить `GET /api/unit-economics-1c/ozon/metrics?store=S&date_from=D&date_to=D`. Сопоставить строки по магазину и артикулу.
2. Проверить `current_economics` отдельно от `economics_7d`, затем сопоставить форму JSON с контрольным ответом без U.

## Ожидаемый результат

HTTP 200. Сегодня A имеет маржу 1 515,71 ₽ на штуку, расход 2 952,88 ₽, прибыль 4 547,12 ₽, B соответственно 2 726,44 ₽, 0 ₽ и 5 452,88 ₽. У обоих `complete=true` и `daily_complete=true` за T. За D в `margin` суммы прибыли 4 547,12 и 5 452,88 ₽. ROI A и B равен 151,57% и 272,64% соответственно. Оба покрытия полны за один день. `period_issues`, `missing_dates` и `partial_dates` пусты. У `economics_7d` нет поля `complete` и массива `daily`. Нет `advertising_unallocated`. Внутренний признак пригодности рекламы в JSON не попадает.

[Автотест](../../../../tests/web/test_ozon_margin_api.py) · `a57f3ff5-c89b-47e2-b307-4e752e59b27a`
