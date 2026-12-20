---
allureid: 484d9804-cf5f-4152-9e3a-8e8660e8f26d
task: codex/ozon-unit-economics-table
type: automated
---

# С1. Известная часть поставки

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#сервер) · [Автотест](../../../../tests/web/test_ozon_stock_sources.py)

## Предусловия

Изолировать временную БД и внешние источники. Использовать настоящую сборку полной таблицы без `article`, без вызовов Ozon и подмены `stock`. D — текущий московский день. В тестовой сессии открыт доступ к таблице.

## Данные

В кабинете A товары `X / 1` и `X / 2` имеют общий префикс X. Оба есть в выборке, отдельного артикула X нет. У первого FBS 8, FBO 10, ФФ 3, за 21 подтверждённый день 42 шт. заказов. В свежем снимке два подтверждённых состава без приёмки. Один содержит 7 шт. `X / 1` со статусом `READY_TO_SUPPLY` и этапом `planned`. Во втором, `IN_TRANSIT`, есть 5 шт. с обозначением X без уточняющих SKU и штрихкода.

## Шаги

1. Записать обе карточки и один свежий снимок со всеми позициями. У обеих поставок `composition_confirmed=true`, `unavailable=false`.
2. Выполнить `GET /api/unit-economics-1c/ozon?period_days=7&stock=in_stock`. Сопоставить результаты с точным артикулом и неоднозначным префиксом.

## Ожидаемый результат

HTTP 200. Для `X / 1` известная часть `inbound=7`, `inbound_partial=true`, `inbound_state=awaiting_acceptance`. Поля `total=21`, `days=10.5`. Неоднозначные 5 шт. не прибавлены ни одному из товаров. Для `X / 2` без других поставок `inbound=null`, `inbound_partial=true`.
