# Восстановление после отказов

| Контроль | Фаза | HTTP / ошибка | Время, мс |
| --- | --- | --- | --- |
| failure-inactive | revoked | 401 | — |
| failure-inactive | reactivated | 303 | 222,2 |
| failure-change | reference | 200 | 410,28 |
| failure-change | prior | 200 | 1752,8 |
| failure-change | following_day | 200 | 312,25 |
| failure-change | day_independence | 200 | 16,9 |
| failure-change | back | 200 | 20,84 |
| failure-sidecar | prior | 200 | 26,29 |
| failure-sidecar | ads_as_directory | 200 | 411,99 |
| failure-sidecar | fast_during | 200 | 28,88 |
| failure-sidecar | restored | 200 | 518,6 |
| failure-seller | seller_offline | 200 | 991,96 |
| failure-seller | fast_during | 200 | 23,25 |
| failure-seller | preview_timeout | 200 | — |
| failure-seller | after | 200 | 22,94 |
| failure-pg | prior | 200 | 22,56 |
| failure-pg | refused_connections | 500 | 234,12 |
| failure-pg | reopen | 200 | 264,43 |
| failure-pg | reopen_card | 200 | 2521,97 |
| failure-preview-off | flag_closed | 404 | 196,24 |
| failure-preview-off | context | 200 | 483,72 |

| Изменение цены через MockTransport | Состояния и количество вызовов записи |
| --- | --- |
| expires | {"check": [200, "expired"], "confirm": [200, "expired"], "external_writes": 0, "observed": null, "preview": "prepared", "repeat": [200, "expired"]} |
| changed | {"check": [200, "changed"], "confirm": [200, "checking"], "external_writes": 0, "observed": null, "preview": "prepared", "repeat": [200, "changed"]} |
| timeout | {"error": "ReadTimeout", "preview": "prepared"} |
| fail | {"error": "ReadTimeout", "preview": "prepared"} |
| concurrent | {"check": [200, "succeeded"], "confirm": [[200, "checking"], [409, null]], "external_writes": 1, "observed": null, "preview": "prepared", "repeat": [200, "succeeded"]} |
| different_uuid | {"check": [200, "succeeded"], "confirm": [[200, "checking"], [409, null]], "external_writes": 1, "observed": null, "preview": "prepared", "repeat": [200, "succeeded"]} |
| unknown | {"check": [200, "uncertain"], "confirm": [200, "checking"], "external_writes": 1, "observed": null, "preview": "prepared", "repeat": [200, "uncertain"]} |
| crash | {"after_restart_confirm": [200, "sending"], "check": [200, "uncertain"], "external_writes": 1, "inflight_external": 1, "preview": "prepared"} |

Во всех контейнерах замкнутое сетевое пространство, внешний Seller API недоступен. Контрактные тесты использовали MockTransport. Подтверждение плана, повтор того же UUID, проверка и доступ другого владельца проверялись отдельно через TLS. Для разных UUID смотрите число обращений на товар и наблюдаемое состояние каждой заявки. Сгенерированный новый UUID не является универсальным ключом идемпотентности.

Полная остановка отдельного PostgreSQL и повторное чтение с той же сессией — {"before": {"json": true, "ms": 241.39, "status": 200}, "restored": {"json": true, "ms": 65.72, "status": 200}, "stopped": {"json": false, "ms": 56.9, "status": 500}}. Для большой копии отдельно блокировались новые подключения только к тестовой БД, завершались старые подключения и проверялось восстановление пула. Настоящее завершение процесса Uvicorn — {"initial": [8, 9], "signal": "SIGKILL", "terminated": 1, "victim": 8}.

Проверки смены дня, запоздалого результата, отмены ожидания, прекращения обновлений маркера и верхней границы возраста стандартного отчёта включены в существующие регрессии. На стенде отдельно переключается время бизнес-источников; часы ОС и срок авторизации остаются реальными. Физический сбой диска и авария всего сервера отдельно не моделировались. Длительности фоновых обновлений и освобождение соединений относятся только к измеренному окну.

Исход при Check требует сверки с текущей ценой. После неопределённого ответа или аварии запрещено автоматически создавать новый план и посылать цену повторно. Сначала проверить существующий UUID и фактическую цену. Расхождение в сумме или нарушении владельца блокирует выпуск.

[Машинный профиль](ozon-profile-stage20.json) · [Измерения и сценарии](ozon-stage20-evidence.zip)

Повторные HTTP-запросы после завершения worker — {"card/first": {"200": 1}, "card/repeat": {"200": 2}, "fast/first": {"200": 1}, "fast/repeat": {"200": 2}}. Выдача крупного тела, если её не удалось начать, не подтверждается этим тестом.

## Повторная проверка внешнего таймаута

| Сценарий | Результат при клиентском бюджете 95 с |
| --- | --- |
| timeout | {"external_writes": 0, "issue": "unavailable", "preview": "prepared", "state": "blocked"} |
| fail | {"external_writes": 0, "issue": "unavailable", "preview": "prepared", "state": "blocked"} |
| concurrent | {"check": [200, "succeeded"], "confirm": [[200, "checking"], [409, null]], "external_writes": 1, "observed": "succeeded", "preview": "prepared", "repeat": [200, "succeeded"]} |

Здесь увеличен только бюджет клиента диагностической пробы. Код сервера, таймауты приложения и nginx прежние. Получение истории использует GET /prices с store и article.

## Остановка издателя и максимальный возраст

| Фаза | HTTP | Клиент, мс | SQL | Кеш | SHA (начало) |
| --- | --- | --- | --- | --- | --- |
| initial | 200 | 17243,94 | 3 | {"products": "WAIT"} | 49f5d1d179ab03 |
| immediate | 200 | 178,98 | 3 | {"products": "HIT"} | 49f5d1d179ab03 |
| over_hard_age_12s | 200 | 17160,33 | 41 | {"products": "MISS"} | 49f5d1d179ab03 |
| again | 200 | 176,34 | 3 | {"products": "HIT"} | 49f5d1d179ab03 |

Проверен HTTP-маршрут без параметров. Ускоренная настройка hard age — 12 с, TTL — 1 800 с. Маркер остался прежним — True. Значение по умолчанию в коде — 3 600 с. Это испытание ветки максимального возраста с коротким лимитом. Часовая выдержка с настройкой по умолчанию отдельно не проводилась.

## Ошибка PostgreSQL при смешанной нагрузке

Облегчённый список товаров один раз вернул HTTP 500. В приложении зарегистрирован asyncpg.exceptions.DiskFullError. За те же секунды PostgreSQL сообщил, что не смог расширить сегмент общей памяти. Контейнеру БД выделено 64 МиБ /dev/shm. Клиентский запрос и лог приложения связаны по ID, лог БД сверялся по времени.

Перед повторной приёмкой подобрать размер /dev/shm PostgreSQL под измеренную параллельность и квоту памяти, повторить полчаса с двумя workers и три холодных отчёта одновременно. Настройки рабочего сайта и глобальные лимиты PostgreSQL по результатам эксперимента не изменялись.
