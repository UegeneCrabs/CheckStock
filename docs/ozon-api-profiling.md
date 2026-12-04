# Профилирование юнит-экономики Ozon

Этап 1, рабочая ветка `codex/ozon-calculator`, база сравнения `a6987f14`. [Результаты измерений](task-results/ozon-api-baseline.md) · [Фактически выполненный SQL](task-results/ozon-api-sql.md).

## Как повторить

1. На изолированном тестовом экземпляре установите переменную процесса `CHECKSTOCK_PROFILE_HTTP=1`, уровень журнала INFO и перезапустите веб-процесс. В PowerShell используйте `$env:CHECKSTOCK_PROFILE_HTTP='1'`. В Compose переменная передаётся сервису `app`; примените её пересозданием этого сервиса в тестовом проекте. Значение по умолчанию — 0. Для отключения верните 0 и перезапустите процесс.
2. Для локального воспроизведения укажите `CHECKSTOCK_DB_PATH` на отдельную консистентную копию SQLite, `CHECKSTOCK_DATABASE_URL` — пустая строка, `CHECKSTOCK_ECONOMICS_PREVIEW_ENABLED=1`, `CHECKSTOCK_DISABLE_BACKGROUND_SYNC=1`. При измерениях без предварительного прогрева оставьте `CHECKSTOCK_OZON_PRODUCTS_CACHE_IMPORT_MARKER` пустым. В данных этого прогона отдельная рекламная SQLite отсутствовала. Для проверки на полноценной копии укажите также её путь через `CHECKSTOCK_OZON_ADVERTISING_DAILY_PATH`.
3. Укажите файл основного журнала в `CHECKSTOCK_LOG_FILE`, запустите `python -m uvicorn app.main:app --host 127.0.0.1 --port 8021 --no-access-log`. Для холодного замера стартуйте отдельный процесс, дождитесь `/readyz` и первым запросите список. Маркер импорта при непустом пути способен заранее прогреть список. Фактическое состояние видно в профиле.
4. В клиентском терминале задайте `OZON_BENCH_SESSION` со значением cookie **тестовой** сессии из обычного входа. Утилита передаёт его локальному curl через stdin. Нужен curl в PATH. Подставьте существующий магазин, артикул, завершённую дату и путь журнала веб-процесса.

```powershell
python -m scripts.ops.ozon_http_benchmark --origin http://127.0.0.1:8021 --store trusthome --article 5502433309 --period-end 2026-11-26 --repeats 20 --profile-log C:/Temp/ozon-profile.log --output C:/Temp/ozon-samples.json
```

5. Файл содержит клиентские измерения `samples` и серверные события `profiles`, связанные по ID. Без `--profile-log` сохраняются только данные клиента. Для тестового PostgreSQL за туннелем используйте loopback-адрес, журнал всех веб-воркеров и отдельную сессию стенда. Для сравнения накладных расходов повторите с выключенным профилированием и без параметра журнала. По окончании удалите переменную сессии.

## Что означает запись

В основном журнале и Loki фильтруйте по `http_profile` и `request_id`. Прежнее событие `request_completed` измеряет время до возврата ответа из middleware. Новый ASGI-наблюдатель дополняет его одним событием запроса, включая передачу тела приложением. Он не распаковывает, не пересобирает и не буферизует ответ.

| Поле | Интерпретация |
|---|---|
| method, route, status, complete | Шаблон зарегистрированного маршрута без параметров и query string. До маршрутизации используется `<unmatched>`. Если исключение вышло к внешней обработке ошибок Starlette, статус по умолчанию 500, complete=false, размер её страницы приложению ещё неизвестен. ID берётся из того же контекста, что и у обычных логов. |
| server_ms, headers_ms | `perf_counter` от входа в ASGI до возврата последнего send тела и до начала отправки заголовков. Время передачи в nginx, TCP, рендер и чтение браузером измеряются клиентом отдельно. |
| sql_count, sql_ms, driver_ms, sidecar_fetch_ms | События SQLAlchemy Engine для sync/async (включая авторизацию, повторные попытки, ошибки драйвера). Каждый вызов курсора/пакет executemany — одна операция. Отдельно прямые запросы рекламной aiosqlite: BEGIN и execute_fetchall. У последних в длительность входит получение строк. sql_ms складывает эти две известные категории. Служебные команды самого DBAPI при создании соединения и произвольный SQL вне этих путей в счётчик не входят. |
| sql, sql_repeats, truncated | На точную форму SQL — число вызовов, сумма, максимум, количество медленнее или равных 100 мс, ошибок и точных повторов после первого. Один ID формы для сверки с каталогом измерений. Для проверки совпадения параметров используется BLAKE2 с новым случайным ключом на каждый запрос. Значения и их отпечатки в лог не передаются. До 256 форм и 4096 сигнатур на запрос, затем детализация ограничена и отмечена truncated. |
| connect_ms, pool_queue_ms | AsyncConnection.start включает подключение или получение из пула, установку контекста, возможный pre-ping. Чистое ожидание места в пуле недоступно и передаётся null. В SQLite используется NullPool. |
| stages_ms | Включающее wall-time указанных функций, в том числе ожидание в event loop. AsyncConnection.execute включает работу SQLAlchemy и возможную буферизацию; DatabaseResult.fetchall покрывает явную материализацию в совместимом слое. Репозиторий также включает преобразование строк в модели. Этапы вложены, суммы нельзя складывать подряд. Два самостоятельных участка products.compose и products.enrich измеряют синхронные вычисления по коллекциям. |
| external_http_ms, file_read_ms | Внешние попытки AsyncHttp, включая неудачные, без ожидания лимитера и пауз повторов. Для файлов отслеживаются Path.read_text/read_bytes и чтение с разбором файла доступов Ozon; это инструментированные границы, а не все системные операции ввода-вывода. Запросы к файлу SQLite относятся к SQL. |
| json_ms, gzip_ms | Фактические TypeAdapter.dump_json и JSONResponse.render, gzip.compress в рабочем потоке. FastAPI ModelField.serialize_json оборачивает TypeAdapter и отдельно в сумму не прибавляется. Валидация DTO и декодирование в браузере сюда не входят. При попадании в кеш повторной сериализации и сжатия списка нет. |
| raw_bytes, gzip_bytes, body_bytes, encoding | Размер готового JSON, известный размер его gzip-копии, фактически переданные ASGI байты и Content-Encoding. Если сжатой копии не было, размер null. Для identity-ответов raw_bytes показывает размер фактического тела любого типа. |
| cache | Статус по каждому участвующему кешу. У основного списка HIT включает запрос, дождавшийся первой сборки другого запроса. Для STALE отражается фактическая ветка таймера. При маркере импорта до публикации другого поколения доступная версия является HIT. Пустой объект — в запросе не наблюдалось решения инструментированного кеша. |
| incomplete_spans | Начатые отслеживаемые функции, которые не завершились обычным возвратом в пределах запроса (например, исключение). Для них не подставляется вымышленная длительность. |

SQLAlchemy listeners включаются на lifespan, снимаются при выходе последнего профилируемого приложения. ContextVar объединяет операции данного запроса, включая run_sync и работу в потоке с перенесённым контекстом. Отделённые задания AsyncResources и таймер обновления не начисляют SQL следующему пользователю. CPython 3.13 `sys.monitoring` включает события только у перечисленных code objects. Если оба разрешённых слота уже заняты инструментами разработчика, SQL и явные замеры продолжаются, в лог пишется `http_profile_stage_monitor_unavailable`; автоматические длительности в таком процессе интерпретировать нельзя. Если в установленной версии библиотеки отсутствует конкретный метод, пишется http_profile_stage_unavailable с его именем. Остальные замеры продолжаются. Профиль не пишет SQL-текст, bind-значения, URL с параметрами, IP, cookie, заголовок Authorization или тела запросов и ответов.

## Какие запросы отправляет страница

В локальном журнале 02.12.2026 в 13:20 МСК после открытия HTML завершились context, templates, комментарии, основной список, затем ещё один GET по тому же пути. В журнале query string отсутствует. По `page.js` и `shared/dashboard.js::fetchProductDetail` второй сценарий передаёт магазин, артикул и период автоматически выбранного товара. После него реально зафиксированы tariffs, history/settings, prices, warehouses, related, category, prices/calculate, calculator/calculate, cabinets/{store}, reports/target-price, promotions и promotions/table. Это порядок завершения в одном открытии. Блоки запускаются независимо, поэтому порядок завершения меняется. При сохранённом выключенном графике history/settings вызывается, а history пропускается; при включении данные загружаются. Фоновая выгрузка рекламы и список для карточки — разные сценарии.

### Карта HTTP

В таблице короткие пути относятся к `/api/unit-economics-1c/ozon`. Каждая цепочка начинается в роутере `ozon_economics`, если не указан другой. Для сессионных API к указанному источнику добавляется обычная проверка сессии и пользователя в SQL.

| Метод и путь | Когда | Сервис → репозиторий → источник |
|---|---|---|
| GET /sales/unit-economics-1c/ozon | Старт | page → client_page → layout, header и HTML-шаблон с диска; исторический параметр data=1 делегирует основному отчёту |
| GET /api/ui/context | Старт | ui.context → IntegrationRepository.alerts → SQL статусов источников, доступы → DTO |
| GET /api/ui/templates | Старт | ui.templates → load_client_templates → фрагменты HTML с диска, LRU |
| GET /api/unit-economics-1c/product-comments/OZON | Таблица | product_comments → ProductCommentsRepository.load → SQL комментариев доступных магазинов |
| PUT тот же путь; POST /import | Редактирование/импорт комментариев | ProductCommentsRepository.save/import_missing → SQL |
| GET без суффикса | Список, магазин, период | products → OzonProductsCache либо load_products → OzonEconomicsRepository.products → оборот и дни заказов, снимки поставок, каталог, штрихкоды, алиасы, остатки, репутация, реклама, цены, комиссии, логистика, хранение, кабинет, маржа, календарь → SQL, опциональный рекламный SQLite и журнал |
| GET без суффикса с store и article | Автооткрытие и смена артикула | Та же цепочка без кеша списка → OzonProductDetail. При недостающем объёме возможен Seller API атрибутов товара |
| GET /warehouses | Карточка | OzonWarehouseService.read → OzonWarehouseRepository.load/inbound + AsyncOrdersRepository.days → складские остатки, строки заказов, товары в поставках, каталог, ФФ, контроль полноты в SQL |
| GET /history/settings; PUT /history/settings | Открытие графика, сохранение предпочтений | OzonHistoryService → OzonHistoryRepository → ozon_history_chart_settings по ID пользователя |
| GET /history | График включён, смена артикула/периода | OzonHistoryService.history → OzonHistoryRepository.load → дневные остатки/цены/воронка/выкуп, оборот, реклама и маржа → SQL и при наличии sidecar |
| GET /tariffs | Инициализация выбора категории | OzonTariffService.catalog → каталог комиссий в памяти, JSON прочитан при импорте |
| GET /category | Определение категории артикула | OzonTariffService.category → AsyncCategoryReader → Seller API /v3/product/info/list и дерево категорий при необходимости |
| GET /related | Открытие товара | OzonRelatedService → AsyncCatalogRepository.ozon_products (SQL) → AsyncRelatedReader (модели артикулов каталога через Seller API) |
| GET /promotions | Открытие товара, повторная загрузка | OzonPromotionsService → каталог SQL → кеш или AsyncPromotionsClient → product/info, /v1/actions, /v2/actions/products и /v2/actions/candidates с пагинацией |
| POST /promotions/table | Таблица акций, смена цены | OzonCabinetRepository.boost_settings → SQL настроек → calculate_table, тарифы в памяти |
| POST /promotions/calculate | Сценарий акции | тот же источник настроек → calculate_promotion и локальные тарифы |
| GET /promotions/settings; PUT /promotions/settings | Настройки продвижения | OzonCabinetRepository.boost_settings / OzonCabinetService.save_boost → SQL настроек с ревизией |
| GET /cabinets | Экран настроек | OzonCabinetRepository.views → SQL по доступным кабинетам |
| GET /cabinets/{store}; PUT /cabinets/{store} | Открытие товара/редактирование кабинета | OzonCabinetRepository.settings / OzonCabinetService.save → SQL |
| POST /calculator/calculate | Инициализация и правка экономики | calculate_scenario → формулы Python по DTO |
| POST /calculator/roi; POST /calculator/target | Обратный подбор цены/целевого результата | calculate_roi / calculate_target → OzonTariffService.calculate → формулы и каталог тарифов в памяти |
| POST /prices/calculate; POST /commission/calculate | Цена и производные поля / отдельный расчёт комиссии | OzonTariffService.calculate / ozon_commissions.calculate → формулы по входам |
| POST /logistics/calculate; GET /logistics/tariffs | Правка сценария / доступные тарифы | calculate_logistics / tariff_options → каталог логистики в памяти, JSON на диске при запуске |
| GET /prices | Карточка и обновление журнала | ozon_prices → OzonPriceChangeRepository.history → SQL операций пользователя |
| POST /prices/preview | Подготовка сохранения цены | OzonPriceChangeService.preview → Seller API идентификации, цен и акций → запись плана в SQL |
| POST /prices/{operation_id}/confirm | Подтверждение менеджером | owned/begin → SQL операции и резервирования → фоновый execute → Seller API /v1/product/import/prices и проверка результата |
| POST /prices/{operation_id}/check | Проверка операции | owned/check → SQL, внешний API при проверке, сохранение наблюдений цены/комиссии |
| GET /reports/target-price | Открытие карточки и отчёт целей | ozon_reports → OzonReportsService.targets → OzonReportsRepository.evidence → OzonEconomicsRepository.products по магазинам, повторный AsyncTurnoverRepository.load, каталог, дневные остатки и сохранённые цели. Фильтр article применяется потом в Python |
| POST /reports/target-price/{store}/preview | Предпросмотр цели | targets с пользовательским сценарием → та же цепочка |
| PUT, DELETE /reports/target-price/{store}/targets | Сохранение и сброс | OzonReportsService.save_target → has_product/save_target → SQL с ревизией |
| GET, PUT /reports/target-price/settings/{store} | Настройки цели | OzonCabinetRepository.settings / OzonCabinetService.save → SQL |
| POST /reports/target-price.xlsx | Экспорт целей | targets → build_workbook в потоке → XLSX |
| GET /reports/unit-profit; GET /reports/unit-profit/filters | Отдельный отчёт прибыли | OzonReportsService.profit/filter_options → evidence или catalog → SQL + чтение категорий через AsyncCategoryReader |
| GET /sales/unit-economics-1c/ozon/reports/unit-profit.xlsx | Экспорт прибыли | profit(export=True) → те же источники → build_workbook |
| GET /sales/unit-economics-1c/ozon/reports/unit-profit и /target-price; GET /admin/integrations/ozon/cabinets | Отдельные страницы | ozon_reports или integrations → client_page/read_template → HTML с диска |

**Соседние маршруты Ozon в OpenAPI.** Они не входят в наблюдавшееся первоначальное открытие юнитки.

| Метод и путь | Сервис → репозиторий → источник |
|---|---|
| GET /analytics/ozon/analyzer, /ephemerides, /ephemerides/comments, /sales-api | ozon_analytics → client_page → HTML |
| GET /api/analytics/ozon/analyzer, /ephemerides, /sales-api | OzonAnalyticsService.analyzer/ephemerides/sales → OzonAnalyticsRepository.load/sales_sources → SQL снимков, заказов, воронки, справочников |
| GET, PUT /api/analytics/ozon/settings/{store} | OzonAnalyticsService.forecast_settings/save_forecast → SQL настроек |
| GET, PUT /api/analytics/ozon/ephemerides/comments; GET …/comments/revisions | history/save_comment/comment_revisions → OzonAnalyticsRepository → SQL каталога, комментариев и ревизий |
| POST /api/analytics/ozon/analyzer/notes; PUT …/notes/{note_id} | create_note/update_note → OzonAnalyticsRepository → SQL заметок |
| GET /api/agent/v1/ozon-buyout, ozon-logistics, ozon-storage, ozon-advertising-breakdown, ozon-commissions, ozon-profit-details, ozon-analyzer, ozon-ephemerides, ozon-sales, ozon-analytics-comments | Отдельная авторизация аналитического API. AgentOzonService.load направляет запрос к экономике товаров, reader.commissions/comments, отчёту прибыли или аналитике соответствующего типа → SQL и те же источники предметных сервисов. Эти маршруты не использовались для нагрузочного теста. |

## Кеширование и доставка

| Объект | Ключ и срок | Конкуренция, память, обновление |
|---|---|---|
| OzonProductsCache, GET списка по умолчанию | OzonProductsQuery с магазинами и фактическими датами, дефолт 1800 с. Нулевой TTL обходит хранение. Явные параметры, эквивалентные значениям модели по умолчанию, также могут попасть в кеш | Один снимок в памяти процесса, сырые JSON-байты и gzip уровня 6. Один asyncio.Lock и повторная проверка после ожидания. Одна задача обновления. Ограничение числом снимков, лимита в байтах нет; во время обновления старая и новая версии могут сосуществовать. При смене ключа ожидается новая сборка |
| Обновление списка | При отсутствии import marker — таймер после первой сборки. При заданном пути — начальный прогрев и опрос UUID раз в секунду | После публикации маркера импорта вызывается refresh. В этом режиме возраст по TTL сам по себе не запускает сборку. Для других входов (заказы, цены и проч.) пересборка зависит от выбранного механизма; универсальной инвалидации на каждую запись нет |
| OzonPromotionsCache | Область кабинета и его учётных данных + артикул; 300 с | OrderedDict LRU до 128 полных результатов на процесс; lock на область. Каталог читается до проверки кеша. Неполные результаты не публикуются, for_product принудительно обновляет. Есть адресная invalidate |
| InboundIndex для /warehouses | Словарь по магазину, версия успешного снимка и каталога. Отдельно оценивается свежесть снимка. Временного TTL самого индекса нет | Lock на магазин. SQL проверки версии нужен при HIT. При смене версии разобранный индекс заменяется; жёсткого предела байтов нет. Основной список использует отдельный InboundReadRepository.snapshots |
| Категории | Дерево и отдельные товары по идентификатору кабинета, TTL 3600 с | Два вида lock, словари в AsyncResources. /category принудительно перечитывает сам товар; дерево переиспользуется. Нет общего лимита байтов |
| Связанные товары | Идентификатор кабинета плюс совпадающий состав артикулов каталога, 3600 с | Lock по кабинету; кеш модели после SQL-чтения каталога. Лимит байтов не задан |
| Тарифы, шаблоны, токены | Тарифы комиссий и логистики в памяти с импорта; LRU фрагментов шаблонов по пути/mtime/размеру (128); Ozon-токены по подписи файла (8) | Перезапуск для статических тарифов, смена файла для LRU. Клиент дополнительно переиспользует обещание каталога тарифов и историю по периоду в текущей карточке. Эти слои не превращают ответ HTTP в кешированный |
| Остальные ответы калькулятора, периода и магазина, история, отчёты, журнал, настройки | Общего серверного кеша готового HTTP-ответа в этих маршрутах нет | Промежуточные кеши по таблице выше применяются внутри отдельных вызовов |

AsyncResources создаётся и закрывается в lifespan каждого процесса. Dockerfile запускает один Uvicorn без `--workers`, Compose отделяет сервис фоновых задач. Внешнее масштабирование, WEB_CONCURRENCY и конфигурация действующего nginx требуют отдельного наблюдения на стенде. Проверенный nginx-фрагмент проксирует запросы; директив повторного gzip в нём нет. Общей GZipMiddleware в приложении нет. Для дефолтного списка выставляются Vary: Accept-Encoding и Content-Encoding: gzip по согласованию. Другие JSON-ответы в локальных измерениях шли identity. Сессионный Cache-Control private, no-store регулирует браузер и HTTP-прокси отдельно от памяти приложения.
