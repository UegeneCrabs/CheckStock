---
allureid: 97d278a2-8539-4572-bce9-5f14b5648352
task: codex/ozon-unit-economics-table
type: automated
---

# С1. Состав полной строки

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#сервер) · [Автотест](../../../../tests/web/test_ozon_stock_sources.py)

## Предусловия

Изолировать временную БД и внешние источники. Использовать настоящую сборку полной таблицы без `article`, без вызовов Ozon и подмены `stock`. D — текущий московский день. В тестовой сессии открыт доступ к таблице.

## Данные

Для товара X магазина A снимок `stocks` успешен и не старше карточки. FBS 6, rFBS 2, FBO 10. У двух разных складов ФФ по 1 и 2 шт. За D−20…D заказано 45 шт., отменено 3. Обе схемы заказов FBO и FBS имеют `listed=true`, `ok=true` по всем датам и `finalized=true` за закрытые дни. В свежей поставке на приёмке из 9 шт. принято 2.

## Шаги

1. Записать исходные данные по магазину и артикулу, включая имена двух складов, подтверждённый состав и принятые количества.
2. Выполнить `GET /api/unit-economics-1c/ozon?period_days=7&stock=in_stock`. Найти в `products` пару `store_slug` A и `article` X.
3. Сопоставить объект `stock` с остатками, заказами и поставкой из разных источников.

## Ожидаемый результат

HTTP 200. В строке присутствуют поля `total`, `fbs`, `fbo`, `fulfillment`, `days`, `inbound` со значениями `(21, 8, 10, 3, 10.5, 7)`. В `fulfillment_locations` две пары `name` и `quantity` по 1 и 2. `period_days=21`, `orders_21d=42`, `average_daily_orders=2`. Массив `coverage.dates` содержит даты всех 21 суток от D−20 до D, `days=expected_days=21`, `complete=true`, `missing_dates=[]`. `inbound_partial=false`, `inbound_state=awaiting_acceptance`. Количество в пути не увеличивает запас.
