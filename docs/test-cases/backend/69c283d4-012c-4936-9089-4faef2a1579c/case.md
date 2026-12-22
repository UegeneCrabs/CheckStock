---
allureid: 69c283d4-012c-4936-9089-4faef2a1579c
task: codex/ozon-new-product-storage-margin
type: automated
---

# К3, К8 · Кредитовая сумма по товару

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L1089)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

Новинка X, первое событие 10.12. В отчёте 14.12 у X две ожидаемые единицы FBO и расход -10 ₽, `per_unit=-5`. В D ещё четыре заказа FBO. Исторический снимок уже содержит -5 ₽. У других товаров доступна иная средняя.

## Шаги

1. В D после обеих выгрузок открыть `GET /api/unit-economics-1c/ozon?store=A&article=X`. Проверить `product.storage`, `new_product_costs` и `current_economics.calculation`.
2. Передать исходные данные карточки в `POST /api/unit-economics-1c/ozon/calculator/calculate?store=A&article=X` без правок. Сравнить хранение и `result` с текущей экономикой.
3. После закрытия D прочитать этот же день в `product.economics_7d.daily` и в `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7`.

## Ожидаемый результат

Карточка сохраняет `snapshot.per_unit=-5`, `storage.fbs_only_zero=false`. В Юните и обоих дневных расчётах учтено -5 ₽. Прибыль за день 670 ₽, маржа 33,5%. В истории те же числа, `storage_estimated=false`, в причинах оценки нет.
