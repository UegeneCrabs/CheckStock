---
allureid: 4c130294-90e4-4595-89f1-8307e9768123
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К4 · Итоги на разных страницах

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Отчёты и выборка»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#отчёты-и-выборка)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

P за D, два товара, `daily_details=true`, `page_size=1`.

## Шаги

1. Выполнить `GET P` за D…D с `store=S`, `group_by=product` и указанными параметрами для `page=1` и `page=2`.
2. Проверить объединение строк и каждый объект `totals` отдельно, не складывая итоги страниц.

## Ожидаемый результат

Оба ответа HTTP 200, две страницы по одной строке, A и B встречаются по разу. В `daily_calculations` A `advertising_spend=2952.88`, `advertising_per_unit=984.29`, `net_profit=1515.71`, `day_profit=4547.12`. У B 0 ₽ рекламы и 5 452,88 ₽ прибыли. В днях `available=true`, `complete=true`. В строках и итогах `margin_complete=true`, нет пропущенных дат. Каждый `totals.margin=10000`, база 5 000 ₽, нет дополнительной строки.

[Автотест](../../../../tests/web/test_ozon_margin_api.py) · `4c130294-90e4-4595-89f1-8307e9768123`
