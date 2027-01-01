---
allureid: 115daef6-1b54-4dd2-9f76-0ba27fb561ee
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К7 · Чужой интервал обновления

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Повторное сопоставление»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#повторное-сопоставление)

## Предусловия

Подготовить [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) и [условия повторной загрузки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#условия-повторной-загрузки).

## Входные данные

Предварительный ответ со слотом совпадает по датам с финальным. Закрытая версия на D…D имеет `refresh_slot=null`. Единственный сохранённый ответ с `vendor_code=A` за D…D имеет слот D 23:30 МСК, оба SKU 9001. У U вид `cpo_all`. Нового подтверждающего ответа Performance нет.

## Шаги

1. Передать доступные версии в штатный повтор при отсутствии подтверждения из каталога и Seller.
2. Проверить, осталась ли сумма без артикула, сопоставить A, B и принятую версию с исходными.

## Ожидаемый результат

Нет основания для переноса. По `cpo_all` у A 1 000 ₽, у B 0 ₽, непривязанная часть 59,94 ₽. Подтверждённые факты не затёрты, общий расход сохранён. Ни одна чужая строка не становится доказательством.

[Автотест](../../../../tests/economics/test_ozon_advertising_breakdown.py) · `115daef6-1b54-4dd2-9f76-0ba27fb561ee`
