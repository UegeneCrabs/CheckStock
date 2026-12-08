# Исходные замеры API юнит-экономики Ozon · 2 декабря 2026

[Маршруты, кеширование и включение диагностики](../ozon-api-profiling.md) · [Фактически выполненный SQL](ozon-api-sql.md).

Windows, Uvicorn, один процесс, SQLAlchemy + SQLite. Использована консистентная копия локальной БД размером 2 616 168 448 байт. В полном списке 816 товаров, в магазине trusthome — 109. Для детализации использован артикул 5502433309. Четыре независимых запуска сервера, по одному первому запросу и пять повторов остальных сценариев в каждом. Холодный означает пустой кеш отчёта в процессе; файловый кеш ОС не очищался. Запросы прошли авторизацию временной локальной сессией. Фоновые задания отключены, маркер прогрева пуст. Тест использует curl, часы приложения и клиента независимы.

## HTTP

Времена в мс, в каждой ячейке медиана / p95 (nearest rank). Для четырёх холодных запросов указан только p50. Передача — от первого байта до конца чтения клиентом. HTTP-объём включает тело и заголовки ответа, без заголовков запроса, TCP и TLS. Для curl установлен Accept-Encoding: gzip, кроме явного сравнения identity. Во всех 264 запросах HTTP 200. Число повторов SQL не включает первое исполнение.

| Сценарий | N | Сервер | TTFB | Передача | Всего у клиента | Тело, Б | HTTP, Б | Кодирование | Кеш | SQL / повторы |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Все магазины, первая сборка | 4 | 3155,66 / — | 3165,53 / — | 0,56 / — | 3166,52 / — | 798305 | 798563 | gzip | MISS | 98 / 14 |
| Все магазины, кеш, gzip | 20 | 5,10 / 5,83 | 5,52 / 17,66 | 0,43 / 0,54 | 5,96 / 19,25 | 798305 | 798563 | gzip | HIT | 2 / 0 |
| Все магазины, кеш, identity | 20 | 7,75 / 8,43 | 5,47 / 6,02 | 10,00 / 12,23 | 15,79 / 17,68 | 25106757 | 25106993 | identity | HIT | 2 / 0 |
| Все магазины, 20–26 ноября | 20 | 3200,60 / 3258,65 | 3198,18 / 3266,89 | 11,69 / 13,93 | 3210,34 / 3278,74 | 25106757 | 25106970 | identity | BYPASS | 98 / 14 |
| Один магазин | 20 | 638,71 / 662,25 | 638,49 / 662,26 | 1,63 / 2,31 | 640,71 / 663,78 | 3355426 | 3355638 | identity | BYPASS | 38 / 4 |
| Один артикул | 20 | 272,84 / 282,98 | 273,42 / 288,82 | 0,17 / 0,21 | 273,61 / 289,00 | 31399 | 31609 | identity | BYPASS | 38 / 4 |
| Склады | 20 | 19,10 / 51,21 | 19,75 / 51,77 | 0,14 / 0,35 | 19,88 / 51,91 | 1516 | 1725 | identity | HIT, MISS | 12–13 / 0 |
| История, 14 дней | 20 | 62,72 / 66,92 | 63,23 / 67,46 | 0,16 / 0,21 | 63,38 / 67,63 | 16400 | 16610 | identity | — | 17 / 0 |
| Параллельно · detail | 20 | 524,90 / 828,27 | 526,45 / 829,61 | 0,20 / 0,23 | 526,67 / 829,87 | 31399 | 31609 | identity | BYPASS | 38 / 4 |
| Параллельно · history | 20 | 169,00 / 274,20 | 169,62 / 275,44 | 0,25 / 0,33 | 169,86 / 275,69 | 16400 | 16610 | identity | — | 17 / 0 |
| Параллельно · warehouses | 20 | 81,60 / 126,71 | 82,24 / 129,34 | 0,23 / 0,44 | 82,45 / 129,59 | 1516 | 1725 | identity | HIT | 12 / 0 |
| Параллельно · cabinet | 20 | 39,49 / 86,94 | 40,72 / 87,90 | 0,25 / 0,76 | 41,14 / 88,32 | 1057 | 1266 | identity | — | 3 / 0 |
| Параллельно · chart_settings | 20 | 35,88 / 83,27 | 37,18 / 84,71 | 0,27 / 0,70 | 37,88 / 85,41 | 4 | 210 | identity | — | 3 / 0 |
| Параллельно · target | 20 | 835,81 / 896,39 | 845,94 / 934,37 | 0,18 / 0,21 | 846,12 / 934,43 | 2716 | 2925 | identity | — | 47 / 7 |

Все шесть блоков одновременно: 858,00 / 946,08 мс от старта пула клиента до последнего ответа (20 групп). HTTP-ответы в сумме 54345 Б. Это модель параллельного открытия основных блоков одной карточки. Она не включает отрисовку, скачивание статики, вызовы живого Ozon и десять одновременных менеджеров.

Полный ответ списка — 25 106 757 Б JSON и 798 305 Б gzip: в 31,45 раза меньше. Для тёплого identity передаётся готовая несжатая копия. Для фильтрованных ответов контроль заголовка и счётчик тела подтверждают identity. Одинаковый размер стандартного и выбранного периодов получен на этой копии; SHA-256 двух ответов различается.

## На что уходит время

Пять самых долгих измеренных прикладных операций холодного списка, если исключить охватывающие их вызовы, инфраструктурные обёртки и суммарный SQL. Время вызова репозитория включает его собственные ожидания и обработку данных.

- Сборка моделей по товарам, включая рекламные показатели — **1138,04 мс** (`products.compose`).
- Последние начисления за хранение и преобразование результата — **222,98 мс** (`async_storage_repository.AsyncStorageRepository.latest`).
- Дополнение моделей товаров расчётными показателями — **198,21 мс** (`products.enrich`).
- Снимки поставок и складов — **162,80 мс** (`inbound_read_repository.InboundReadRepository.snapshots`).
- Обработка диагностических сообщений товара — **150,69 мс** (`ozon_products_report.journal_product_issues`).

Основные этапы, медиана мс. «—» означает отсутствие наблюдаемого вызова, 0,00 — измеренное нулевое или округлённое время. Вложенные этапы и суммы SQL пересекаются; эти строки нельзя складывать.

| Этап | Все магазины, первая сборка | Все магазины, кеш, gzip | Все магазины, 20–26 ноября | Один магазин | Один артикул |
| --- | --- | --- | --- | --- | --- |
| `engine.AsyncConnection.start` | 29,61 | 0,00 | 29,90 | 17,97 | 16,87 |
| `engine.AsyncConnection.execute` | 571,08 | — | 556,17 | 237,87 | 168,50 |
| `async_orders_repository.AsyncOrdersRepository.days` | 42,83 | — | 42,52 | 9,96 | 9,79 |
| `async_turnover_repository.AsyncTurnoverRepository.load` | 37,59 | — | 31,06 | 82,81 | 12,32 |
| `inbound_read_repository.InboundReadRepository.snapshots` | 162,80 | — | 159,14 | 27,58 | 28,14 |
| `database.DatabaseResult.fetchall` | 7,45 | — | 7,97 | 0,99 | 1,01 |
| `ozon.load_products` | 70,08 | — | 69,85 | 11,70 | 10,49 |
| `ozon_economics_repository.base_products` | 113,71 | — | 113,35 | 17,54 | 10,71 |
| `async_read_models.AsyncReadModels.read` | 117,06 | — | 116,75 | 20,13 | 13,41 |
| `ozon_article_reports.read_article_reports` | 0,11 | — | 0,09 | 0,09 | 0,09 |
| `async_advertising_repository.AsyncAdvertisingRepository.overlapping` | 5,19 | — | 5,05 | 3,87 | 3,89 |
| `ozon_article_reports.article_advertising_history` | 5,33 | — | 5,20 | 3,99 | 4,02 |
| `advertising.indexes` | 1,70 | — | 1,64 | 0,26 | 0,27 |
| `async_prices_repository.AsyncPricesRepository.load` | 30,10 | — | 29,22 | 7,12 | 7,51 |
| `async_commissions_repository.AsyncCommissionsRepository.load` | 11,54 | — | 11,65 | 4,71 | 4,93 |
| `async_logistics_repository.AsyncLogisticsRepository.latest` | 32,87 | — | 32,61 | 15,51 | 15,34 |
| `async_storage_repository.AsyncStorageRepository.latest` | 222,98 | — | 84,37 | 40,22 | 40,65 |
| `ozon_cabinet_repository.OzonCabinetRepository.settings` | 5,31 | — | 4,87 | 4,09 | 4,09 |
| `ozon_cabinet_repository.OzonCabinetRepository.buyouts` | 11,02 | — | 8,06 | 5,31 | 5,32 |
| `ozon_cabinet_repository.OzonCabinetRepository.product_goals` | 4,47 | — | 3,67 | 3,56 | 3,61 |
| `products.compose` | 1138,04 | — | 1148,95 | 98,43 | 1,30 |
| `ozon_calendar_repository.OzonCalendarRepository.apply` | 26,80 | — | 26,78 | 25,73 | 25,61 |
| `ozon_margin_repository.OzonMarginRepository.history` | 4,85 | — | 4,83 | 4,51 | 3,98 |
| `products.enrich` | 198,21 | — | 196,75 | 27,45 | 0,38 |
| `async_orders_repository.AsyncOrdersRepository.fbo_locality` | 71,96 | — | 68,58 | 10,47 | 9,81 |
| `ozon_economics_repository.OzonEconomicsRepository.products` | 2574,23 | — | 2580,52 | 586,86 | 264,33 |
| `ozon_products_report.journal_product_issues` | 150,69 | — | 17,94 | 2,53 | 0,12 |
| `ozon_products_report.load_products` | 2737,81 | — | 2610,87 | 591,60 | 267,06 |
| `type_adapter.TypeAdapter.dump_json` | 146,55 | 0,00 | 558,10 | 36,43 | 0,47 |
| `gzip.compress` | 145,78 | 0,00 | 0,00 | 0,00 | 0,00 |
| `ozon_products_cache.OzonProductsCache._build` | 3059,78 | — | — | — | — |
| `ozon_products_cache.OzonProductsCache.get` | 3059,81 | 0,01 | — | — | — |
| `external.http` | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 |
| `pathlib.Path.read_text` | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 |
| `pathlib.Path.read_bytes` | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 |
| `file.tokens` | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 |
| `responses.JSONResponse.render` | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 |
| `v2.ModelField.serialize_json` | — | — | 558,11 | 36,44 | 0,48 |

Суммарные времена по ручкам (медианы, мс). Driver измеряет вызовы курсора, connect — получение/открытие SQLAlchemy async-соединений вместе с внутренней работой. Чистое ожидание очереди пула недоступно. Файлы БД читаются драйвером, время не входит в file_read.

| Сценарий | SQL | connect | JSON | gzip | Внешний HTTP | Чтение файлов |
| --- | --- | --- | --- | --- | --- | --- |
| Все магазины, первая сборка | 572,63 | 29,61 | 146,55 | 145,78 | 0,00 | 0,00 |
| Все магазины, кеш, gzip | 1,58 | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 |
| Все магазины, кеш, identity | 1,54 | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 |
| Все магазины, 20–26 ноября | 571,23 | 29,90 | 558,10 | 0,00 | 0,00 | 0,00 |
| Один магазин | 238,83 | 17,97 | 36,43 | 0,00 | 0,00 | 0,00 |
| Один артикул | 169,30 | 16,87 | 0,47 | 0,00 | 0,00 | 0,00 |
| Склады | 8,67 | 1,93 | 0,03 | 0,00 | 0,00 | 0,00 |
| История, 14 дней | 37,03 | 5,33 | 0,08 | 0,00 | 0,00 | 0,00 |
| Параллельно · detail | 378,61 | 44,14 | 0,47 | 0,00 | 0,00 | 0,00 |
| Параллельно · history | 104,40 | 19,15 | 0,07 | 0,00 | 0,00 | 0,00 |
| Параллельно · warehouses | 41,67 | 8,13 | 0,03 | 0,00 | 0,00 | 0,00 |
| Параллельно · cabinet | 18,28 | 5,58 | 0,04 | 0,00 | 0,00 | 0,00 |
| Параллельно · chart_settings | 16,28 | 5,31 | 0,01 | 0,00 | 0,00 | 0,00 |
| Параллельно · target | 416,55 | 34,06 | 0,07 | 0,00 | 0,00 | 0,00 |

## Контроль без диагностики

Тот же снимок, отдельный запуск с CHECKSTOCK_PROFILE_HTTP=0, холодный запрос и по два повтора. В журнале 0 событий http_profile. Размер выборки мал для оценки точной величины накладных расходов; сравнение включает естественный разброс времени.

| Сценарий | N, выкл. | Клиент p50 выкл., мс | Клиент p50 вкл., мс |
| --- | --- | --- | --- |
| Все магазины, первая сборка | 1 | 3205,87 | 3166,52 |
| Все магазины, кеш, gzip | 2 | 6,34 | 5,96 |
| Все магазины, 20–26 ноября | 2 | 3175,87 | 3210,34 |
| Один магазин | 2 | 580,82 | 640,71 |
| Один артикул | 2 | 325,52 | 273,61 |
| Склады | 2 | 35,51 | 19,88 |
| История, 14 дней | 2 | 62,55 | 63,38 |

## Что подтверждено и где проходит граница замера

- Два справочника каталога повторяются в рамках одного HTTP-запроса с теми же bind-параметрами. Для списка всех магазинов это 14 повторных вызовов. У карточки обнаружены также повторные чтения дней заказов и дней источников. Количество повторов, SQL и таблицы приведены в приложении.
- Для одного артикула запрос возвращает 31 399 Б, но исполняет столько же SQL, сколько список магазина. Код передаёт части репозиториев весь магазин, что подтверждают запросы без предиката по артикулу; отдельные чтения действительно адресные. Количество обработанных строк каждой выборки не инструментировалось.
- Отчёт целей при открытии карточки также проходит через экономику магазина. Обработчик применяет фильтр артикула позднее. Интервалы одинаковых запросов из разных HTTP-запросов не суммировались как дубли внутри одного запроса.
- Без файла новых рекламных таблиц проверен путь чтения сохранённых источников основной базы. Влияние заполненной дополнительной базы, PostgreSQL, нескольких воркеров, nginx, TLS и внешнего канала в эти цифры не входит. Внешние вызовы Seller/Performance зависят от ключей и состояния кешей; реальные расходы по времени таких вызовов на стенде не измерялись.
- Обмен между клиентом и сервером происходил по loopback. Наблюдавшиеся ранее пользователем 25–30 с TTFB или передачи здесь не воспроизведены. Для сравнения со стендом необходим один и тот же Request ID в журнале приложения и сетевой трассе клиента.


## Проверки

- На одной копии данных сравнили исходный коммит и инструментированную версию обычными HTTP-запросами. SHA-256 несжатых тел, статус и размер совпали для шести сценариев: список, нестандартный период, магазин, артикул, склады и история. Сжатое тело перед сравнением распаковывалось.
- Схема OpenAPI исходной и изменённой версий совпадает побайтно после сортировки ключей: 285 путей, SHA-256 `598de41430a0735043232b689a0c9dffc71256c563e443f1cf8bfebc3d264f3a`.
- На временной SQLite проверены изоляция 10 параллельных профилей, одинаковые и разные параметры, SQL с ошибкой, прямое чтение рекламного SQLite, снятие listeners и отсутствие двойного счёта при двух lifespan.
- Проверены HIT, MISS, STALE и BYPASS, единственная сборка и фоновое обновление, совпадение gzip с исходным JSON, изоляция фоновой задачи, подсчёт потокового тела, ошибка до заголовков, маскирование пути и привязка клиентской строки к серверному событию.
- Ruff check и format --check прошли для всех 19 затронутых Python-файлов. Целевой mypy прошёл для четырёх новых модулей. Полный mypy (183 файла) на обеих версиях выдаёт одну и ту же ошибку типов Row / RowMapping в `app/infrastructure/ozon_history_repository.py:155`. В этом снимке ветки нет каталога tests; контракт и поведение проверены описанными отдельными сценариями.

## Изменённые и созданные файлы

- Изменён — `app/config.py`.
- Изменён — `app/main.py`.
- Изменён — `app/core/constants.py`.
- Создан — `app/core/request_profile.py`.
- Создан — `app/infrastructure/profiling.py`.
- Создан — `app/web/request_profile.py`.
- Изменён — `app/web/middleware.py`.
- Изменён — `app/web/routers/ozon_economics.py`.
- Изменён — `app/application/ozon_products_cache.py`.
- Изменён — `app/application/ozon_promotions.py`.
- Изменён — `app/infrastructure/ozon_warehouse_repository.py`.
- Изменён — `app/ozon/async_related.py`.
- Изменён — `app/ozon/async_categories.py`.
- Изменён — `app/infrastructure/async_resources.py`.
- Изменён — `app/infrastructure/async_http.py`.
- Изменён — `app/ozon/tokens.py`.
- Изменён — `app/infrastructure/ozon_economics_repository.py`.
- Изменён — `app/infrastructure/ozon_article_reports.py`.
- Изменён — `deploy/docker-compose.yml`.
- Создан — `scripts/ops/ozon_http_benchmark.py`.
- Создан — `docs/ozon-api-profiling.md`.
- Создан — `docs/task-results/ozon-api-baseline.md`.
- Создан — `docs/task-results/ozon-api-sql.md`.
- Изменён — `docs/README.md`.
- Изменён — `docs/llm-wiki.md`.

## Изученные файлы

Помимо затронутых файлов выше, в аудит вошли следующие исходники и конфигурация. Пути внутри каждой строки отсчитываются от указанного каталога.

- **Маршруты и авторизация** (`app/web/routers/`): `ozon_economics.py`, `ozon_analytics.py`, `ozon_reports.py`, `ozon_prices.py`, `ui.py`, `product_comments.py`.
- **Сервисы** (`app/application/`): `ozon_products_cache.py`, `ozon_promotions.py`, `ozon_cabinet.py`, `ozon_history.py`, `ozon_warehouses.py`, `ozon_related.py`, `ozon_tariffs.py`, `ozon_reports.py`, `ozon_price_changes.py`.
- **Репозитории и чтение** (`app/infrastructure/`): `database.py`, `async_database.py`, `async_resources.py`, `async_read_models.py`, `async_turnover_repository.py`, `async_orders_repository.py`, `async_catalog_repository.py`, `async_advertising_repository.py`, `async_prices_repository.py`, `async_commissions_repository.py`, `async_logistics_repository.py`, `async_storage_repository.py`, `inbound_read_repository.py`, `ozon_products_report.py`, `ozon_economics_repository.py`, `ozon_warehouse_repository.py`, `ozon_history_repository.py`, `ozon_article_reports.py`, `ozon_reports_repository.py`, `ozon_cabinet_repository.py`, `ozon_calendar_repository.py`, `ozon_margin_repository.py`, `ozon_price_changes_repository.py`, `ozon_tariff_catalog.py`.
- **Контракты и расчёт** (`app/`): `dto/ozon_economics.py`, `dto/ozon_reports.py`, `economics/ozon.py`, `economics/ozon_price_calculator.py`.
- **Клиенты** (`app/ozon/`): `async_api.py`, `async_categories.py`, `async_related.py`, `async_promotions.py`, `async_price_changes.py`, `tokens.py`.
- **Открытие страницы и карточки** (`static/`): `common/ui.js`, `economics/shared/dashboard.js`, `economics/shared/product-comments.js`, `economics/ozon/page.js`, `economics/ozon/history.js`, `economics/ozon/categories.js`, `economics/ozon/calculator.js`, `economics/ozon/price-save.js`, `economics/ozon/prices.js`, `economics/ozon/related.js`, `economics/ozon/warehouses.js`, `economics/ozon/promotions.js`, `economics/ozon/promotion-table.js`.
- **Запуск, диагностика и проект** (`./`): `app/container.py`, `app/core/logging_config.py`, `app/jobs/background.py`, `app/web/client_page.py`, `deploy/Dockerfile`, `deploy/docker-compose.yml`, `deploy/nginx/checkstock-ui.conf`, `pyproject.toml`, `docs/llm-wiki.md`, `docs/README.md`, `AGENTS.md`.
