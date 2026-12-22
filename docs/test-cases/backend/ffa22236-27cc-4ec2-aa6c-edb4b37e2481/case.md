---
allureid: ffa22236-27cc-4ec2-aa6c-edb4b37e2481
task: codex/ozon-new-product-storage-margin
type: automated
---

# К1, К3 · Открытый день по Москве

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L437)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

Первый положительный остаток X был за 40 дней до D. В D заказано 4 шт. FBS, FBO в окне нет. Обе схемы подтверждены за 30 дней. В полном отчёте от 14.12 есть строка X из каталога с нулевыми расходами и без суммы на штуку. Момент чтения 19.12 в 21:15 UTC. Заказ на четыре штуки оформлен 19.12 в 21:01 UTC. Сегодня по каждой схеме `listed=true`, `ok=true`, `finalized=false`, вторая выгрузка закончена в 00:12 МСК. Предыдущие 29 дней закрыты.

## Шаги

1. Установить указанный момент и прочитать карточку X с текущей экономикой.
2. Прочитать `/history?store=A&article=X&days=7` и сопоставить последний день и предыдущий.

## Ожидаемый результат

В обоих ответах HTTP 200. Выбрано 20.12 МСК, день остаётся предварительным. Вчерашние заказы не выросли. `storage.fbs_only_zero=true`. `inputs.storage_amount=0`, ФФ 50 ₽ вычтен один раз. Прибыль дня 660 ₽, маржа 330 ₽ на штуку и 33%. История даёт `margin_rub=660`, `margin_percent=33`, `storage_estimated=false`. В `missing` нет `storage_amount`, в `issues` нет `storage_estimated`.
