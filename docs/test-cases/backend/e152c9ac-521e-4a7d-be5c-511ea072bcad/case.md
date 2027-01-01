---
allureid: e152c9ac-521e-4a7d-be5c-511ea072bcad
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К6, К7 · Рекламируемый и купленный SKU различаются

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Повторное сопоставление»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#повторное-сопоставление)

## Предусловия

Подготовить [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) и [условия повторной загрузки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#условия-повторной-загрузки).

## Входные данные

В `cpo_selected` рекламируется 9001 → A, куплен 9002 → B. Для U в источнике `selected` задать разные `advSku` и `sku`. Подготовить обе однозначные связи в каталоге S.

## Шаги

1. Запустить повтор по принятому факту `moneySpent=59.94` заказа из нескольких единиц.
2. Прочитать строку заказа и прибыли обоих артикулов за D.

## Ожидаемый результат

У A расход `cpo_selected` 759,94 ₽, прибыль 4 487,18 ₽. У B реклама 0 ₽ и прибыль 5 452,88 ₽. Сумма заказа не умножена на количество. `order_id` и оба SKU сохранены.

[Автотест](../../../../tests/economics/test_ozon_advertising_breakdown.py) · `e152c9ac-521e-4a7d-be5c-511ea072bcad`
