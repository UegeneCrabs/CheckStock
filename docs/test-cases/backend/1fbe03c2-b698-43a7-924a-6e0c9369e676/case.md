---
allureid: 1fbe03c2-b698-43a7-924a-6e0c9369e676
task: codex/ozon-new-product-storage-margin
type: automated
---

# К1 · Обычный товар, 9 доставок FBS

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L378)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

Первый положительный остаток X за 40 дней до D. За D−5…D−1 доставлено 9 шт. FBS. Собственных доставок меньше десяти. Подтверждён выкуп по категории 50% при достаточном числе доставок в категории. В D ещё 4 шт. FBS. FBO за D−29…D нет, обе схемы загружены. В полном отчёте X создан по каталогу, все `report_rows=0`, `expenses=0`, состояние `insufficient`. По магазину доступна средняя 12,35 ₽.

## Шаги

1. В D после обеих выгрузок открыть `GET /api/unit-economics-1c/ozon?store=A&article=X`. Проверить `product.storage`, `new_product_costs` и `current_economics.calculation`.
2. Передать исходные данные карточки в `POST /api/unit-economics-1c/ozon/calculator/calculate?store=A&article=X` без правок. Сравнить хранение и `result` с текущей экономикой.
3. После закрытия D прочитать этот же день в `product.economics_7d.daily` и в `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7`.

## Ожидаемый результат

В карточке `product.storage.fbs_only_zero=true`, исходный `snapshot.per_unit=null`. Калькулятор получает `storage_fbs_only_zero=true` и возвращает `storage_amount=0`, `storage_manual=false`. Средняя не применяется. `inputs.storage_amount=0`, ФФ 50 ₽ вычтен один раз. Прибыль дня 660 ₽, маржа 330 ₽ на штуку и 33%. История даёт `margin_rub=660`, `margin_percent=33`, `storage_estimated=false`. В `missing` нет `storage_amount`, в `issues` нет `storage_estimated`. `current_economics.day_profit` и дневной итог совпадают. Смена источника выкупа не меняет основание нуля.
