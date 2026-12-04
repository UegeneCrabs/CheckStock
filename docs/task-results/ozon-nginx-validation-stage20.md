# TLS, nginx и согласование ответа

nginx 1.28.3 проксирует HTTPS по loopback в отдельном сетевом пространстве. Клиент проверяет сертификат тестового CA. Nginx gzip off, кодирование выбирает приложение. Конфигурация использует buffering on, 8 × 16 КиБ, временный файл до 256 МиБ на ответ. Таймауты connect/read/send — 3/90/30 с, send_timeout для клиента — 30 с. Proxy cache отсутствует. Для защищённого финансового маршрута проверьте private/no-store в конкретном ответе, политика разных публичных и legacy-маршрутов отличается.

| Контроль | HTTP | Content-Type | Cache-Control | Retry-After | Cookie без значения |
| --- | --- | --- | --- | --- | --- |
| public-no-session | 401 | application/json | — | — | [] |
| html-no-session | 303 |  | — | — | [] |
| legacy-login | 303 |  | — | — | [{"httponly": true, "max-age": "1209600", "name": "paketa_session", "path": "/", "samesite": "lax", "secure": true}] |
| ui-login | 200 | application/json | no-store | — | [{"httponly": true, "max-age": "1209600", "name": "__Host-paketa_ui_session", "path": "/", "samesite": "lax", "secure": true}] |
| ui-cookie-only-ozon | 401 | application/json | — | — | [] |
| legacy-expired-session | 401 | application/json | — | — | [] |
| legacy-logout-api | 401 | application/json | — | — | [] |
| ui-wrong-origin | 403 | application/json | no-store | — | [] |
| legacy-cross-origin-cors | 405 | application/json | private, no-store | — | [] |
| price-operation-other-user | 404 | application/json | private, no-store | — | [] |
| price-negotiation-406 | 406 |  | private, no-store | — | [] |
| full-overloaded | 503 | application/json | private, no-store | 1 | [] |
| profit-xlsx | 200 | application/vnd.openxmlformats-officedocument.spreadsheetml.sheet | private, no-store | — | [] |

| Передача | Кодирование | HTTP | На проводе, Б | Распаковано, Б | SHA-256 (начало) | Retry-After | Оборвано |
| --- | --- | --- | --- | --- | --- | --- | --- |
| enc90 | gzip | 200 | 5970681 | 158589740 | cf0c0a5ae1847b95 | — | нет |
| enc90 | identity | 200 | 158589740 | 158589740 | cf0c0a5ae1847b95 | — | нет |
| enc90 | identity | 406 | 0 | 0 | e3b0c44298fc1c14 | — | нет |
| enc90 | gzip | 200 | 5970681 | 158589740 | cf0c0a5ae1847b95 | — | нет |
| id90 | identity | 503 | 43 | 43 | 0b79e2bc293414ed | 1 | да |
| id90 | identity | 200 | 158589740 | 158589740 | cf0c0a5ae1847b95 | — | нет |
| id90 | identity | 200 | 158589740 | 158589740 | cf0c0a5ae1847b95 | — | нет |

Наблюдавшийся пик размера именованных временных файлов nginx — 0 Б. Дисковый опрос не видит уже отвязанные открытые файлы и короткие пики. Время выдачи приложением заканчивается на записи в прокси; медленный читатель может дочитывать ответ позже. Хеш сравнивается только у полностью полученных успешных тел.

[Машинный профиль](ozon-profile-stage20.json) · [Измерения и сценарии](ozon-stage20-evidence.zip)

Негативная проверка Origin относится к JSON UI-auth. У Ozon проверены cookie, персональное владение операцией и отказ CORS preflight. Они не составляют исчерпывающий аудит CSRF для каждой существующей формы записи.

## Прерывание активной выдачи

{"SHA_совпал_с_полным_gzip": true, "клиент_получил_байт": 65536, "ключ": "full90", "начато_байт_ASGI": 65536, "окончание": "RemoteProtocolError", "ответ_nginx": 200, "повтор_HTTP": 200}

Отдельный fault-injection в обвязке завершает конкретный тестовый worker после первой непустой порции identity, принятой ASGI send. Если порция больше 64 КиБ, обвязка делит её в этой пробе. После перезапуска выполнен новый запрос. Само завершение процесса подтверждается только событием identity-worker-event.json.

## Заголовки реальных закрытых маршрутов

| Запрос | HTTP | Cache-Control | Vary | Кодирование | Content-Length | Прочитано на проводе, Б |
| --- | --- | --- | --- | --- | --- | --- |
| fast | 200 | private, no-store | Accept-Encoding | gzip | 397 | 397 |
| card | 200 | private, no-store | Accept-Encoding | gzip | 4898 | 4898 |
| wh | 200 | private, no-store | Accept-Encoding | gzip | 3213 | 3213 |
| history | 200 | private, no-store | Accept-Encoding | gzip | 2009 | 2009 |
| target | 200 | private, no-store | Accept-Encoding | gzip | 1436 | 1436 |
| profit | 200 | private, no-store | Accept-Encoding | gzip | 15625 | 15625 |
| settings | 200 | private, no-store | Accept-Encoding | identity | 4 | 4 |
| tariffs | 200 | private, no-store | Accept-Encoding | gzip | 570870 | 570870 |
| analytics | 200 | private, no-store | не задан | identity | 6725051 | 6725051 |
| xlsx | 200 | private, no-store | не задан | identity | 91967 | 91967 |
| full | 200 | private, no-store | Accept-Encoding | gzip | 1167404 | 1167404 |
| light | 200 | private, no-store | Accept-Encoding | gzip | 176316 | 176316 |
| standard | 200 | private, no-store | Accept-Encoding | gzip | 1167406 | 1167406 |

Прокси-кеш в конфигурации отсутствовал. При декомпрессии ровно одного слоя gzip клиент получил полный JSON, совпадающий с identity в отдельном 90-дневном испытании. Content-Length относится к выбранному HTTP-представлению.

## Прерывание чтения клиентом

| Событие | HTTP | Прочитано, Б | Объявлено, Б | Итог |
| --- | --- | --- | --- | --- |
| Клиент закрыл поток | 200 | 65536 | 158589740 | да |
| Следующий запрос gzip | 200 | 5970681 | — | завершён |

При включённом proxy buffering момент закрытия браузерного соединения и момент окончания upstream-выдачи могут различаться.
