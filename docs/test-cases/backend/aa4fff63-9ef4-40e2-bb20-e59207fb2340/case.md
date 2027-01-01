---
allureid: aa4fff63-9ef4-40e2-bb20-e59207fb2340
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К6, К7 · Один запрос Seller на SKU

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Повторное сопоставление»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#повторное-сопоставление)

## Предусловия

Подготовить [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) и [условия повторной загрузки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#условия-повторной-загрузки).

## Входные данные

9001 встречается в двух видах и на двух датах. Локальной связи нет. На D оставить U в CPC. На D−1 отдельная строка `cpo_selected` на 12,34 ₽, рекламируемый SKU 9001, купленный 9002. Локально известны остальные SKU. У Seller один артикул по запрошенному SKU.

## Шаги

1. Подготовить ответ Seller для S, где 9001 указан в `sources` у A.
2. Запустить синхронизацию S. Сверить набор запрошенных SKU, привязки по датам и видам и исходные суммы.

## Ожидаемый результат

9001 встречается в запросах `/v3/product/info/list` для S ровно один раз. CPC на D получает 59,94 ₽, `cpo_selected` на D−1 получает 12,34 ₽ в пользу A. Штатные суммы этих дат не смешаны. Вызовов по уже известным SKU нет.

[Автотест](../../../../tests/economics/test_ozon_advertising_breakdown.py) · `aa4fff63-9ef4-40e2-bb20-e59207fb2340`
