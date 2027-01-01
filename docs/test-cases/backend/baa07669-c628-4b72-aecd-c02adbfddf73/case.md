---
allureid: baa07669-c628-4b72-aecd-c02adbfddf73
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К7 · Неоднозначный ответ Seller

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Повторное сопоставление»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#повторное-сопоставление)

## Предусловия

Подготовить [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) и [условия повторной загрузки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#условия-повторной-загрузки).

## Входные данные

9001 соответствует A и B и локально, и у Seller. В ответе Seller два разных артикула для 9001, порядок записей обратный локальному. У 9001 нет однозначной связи в каталоге. Для U в CPC использовать принятую детализацию.

## Шаги

1. Запустить обработку S с этим ответом и проверить состав запросов Seller.
2. Сравнить по фактам CPC и итогам состояние до и после попытки.

## Ожидаемый результат

Проверка 9001 проведена один раз за запуск S. Не появилось произвольной связи. Без артикула 59,94 ₽, у A 1 200 ₽ CPC, у B 0 ₽. Ранее подтверждённые факты и их суммы не удалены. Нового источника привязки нет.

[Автотест](../../../../tests/economics/test_ozon_advertising_breakdown.py) · `baa07669-c628-4b72-aecd-c02adbfddf73`
