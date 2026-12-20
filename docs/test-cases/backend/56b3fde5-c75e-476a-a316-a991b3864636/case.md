---
allureid: 56b3fde5-c75e-476a-a316-a991b3864636
task: codex/ozon-unit-economics-table
type: automated
---

# С1. Неполное покрытие заказов

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#сервер) · [Автотест](../../../../tests/web/test_ozon_stock_sources.py)

## Предусловия

Изолировать временную БД и внешние источники. Использовать настоящую сборку полной таблицы без `article`, без вызовов Ozon и подмены `stock`. D — текущий московский день. В тестовой сессии открыт доступ к таблице.

## Данные

У X в A FBS с rFBS 8, FBO 10, ФФ 3, в пути 7. За D−20…D на подтверждённых датах есть 42 заказанные единицы. Весь период экономики подтверждён, но для FBS за D−8 нет успешной записи о покрытии. Остальные даты и FBO подтверждены, прошедшие дни закрыты.

## Шаги

1. Загрузить исходные строки с пропуском подтверждения FBS. За D−8 не подставлять искусственный нулевой день.
2. Выполнить `GET /api/unit-economics-1c/ozon?period_days=7&stock=in_stock`. Сопоставить даты `stock.coverage` со статусами обеих схем.

## Ожидаемый результат

HTTP 200. В `stock` период 21 день. `coverage.days=20`, `expected_days=21`, `complete=false`. В `dates` нет D−8, в `missing_dates` только D−8 в ISO-формате. Поля `orders_21d`, `average_daily_orders` и `days` присутствуют со значением `null`. Значения `total=21`, `fbs=8`, `fbo=10`, `fulfillment=3`, `inbound=7` сохранены.
