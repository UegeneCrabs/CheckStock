---
allureid: a4098225-d44e-45f4-84e5-cca8c61c177f
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К4, К8 · Старые числа на графике

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Экономика и история»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#экономика-и-история)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

В `ozon_margin_daily` за D сохранены 777 ₽ и 12%. Сейчас есть U. За D все входы полны. Цена и выкуп дня отличаются от текущих, обе схемы заказов подтверждены. Задать отличимые `daily_profit_rub` и `daily_margin_percent`.

## Шаги

1. Получить `GET E/history?store=S&article=A&days=7` и найти D в `days`.
2. Сравнить с `economics_7d.daily` карточки A и перечитать исходный снимок.

## Ожидаемый результат

HTTP 200. `margin_rub=4547.12`, `margin_percent=37.89`, `margin` отсутствует в `partial_fields` и `stale_fields`. `ads` остаётся частичным, известная сумма 2 952,88 ₽. Старые сохранённые числа и версия не изменены.

[Автотест](../../../../tests/economics/test_ozon_margin.py) · `a4098225-d44e-45f4-84e5-cca8c61c177f`
