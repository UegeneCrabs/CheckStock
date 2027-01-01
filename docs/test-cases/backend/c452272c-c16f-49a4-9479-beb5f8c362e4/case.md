---
allureid: c452272c-c16f-49a4-9479-beb5f8c362e4
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К3 · Неизвестен выкуп

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Пропуски и качество расчёта»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#пропуски-и-качество-расчёта)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

У A шесть заказанных единиц. Процент выкупа за D неизвестен. Есть U. Проверять день по снимку с `buyout_percent=null`, без подстановки эффективного процента.

## Шаги

1. Передать дневной снимок без процента выкупа в расчёт дня.
2. Проверить значения и `missing` до и после добавления U.

## Ожидаемый результат

Расход 2 952,88 ₽ известен. Есть пропуск `buyout_percent`, нет `advertising_spend` в `missing`. Число ожидаемых выкупов, маржа, прибыль и ROI пусты. Ноль выкупов не подставлен.

[Автотест](../../../../tests/economics/test_ozon_margin.py) · `c452272c-c16f-49a4-9479-beb5f8c362e4`
