---
allureid: aea793f5-18c7-4c90-93a1-e329d36fd948
task: codex/ozon-unit-economics-table
type: automated
---

# С3. Байты одной публикации на пороге gzip

[План](../../../tasks/codex/ozon-unit-economics-table/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-unit-economics-table/test-cases.md#сервер) · [Автотест](../../../../tests/web/test_ozon_stock_encoding.py)

## Предусловия

Повторить на временных SQLite и PostgreSQL с раздельной фиксацией результата. Включить кеш полной таблицы с положительным TTL, публикации в `ozon_table_publications` и расширенный учёт ревизий. Лимиты допускают весь отчёт. Изолировать временную БД и внешние источники. Использовать настоящую сборку полной таблицы без `article`, без вызовов Ozon и подмены `stock`. D — текущий московский день. В тестовой сессии открыт доступ к таблице. Снимать байты HTTP до автоматической распаковки клиентом, без `Range` и промежуточного сжатия. Сохранить одинаковые дату и ревизию до конца проверки.

## Данные

В кабинете A для артикула X успешный снимок покрывает дату карточки. FBS 6, rFBS 2, FBO 10, на двух складах ФФ 1 и 2 шт. Подтверждены FBO и FBS за D−20…D, после отмен заказано 42 шт. В свежей активной поставке из 9 шт. принято 2. В A/X оборот за семь дней 4200. Дополнительная строка B/Y с положительным FBO, без подтверждения заказа за D−8 и с устаревшим снимком поставок доступна той же сессии.

## Шаги

1. В отдельном контрольном запуске измерить размер N байт несжатого JSON того же запроса с `Accept-Encoding: identity` при тех же данных и времени. Начать проверку с пустого кеша и БД без публикаций, с `ozon_json_gzip=true`, `json_gzip_min_bytes=N` и `ozon_large_identity_limit=1`, чтобы целиком несжатое тело не помещалось в памяти кеша.
2. Выполнить `GET /api/unit-economics-1c/ozon?period_days=7&stock=in_stock` с `Accept-Encoding: gzip, identity` и повторить с `Accept-Encoding: identity`. Сохранить обе последовательности байтов, включая все части потокового ответа.
3. Прочитать `payload` и `identity_size`. Распаковать отдельно `payload` и тело ответа gzip по одному разу, проверить длины и сравнить с телом identity побайтно.
4. Сопоставить `X-Ozon-Report-Version` и `X-Ozon-Report-Published-At` с `version` и `published_at` строки БД по текущему `scope`. Сравнивать момент времени с учётом часового пояса.

## Ожидаемый результат

Два ответа HTTP 200 и одна публикация с одной парой UUID и времени. В обоих `Vary` содержит `Accept-Encoding`. Первый ответ имеет `Content-Encoding: gzip` и те же байты gzip, что и `payload`. Второй без `Content-Encoding`. Обе распаковки дают JSON длиной N, равной `identity_size` и длине identity. Совпадает всё тело, включая экономику, оборот 4200 и поля `total`, `fbs`, `fbo`, `fulfillment`, `days`, `inbound` у A/X `(21, 8, 10, 3, 10.5, 7)`, полное покрытие и `inbound_partial=false`. У B/Y сохраняются `coverage.complete=false`, `days=null`, `inbound=null`, `inbound_partial=true`, `inbound_state=unavailable`.
