---
allureid: 77ea321c-751a-4d67-a309-fb52df1874c9
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К3, К4 · Пропуск цены при сохранённом итоге

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Пропуски и качество расчёта»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#пропуски-и-качество-расчёта)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

Есть U и прежние 777 ₽ и 12%. У A нет цены продавца за D. В снимке за D задать `seller_price=null`, `daily_profit_rub=777` и `daily_margin_percent=12`. Заказы подтверждены. Исключить другие источники цены за D.

## Шаги

1. Запросить A за D в полной экономике и на графике через `/history` с `days=7`.
2. Сравнить причины пропуска и значения истории с днём без U при тех же входах.

## Ожидаемый результат

Расход 2 952,88 ₽ известен. В `missing` есть `seller_price`, нет пропуска рекламы, `advertising_partial` отсутствует. Маржа, прибыль, ROI, `margin_rub` и `margin_percent` пусты. Ни 777 ₽, ни 12% не вернулись из-за неполной привязки.

[Автотест](../../../../tests/economics/test_ozon_margin.py) · `77ea321c-751a-4d67-a309-fb52df1874c9`
