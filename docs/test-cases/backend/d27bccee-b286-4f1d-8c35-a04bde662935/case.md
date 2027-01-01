---
allureid: d27bccee-b286-4f1d-8c35-a04bde662935
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К7 · Нет рекламируемого SKU

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Границы фоновой загрузки»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#границы-фоновой-загрузки)

## Предусловия

Подготовить [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) и [условия повторной загрузки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#условия-повторной-загрузки).

## Входные данные

В принятой строке CPC есть 59,94 ₽ без артикула и без SKU. У U `advertised_sku=null`. Снимок успешно закрыт, `traffic_collected=true`, других кандидатов на повтор нет. Исключить другие пропуски за D.

## Шаги

1. Записать состояние разбивки S и обычный объём запросов планового цикла без этого кандидата.
2. Выполнить плановый цикл. Сверить обращения к Seller и Performance по D, затем прочитать E за D.

## Ожидаемый результат

Нет нового запроса отчёта, опроса или подбора SKU из-за суммы. В разбивке магазина остаётся 59,94 ₽, у A 2 952,88 ₽ своих расходов, прибыль 4 547,12 ₽. Принятая версия не повреждена. Ожидание продолжается до штатного обновления.

[Автотест](../../../../tests/economics/test_ozon_advertising_breakdown.py) · `d27bccee-b286-4f1d-8c35-a04bde662935`
