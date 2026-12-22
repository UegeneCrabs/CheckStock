---
allureid: 112d7336-4dd5-4c94-b216-a2b21dec7726
task: codex/ozon-new-product-storage-margin
type: automated
---

# К1, К3 · Неизвестны затраты на ФФ

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L458)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

Первый положительный остаток X был за 40 дней до D. В D заказано 4 шт. FBS, FBO в окне нет. Обе схемы подтверждены за 30 дней. В полном отчёте от 14.12 есть строка X из каталога с нулевыми расходами и без суммы на штуку. Исключить только ФФ из входов карточки и дневного снимка. Сохранённой прибыли нет.

## Шаги

1. В D после обеих выгрузок открыть `GET /api/unit-economics-1c/ozon?store=A&article=X`. Проверить `product.storage`, `new_product_costs` и `current_economics.calculation`.
2. Передать исходные данные карточки в `POST /api/unit-economics-1c/ozon/calculator/calculate?store=A&article=X` без правок. Сравнить хранение и `result` с текущей экономикой.
3. После закрытия D прочитать этот же день в `product.economics_7d.daily` и в `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7`.

## Ожидаемый результат

В карточке `storage.fbs_only_zero=true`. Калькулятор и дневной расчёт учитывают 0 ₽ хранения, в `missing` остаётся `fulfillment`. Нет маржи, ROI и прибыли. В истории пропуски без оценки. Ноль хранения не заменяет неизвестный ФФ.
