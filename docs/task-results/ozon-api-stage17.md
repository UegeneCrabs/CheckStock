# Этап 17. Конкурентное выполнение Ozon

Изменения подготовлены для `codex/ozon-calculator` на рабочем дереве `CheckStock-ozon-calculator`. Проверка обратного применения патча этапа 16 подтвердила базовый срез. Diff этапа 17 начинается с этого рабочего дерева, включая принятые локальные изменения.

[Архитектура и граф ресурсов](ozon-concurrency-architecture-stage17.md) · [Нагрузочные испытания и сценарии](ozon-concurrency-benchmarks-stage17.md) · [Event loop](ozon-event-loop-stage17.md) · [PostgreSQL-пул](ozon-postgresql-pool-stage17.md) · [Workers](ozon-worker-capacity-stage17.md) · [Профиль](ozon-profile-stage17.json) · [Diff](ozon-api-stage17.patch)

## Результаты

<!-- stage17-main-results -->
- Время группы из десяти разных холодных периодов, медиана **60 282,7 → 35 075,8 мс**. Ориентир координатора — сокращение времени на 20%. Контрольный повтор BA дал 33 682,1 → 33 598,9 мс. Воспроизводимый выигрыш в 20% для десяти периодов пока не подтверждён.
- Адресная карточка за очередью полного отчёта, p95 **58 721,7 → 231,7 мс**. Готовая карточка, медиана **14,2 → 8,6 мс**.
- Быстрые GET в длинной смешанной серии, p95 **1 022,8 → 679,7 мс**. Ориентир координатора — до 100 мс.
- Тела HTTP в основной серии совпали в **342 из 342** парах, статусы разошлись в 0. Дополнительный парный сценарий аналитики и поставок: 7 из 7 тел.
- SQLite **101**, PostgreSQL **47** тестов. Совпадающий SHA-256 OpenAPI 427dfd2b57f015c66afcc6a5d39b3c588accea403695cb69d5f23a04ed37e7e0.
- Финансовая проверка выполнена 4 раза, по 5265 дневных расчётов. Совпадающие хеши и суммы приведены в профиле.
- Ruff прошёл для изменённых исходников, тестов и сценариев. Общая проверка app сохранила одну диагностику I001 и 16 файлов с замечаниями форматирования. mypy app: 3190 → 3190 диагностик. Состав диагностик совпал.
<!-- /stage17-main-results -->

Короткие адресные сборки выделены в отдельную полосу. Полный и облегчённый отчёт, общий Target Price, длинные периоды, Unit Profit, аналитика, агентские отчёты и XLSX имеют согласованный тяжёлый допуск. Один ключ готового отчёта занимает слот после объединения ожидающих клиентов. Авторизация и проверка ревизии предшествуют HIT. Стандартное обновление в фоне пользуется тем же допуском.

Блокирующие компоненты разделены на обработку Python, ожидание PostgreSQL, ожидающий Flight, допуск, подготовку JSON и gzip. Модели Compose и Enrich строятся кооперативно. SQL-данные отделены от их CPU-преобразований там, где это безопасно. Снимки поставок получают payload небольшими парами, затем проверяют версию каждого подготовленного снимка. Тяжёлый слот не нужен быстрым GET и внешним справочникам.

## Настройка и откат

- `CHECKSTOCK_OZON_LIST_CACHE_BUILD_SLOTS` управляет тяжёлой полосой, `CHECKSTOCK_OZON_ADDRESSED_SLOTS` управляет адресной. Ноль адресных слотов возвращает общую очередь. `CHECKSTOCK_OZON_ADDRESSED_QUEUE` ограничивает число ожидающих адресных сборок.
- `CHECKSTOCK_OZON_REPORT_YIELD_MS=0` выключает кооперативные уступки. `CHECKSTOCK_OZON_REPORT_THREADED_JSON` выбирает место сериализации крупного JSON. Параметры применяются после перезапуска каждого процесса.
- Переключатели кешей продолжают управлять хранением ответов. Допуск и ревизии сохраняются при отключении кешируемого пути. Для полного отката из корня рабочего дерева сначала выполните `git apply --reverse --check docs/task-results/ozon-api-stage17.patch`, затем ту же команду без `--check`. Патч охватывает исходники, тесты и документы этапа 17.
- Настройки пула и его исходные значения перечислены в отдельном отчёте. Настройки production в проверке не применялись. [PostgreSQL-пул](ozon-postgresql-pool-stage17.md).

## Изменённые файлы

<!-- stage17-file-list -->
- `app/agents/ozon_reports.py`
- `app/application/json_representation.py`
- `app/application/loading_cache.py`
- `app/application/ozon_products_cache.py`
- `app/application/ozon_report_work.py`
- `app/config.py`
- `app/core/constants.py`
- `app/infrastructure/async_commissions_repository.py`
- `app/infrastructure/async_database.py`
- `app/infrastructure/async_prices_repository.py`
- `app/infrastructure/async_resources.py`
- `app/infrastructure/inbound_read_repository.py`
- `app/infrastructure/ozon_economics_repository.py`
- `app/infrastructure/ozon_list_cache.py`
- `app/ozon/async_categories.py`
- `app/ozon/reference_cache.py`
- `app/web/ozon_cached_response.py`
- `app/web/routers/ozon_analytics.py`
- `app/web/routers/ozon_economics.py`
- `app/web/routers/ozon_reports.py`
- `tests/web/test_ozon_full_cache.py`
- `tests/web/test_ozon_target_price.py`
- `app/infrastructure/async_logistics_repository.py`
- `app/infrastructure/async_storage_repository.py`
- `tests/web/test_ozon_gzip_app.py`
- `tests/web/test_ozon_product_list.py`
- `docs/README.md`
- `docs/llm-wiki.md`
- `docs/task-results/ozon-api-stage17.md`
- `docs/task-results/ozon-api-stage17.patch`
- `docs/task-results/ozon-concurrency-architecture-stage17.md`
- `docs/task-results/ozon-concurrency-benchmarks-stage17.md`
- `docs/task-results/ozon-event-loop-stage17.md`
- `docs/task-results/ozon-postgresql-pool-stage17.md`
- `docs/task-results/ozon-profile-stage17.json`
- `docs/task-results/ozon-stage17-fixture.py`
- `docs/task-results/ozon-stage17-http.py`
- `docs/task-results/ozon-stage17-pool-probe.py`
- `docs/task-results/ozon-worker-capacity-stage17.md`
<!-- /stage17-file-list -->

## Ограничения

Локальный нагрузочный стенд использует одну тестовую БД и подставной Seller API. Профиль отделяет фактическую очередь пула PostgreSQL от интервала драйвера. Драйверный интервал включает серверное выполнение, передачу и буферизацию результата. Для крупных DTO остаются непрерывные участки Pydantic-сериализации, legacy-кода, SQL-декодирования и GC. Тяжёлые очереди защищают ресурсы, поэтому p95 самого дорогого клиента зависит от интенсивности и длины периода.

Сохраняются предыдущие ограничения больших отчётов за 35 и 90 дней, непроверенный полный период 366 дней, общая ревизия магазина и прямые History и Unit Profit. В этапе 18 остаются формат и вес больших тел, политика кеширования этих двух отчётов и дальнейшее уточнение групп ревизий. Этап 17 останавливается после передачи результатов координатору.
