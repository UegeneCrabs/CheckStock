---
allureid: 89cfa4f2-509f-4593-813c-5da15eceb96b
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К4 · Закрытые даты и сегодня в отчёте

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Отчёты и выборка»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#отчёты-и-выборка)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

P за вчера и T. Вчера A, сегодня B, есть U. Перенести заказы и расходы A вместе с U на вчера, заказы B на T. В остальных сочетаниях товара и даты подтвердить ноль заказов и трат. За T принять текущую версию рекламы, за вчера закрытую. Прочие входы полны.

## Шаги

1. Запросить `GET P` с `date_from=T−1`, `date_to=T`, `daily_details=true` и магазином S.
2. Сопоставить обе даты по каждому товару с общим итогом и статусом текущего дня.

## Ожидаемый результат

HTTP 200. У A прибыли 4 547,12 ₽ и 0 ₽, у B 0 ₽ и 5 452,88 ₽. `totals.margin=10000`, `margin_available_days=2`, `margin_complete=true`. Признаки открытого дня и качества заказов совпадают с контролем без U.

[Автотест](../../../../tests/web/test_ozon_margin_api.py) · `89cfa4f2-509f-4593-813c-5da15eceb96b`
