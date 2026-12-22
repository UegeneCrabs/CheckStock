---
allureid: fc72adfc-0541-4619-a329-cbc41c691888
task: codex/ozon-new-product-storage-margin
type: automated
---

# К1 · Заказ FBS полностью отменён

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L423)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

Первый положительный остаток X был за 40 дней до D. В D заказано 4 шт. FBS, FBO в окне нет. Обе схемы подтверждены за 30 дней. В полном отчёте от 14.12 есть строка X из каталога с нулевыми расходами и без суммы на штуку. Все четыре штуки отменены до передачи. `fbs_ordered=4`, `ordered=0`, `cancelled=4`, процент 50 подтверждён.

## Шаги

1. В D после обеих выгрузок открыть `GET /api/unit-economics-1c/ozon?store=A&article=X`. Проверить `product.storage`, `new_product_costs` и `current_economics.calculation`.
2. Передать исходные данные карточки в `POST /api/unit-economics-1c/ozon/calculator/calculate?store=A&article=X` без правок. Сравнить хранение и `result` с текущей экономикой.
3. После закрытия D прочитать этот же день в `product.economics_7d.daily` и в `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7`.

## Ожидаемый результат

В карточке `product.storage.fbs_only_zero=true`, исходный `snapshot.per_unit=null`. Калькулятор получает `storage_fbs_only_zero=true` и возвращает `storage_amount=0`, `storage_manual=false`. Средняя не применяется. В таблице и на графике заказов после отмен 0, для маржи `orders=4`, `expected_buyouts=2`. `inputs.storage_amount=0`, ФФ 50 ₽ вычтен один раз. Прибыль дня 660 ₽, маржа 330 ₽ на штуку и 33%. История даёт `margin_rub=660`, `margin_percent=33`, `storage_estimated=false`. В `missing` нет `storage_amount`, в `issues` нет `storage_estimated`.
