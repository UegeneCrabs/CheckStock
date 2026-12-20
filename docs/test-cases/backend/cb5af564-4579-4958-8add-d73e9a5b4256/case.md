---
allureid: cb5af564-4579-4958-8add-d73e9a5b4256
task: codex/ozon-unit-economics-table
type: automated
---

# С3. Полный кеш отключён

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#сервер) · [Автотест](../../../../tests/web/test_ozon_stock_encoding.py)

## Предусловия

Изолировать временную БД и внешние источники. Использовать настоящую сборку полной таблицы без `article`, без вызовов Ozon и подмены `stock`. D — текущий московский день. В тестовой сессии открыт доступ к таблице. Повторить на временных SQLite и PostgreSQL. Установить `ozon_full_cache_enabled=false`. Для этой выборки в `ozon_table_publications` нет строк.

## Данные

В кабинете A для артикула X успешный снимок покрывает дату карточки. FBS 6, rFBS 2, FBO 10, на двух складах ФФ 1 и 2 шт. Подтверждены FBO и FBS за D−20…D, после отмен заказано 42 шт. В свежей активной поставке из 9 шт. принято 2.

## Шаги

1. Выполнить `GET /api/unit-economics-1c/ozon?period_days=7&stock=in_stock` с `Accept-Encoding: identity`. Сохранить исходные байты ответа и заголовки.
2. Запросить `GET /api/unit-economics-1c/ozon/table-version?period_days=7&stock=in_stock&view=full`. Проверить наличие строки публикации для этой таблицы.

## Ожидаемый результат

Таблица отвечает HTTP 200 исходным JSON без `Content-Encoding`. В A/X поля `total`, `fbs`, `fbo`, `fulfillment`, `days`, `inbound` равны `(21, 8, 10, 3, 10.5, 7)`, `orders_21d=42`, `coverage.complete=true`, `inbound_partial=false`. У ответа нет `X-Ozon-Report-Version` и `X-Ozon-Report-Published-At`. Запрос метаданных отвечает HTTP 200 с JSON `null`. Запись публикации не понадобилась и не появилась.
