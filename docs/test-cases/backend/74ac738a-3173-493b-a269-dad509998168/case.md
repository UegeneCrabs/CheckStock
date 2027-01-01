---
allureid: 74ac738a-3173-493b-a269-dad509998168
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К7 · Чужой период ответа

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Повторное сопоставление»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#повторное-сопоставление)

## Предусловия

Подготовить [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) и [условия повторной загрузки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#условия-повторной-загрузки).

## Входные данные

Есть только ответ `all_products` на другой диапазон. Принято окно D−1…D с совпадающими SKU 9001. Ответ с `vendor_code=A` сохранён только для D…D. У U вид `cpo_all`. Нового подтверждающего ответа Performance нет.

## Шаги

1. Передать доступные версии в штатный повтор при отсутствии подтверждения из каталога и Seller.
2. Проверить, осталась ли сумма без артикула, сопоставить A, B и принятую версию с исходными.

## Ожидаемый результат

Нет основания для переноса. По `cpo_all` у A 1 000 ₽, у B 0 ₽, непривязанная часть 59,94 ₽. Подтверждённые факты не затёрты, общий расход сохранён. Ни одна чужая строка не становится доказательством.

[Автотест](../../../../tests/economics/test_ozon_advertising_breakdown.py) · `74ac738a-3173-493b-a269-dad509998168`
