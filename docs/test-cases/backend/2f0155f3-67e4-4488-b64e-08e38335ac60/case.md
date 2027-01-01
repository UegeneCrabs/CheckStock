---
allureid: 2f0155f3-67e4-4488-b64e-08e38335ac60
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К7 · Чужой код купленного SKU

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Повторное сопоставление»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#повторное-сопоставление)

## Предусловия

Подготовить [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) и [условия повторной загрузки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#условия-повторной-загрузки).

## Входные данные

Рекламируется 9001 без связи, куплен 9002 → B. В `vendor_code` указан B. В `cpo_all` задать `adv_sku=9001`, `sku=9002`. Имя, сумма и доля оборота также похожи на B. У U вид `cpo_all`. Нового подтверждающего ответа Performance нет.

## Шаги

1. Передать доступные версии в штатный повтор при отсутствии подтверждения из каталога и Seller.
2. Проверить, осталась ли сумма без артикула, сопоставить A, B и принятую версию с исходными.

## Ожидаемый результат

Нет основания для переноса. По `cpo_all` у A 1 000 ₽, у B 0 ₽, непривязанная часть 59,94 ₽. Подтверждённые факты не затёрты, общий расход сохранён. Ни одна чужая строка не становится доказательством.

[Автотест](../../../../tests/economics/test_ozon_advertising_breakdown.py) · `2f0155f3-67e4-4488-b64e-08e38335ac60`
