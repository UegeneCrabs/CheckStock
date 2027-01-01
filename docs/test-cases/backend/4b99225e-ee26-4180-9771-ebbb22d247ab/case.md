---
allureid: 4b99225e-ee26-4180-9771-ebbb22d247ab
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К6, К7 · Резервная привязка всех товаров

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Повторное сопоставление»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#повторное-сопоставление)

## Предусловия

Подготовить [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) и [условия повторной загрузки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#условия-повторной-загрузки).

## Входные данные

У `cpo_all` SKU совпадают и единственный `vendor_code` указывает A. У U в `all_products` рекламируемый и купленный SKU 9001. Каталог и успешный пустой ответ Seller не дают связи. Точный исходный отчёт содержит `vendor_code` со значением A без противоречий. Дневной файл подключён.

## Шаги

1. Сохранить ответ именно на запрос принятой версии за D−1…D с `refresh_slot=null`.
2. Запустить повтор за D. Сопоставить факты, агрегаты, исключения и чтение A из двух источников.

## Ожидаемый результат

На D `cpo_all` у A 1 059,94 ₽, без артикула ноль. Прибыль 4 487,18 ₽. Сохранены период, `synced_at`, соседний день и ранее подтверждённые привязки. Заново формировать отчёт не требуется.

[Автотест](../../../../tests/economics/test_ozon_advertising_breakdown.py) · `4b99225e-ee26-4180-9771-ebbb22d247ab`
