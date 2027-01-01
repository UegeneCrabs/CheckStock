---
allureid: 441f7acf-4788-48c9-8cad-a88b5de4ae08
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К7 · Посторонний результат Seller

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Повторное сопоставление»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#повторное-сопоставление)

## Предусловия

Подготовить [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) и [условия повторной загрузки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#условия-повторной-загрузки).

## Входные данные

В ответе нет запрошенного SKU, есть тот же товар по названию. Для 9001 вернуть запись A только с другим SKU 9003, ссылки на запрошенный SKU в `sources` нет. У 9001 нет однозначной связи в каталоге. Для U в CPC использовать принятую детализацию.

## Шаги

1. Запустить обработку S с этим ответом и проверить состав запросов Seller.
2. Сравнить по фактам CPC и итогам состояние до и после попытки.

## Ожидаемый результат

Проверка 9001 проведена один раз за запуск S. Не появилось произвольной связи. Без артикула 59,94 ₽, у A 1 200 ₽ CPC, у B 0 ₽. Ранее подтверждённые факты и их суммы не удалены. Нового источника привязки нет.

[Автотест](../../../../tests/economics/test_ozon_advertising_breakdown.py) · `441f7acf-4788-48c9-8cad-a88b5de4ae08`
