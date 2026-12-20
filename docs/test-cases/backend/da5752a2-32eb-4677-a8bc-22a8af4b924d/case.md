---
allureid: da5752a2-32eb-4677-a8bc-22a8af4b924d
task: codex/ozon-unit-economics-table
type: automated
---

# С1. Совместимость представлений

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#сервер) · [Автотест](../../../../tests/web/test_ozon_stock_sources.py)

## Предусловия

Повторить на временных SQLite и PostgreSQL с раздельной фиксацией результата. Включить кеш полной таблицы с положительным TTL, публикации в `ozon_table_publications` и расширенный учёт ревизий. Лимиты допускают весь отчёт. Изолировать временную БД и внешние источники. Использовать настоящую сборку полной таблицы без `article`, без вызовов Ozon и подмены `stock`. D — текущий московский день. В тестовой сессии открыт доступ к таблице. Включить также кеш списка и метрик. Зафиксировать права, дату и источники.

## Данные

В кабинете A для артикула X успешный снимок покрывает дату карточки. FBS 6, rFBS 2, FBO 10, на двух складах ФФ 1 и 2 шт. Подтверждены FBO и FBS за D−20…D, после отмен заказано 42 шт. В свежей активной поставке из 9 шт. принято 2. Везде использовать параметры `store=A&period_days=7&stock=in_stock` с реальным тестовым идентификатором A.

## Шаги

1. Запросить `GET /api/unit-economics-1c/ozon` с заданными параметрами.
2. С теми же параметрами запросить `GET /api/unit-economics-1c/ozon/metrics` и `GET /api/unit-economics-1c/ozon/products`.
3. Сопоставить строку A/X в трёх массивах `products` по паре кабинета и артикула. Сравнить поля `stock`, учитывая сокращённый состав `coverage` у `/products`.

## Ожидаемый результат

Все три ответа HTTP 200. Поля `total`, `fbs`, `fbo`, `fulfillment`, `days`, `inbound` совпадают и равны `(21, 8, 10, 3, 10.5, 7)`. Совпадают склады ФФ по 1 и 2 шт., `period_days=21`, `orders_21d=42`, `average_daily_orders=2`, `inbound_partial=false`, `inbound_state=awaiting_acceptance`. В `coverage` везде `days=21`, `expected_days=21`, `complete=true`, `stale=false`. Полный ответ и `/metrics` содержат одинаковые даты без пропусков. Совпадение версий разных представлений не требуется.
