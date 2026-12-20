---
allureid: a953dc1c-cc73-464b-a2d0-269c57f4f477
task: codex/ozon-unit-economics-table
type: automated
---

# С3. Сжатие отключено

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#сервер) · [Автотест](../../../../tests/web/test_ozon_stock_encoding.py)

## Предусловия

Повторить на временных SQLite и PostgreSQL с раздельной фиксацией результата. Включить кеш полной таблицы с положительным TTL, публикации в `ozon_table_publications` и расширенный учёт ревизий. Лимиты допускают весь отчёт. Изолировать временную БД и внешние источники. Использовать настоящую сборку полной таблицы без `article`, без вызовов Ozon и подмены `stock`. D — текущий московский день. В тестовой сессии открыт доступ к таблице. Снимать байты HTTP до автоматической распаковки клиентом, без `Range` и промежуточного сжатия. Сохранить одинаковые дату и ревизию до конца проверки.

## Данные

В кабинете A для артикула X успешный снимок покрывает дату карточки. FBS 6, rFBS 2, FBO 10, на двух складах ФФ 1 и 2 шт. Подтверждены FBO и FBS за D−20…D, после отмен заказано 42 шт. В свежей активной поставке из 9 шт. принято 2. До создания приложения отключить `ozon_json_gzip`. Начать без старых публикаций.

## Шаги

1. Выполнить `GET /api/unit-economics-1c/ozon?period_days=7&stock=in_stock` с `Accept-Encoding: gzip, identity`, затем с `Accept-Encoding: identity`.
2. Прочитать `payload` как UTF-8 без распаковки. Сравнить байты JSON с обоими телами HTTP. Сопоставить `X-Ozon-Report-Version` и `X-Ozon-Report-Published-At` с `version` и `published_at` строки БД по текущему `scope`. Сравнивать момент времени с учётом часового пояса.

## Ожидаемый результат

Оба ответа HTTP 200 без `Content-Encoding`. При отключённом согласовании gzip служба таблицы не добавляет `Accept-Encoding` в `Vary`. Единственный `payload` — исходный JSON, `identity_size=0`. Заголовки обоих запросов указывают на одну сохранённую версию и время. В A/X поля `total`, `fbs`, `fbo`, `fulfillment`, `days`, `inbound` равны `(21, 8, 10, 3, 10.5, 7)`, `coverage.complete=true`, `inbound_partial=false`.
