---
allureid: 1932d6d3-70e8-45e0-b2c6-1624812c8a77
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К5 · Разбивка магазина

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Независимые правила рекламы и доступа»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#независимые-правила-рекламы-и-доступа)

## Предусловия

Подготовить изолированные [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) магазина S. Изменения ниже относятся только к этому сценарию.

## Входные данные

U в CPC за D, два товара. Предыдущее окно того же дня содержит старые 312 ₽. У старого окна D−1…D более ранний `synced_at`. Новое принятое окно D…D содержит U. За D−1 все виды закрыты с нулём. Сумма по виду и её расшифровка по датам представляют один расход.

## Шаги

1. Запросить E без `article` для магазина S за D−1…D. Найти `advertising_unallocated` по S, затем вид CPC и его дни.
2. За тот же период получить `advertising` и `ozon-advertising-breakdown` для S. Сопоставить `context.unallocated_advertising` с E и товарным расходом A.

## Ожидаемый результат

HTTP 200 у E. На D одна сумма 59,94 ₽, на D−1 ноль. Сумма вида за окно тоже 59,94 ₽. В каждом ответе агентов этот же разрез кабинета. Старые 312 ₽ и число товаров не влияют на сумму. `advertising.spend_summary` у A даёт известные 2 952,88 ₽, `complete=false`, D в `partial_dates`. У товарного CPC `breakdown.amount=null`, в дне 1 200 ₽ и состояние вида `partial`.

[Автотест](../../../../tests/web/test_ozon_margin_api.py) · `1932d6d3-70e8-45e0-b2c6-1624812c8a77`
