---
allureid: d2a47213-465f-4e1c-9e41-3a4048aef6ae
task: codex/ozon-new-product-storage-margin
type: automated
---

# К2 · Отменённый FBO выходит за левую границу

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L472)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

Первый положительный остаток X был за 40 дней до D. В D заказано 4 шт. FBS. Обе схемы подтверждены за 30 дней. В полном отчёте от 14.12 есть строка X из каталога с нулевыми расходами и без суммы на штуку. В 00:00 МСК 21.11 оформлена 1 шт. FBO, полностью отменена. `fbo_ordered=1`, `fbo_cancelled=1`. В D+1 ещё 4 шт. FBS с теми же ценами, выкупом и рекламой. Нет нового отчёта. Оба снимка без хранения.

## Шаги

1. 22.12 получить таблицу за 7 дней и `/history?store=A&article=X&days=7`.
2. Сопоставить 20.12 и 21.12, оставив в обоих расчётах отменённый заказ с прежней датой оформления.

## Ожидаемый результат

В D FBO входит в окно даже при нулевом количестве после отмен. При успешном чтении `inputs.storage_amount=null`, в `missing` есть `storage_amount`. При двух ожидаемых выкупах нет прибыли и процента. В истории `margin_rub=null`, `margin_percent=null`, `storage_estimated=false`. Пропуск не добавляет денег в итог. В D+1 заказ за 21.11 уже вне окна. `inputs.storage_amount=0`, ФФ 50 ₽ вычтен один раз. Прибыль дня 660 ₽, маржа 330 ₽ на штуку и 33%. История даёт `margin_rub=660`, `margin_percent=33`, `storage_estimated=false`. В `missing` нет `storage_amount`, в `issues` нет `storage_estimated`.
