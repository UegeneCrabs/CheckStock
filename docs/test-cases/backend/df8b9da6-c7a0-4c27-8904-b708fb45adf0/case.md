---
allureid: df8b9da6-c7a0-4c27-8904-b708fb45adf0
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К1, К2, К4 · Полная экономика

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Экономика и история»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#экономика-и-история)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

GET E за D с актуальными данными T. В каждом дне есть U. Для T повторить входы дня D с текущими ценами, известными расходами, заказами и принятыми открытыми отчётами `finalized=false`. На каждую дату приходится по одному U. У B нет своих расходов.

## Шаги

1. Запросить `GET /api/unit-economics-1c/ozon?store=S&date_from=D&date_to=D`. Сопоставить строки по магазину и артикулу.
2. Проверить `current_economics` отдельно от `economics_7d`, затем сопоставить форму JSON с контрольным ответом без U.

## Ожидаемый результат

HTTP 200. Сегодня A имеет маржу 1 515,71 ₽ на штуку, расход 2 952,88 ₽, прибыль 4 547,12 ₽, B соответственно 2 726,44 ₽, 0 ₽ и 5 452,88 ₽. У обоих `complete=true` и `daily_complete=true` за T. За D в `margin` суммы прибыли 4 547,12 и 5 452,88 ₽. ROI A и B равен 151,57% и 272,64% соответственно. Оба покрытия полны за один день. У `calculation` за T и `economics_7d.daily` за D нет ошибочных `issues` и `missing`. У обоих покрытий нет `partial_dates` и `missing_dates`. Вне товаров есть `advertising_unallocated` только за D. Внутренний признак пригодности рекламы в JSON не попадает.

[Автотест](../../../../tests/web/test_ozon_margin_api.py) · `df8b9da6-c7a0-4c27-8904-b708fb45adf0`
