---
allureid: 9e9d6395-242e-4492-9219-fd9e58761e96
task: codex/ozon-new-product-storage-margin
type: automated
---

# К2, К7 · Будущий FBO не попадает в прошлое

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L490)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

Первый положительный остаток X был за 40 дней до D. В D заказано 4 шт. FBS. Обе схемы подтверждены за 30 дней. В полном отчёте от 14.12 есть строка X из каталога с нулевыми расходами и без суммы на штуку. В 21:00 UTC 20.12 оформлены 4 FBO. На 21.12 есть отдельный снимок с выкупом 50%, рекламой 40 ₽ и пустым хранением. Последний отчёт тот же.

## Шаги

1. 22.12 прочитать историю за 7 дней, затем таблицу за тот же отрезок.
2. Проверить даты заказа, прибыль и процент в D и D+1.

## Ожидаемый результат

За D учтены только четыре FBS. `inputs.storage_amount=0`, ФФ 50 ₽ вычтен один раз. Прибыль дня 660 ₽, маржа 330 ₽ на штуку и 33%. История даёт `margin_rub=660`, `margin_percent=33`, `storage_estimated=false`. В `missing` нет `storage_amount`, в `issues` нет `storage_estimated`. За 21.12 заказ относится к FBO. При успешном чтении `inputs.storage_amount=null`, в `missing` есть `storage_amount`. При двух ожидаемых выкупах нет прибыли и процента. В истории `margin_rub=null`, `margin_percent=null`, `storage_estimated=false`. Пропуск не добавляет денег в итог.
