---
allureid: c87508e3-9b45-4163-b679-bd0757ee9b2c
task: codex/ozon-margin-unallocated-ads
type: automated
---

# К7 · Режим только сегодня

[План](../../../tasks/codex/ozon-margin-unallocated-ads/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md) · [Раздел «Границы фоновой загрузки»](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#границы-фоновой-загрузки)

## Предусловия

Подготовить [данные для проверки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#данные-для-проверки) и [условия повторной загрузки](../../../tasks/codex/ozon-margin-unallocated-ads/test-cases.md#условия-повторной-загрузки).

## Входные данные

Включён `CHECKSTOCK_OZON_ADVERTISING_ARTICLES_TODAY_ONLY`. Есть U за D и за T. Подключить дневную SQLite и тестовые реквизиты. На T ещё нет принятой версии за интервал 10:00. За T на 10:00 предоставить CPC для 9001 с 59,94 ₽, на 10:30 накопленные 70 ₽. Каталог связывает 9001 с A.

## Шаги

1. Запустить задачу в 10:00, повторить в 10:15 и выполнить в 10:30 МСК.
2. Сопоставить слоты Performance, дневные факты за T и закрытую дату D.

## Ожидаемый результат

Внутри принятого слота 10:00 нет новой генерации. В 10:30 использован новый накопительный итог 70 ₽ за T вместо 59,94 ₽, без суммирования интервалов. Расход U за D и `next_day` неизменны, нет обращения за историей.

[Автотест](../../../../tests/economics/test_ozon_advertising_breakdown.py) · `c87508e3-9b45-4163-b679-bd0757ee9b2c`
