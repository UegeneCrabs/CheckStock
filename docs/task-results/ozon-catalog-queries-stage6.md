# Этап 6. Откуда приходили повторные запросы

## Что показал холодный профиль

Единица учёта — одна сборка отчёта. Профилировщик различает источник, отпечаток SQL и значения привязанных параметров. Семь чтений одного шаблона для семи магазинов считаются семью самостоятельными чтениями. Повтором считается второе чтение с теми же параметрами в той же сборке.

В таблице ниже указаны данные отдельных парных HTTP-прогонов с профилировщиком. Формат ячейки — исполнения / точные повторы / миллисекунды драйвера. Строки с одинаковыми именами таблиц в разных сценариях остаются независимыми измерениями.

| Вариант и сценарий | Штрихкоды | Алиасы | Дни заказов¹ | Старое покрытие¹ |
|---|---:|---:|---:|---:|
| До, стандарт | 14 / 7 / 4.96 | 14 / 7 / 3.39 | — | — |
| До, даты | 14 / 7 / 4.50 | 14 / 7 / 3.49 | — | — |
| До, облегчённый | 14 / 7 / 4.46 | 14 / 7 / 3.03 | — | — |
| До, магазин | 2 / 1 / 0.75 | 2 / 1 / 0.44 | 2 / 1 / 3.79 | 2 / 1 / 0.50 |
| До, артикул | 2 / 1 / 0.63 | 2 / 1 / 0.38 | 2 / 1 / 3.73 | 2 / 1 / 0.88 |
| До, карточка с датами | 2 / 1 / 0.81 | 2 / 1 / 0.49 | 2 / 1 / 3.91 | 2 / 1 / 0.93 |
| После, стандарт | — | — | — | — |
| После, даты | — | — | — | — |
| После, облегчённый | — | — | — | — |
| После, магазин | — | — | 2 / 1 / 4.06 | 2 / 1 / 0.75 |
| После, артикул | — | — | 2 / 1 / 4.18 | 2 / 1 / 0.62 |
| После, карточка с датами | — | — | 2 / 1 / 3.76 | 2 / 1 / 0.56 |

¹ Для двух источников заказов показаны только группы с точным повтором. Прочерк в этих двух столбцах означает отсутствие точного повтора.

### Штрихкоды и алиасы

| Отпечаток драйвера | Запрос | Параметры |
|---|---|---|
| `ec9205d4fa9b7580` | `SELECT si.article, cb.barcode FROM catalog_barcodes cb JOIN stock_items si ON si.id=cb.stock_item_id WHERE si.store_slug=? AND si.marketplace=? ORDER BY cb.barcode` | Один кабинет и площадка Ozon. В запросе нет условий на период, артикул и услуги |
| `8272c0bfeaa3be08` | `SELECT article,target_article FROM catalog_article_aliases WHERE store_slug=? AND marketplace=?` | Та же пара. Значения группируются по целевому артикулу |
| `9fcbbf24bf61bd30` | Отдельный SELECT полей каталога из stock_items | Магазин и площадка, фильтр is_service=0, порядок id |
| `f0428f259d04c672` → `7407890647bffd09` | Строки stock_items с LEFT JOIN трёх схем mp_stock и агрегата ff_stock. После изменения добавлены mp_sku и mp_product_id | Те же схемы, магазин, площадка и порядок |

Оба первых отпечатка и кратность совпали с этапом 1. При полном списке старый код вернул 1 640 строк связей штрихкодов и 10 строк алиасов за два прохода. По одному магазину trusthome — 224 и 0 соответственно. Даже при пустом результате приложение повторяло SELECT алиасов. Числа отражают строки связей в БД, включая строки, которые не попали в конечную таблицу менеджера.

Отдельный прогон материализации по семи магазинам измерил время обхода результата и построения объектов DatabaseRow. Штрихкоды заняли 3.78 мс, алиасы 0.037 мс за оба прохода. Этот таймер включает извлечение из результата драйвера. Время драйвера измерено отдельно в HTTP-профиле. Полный attach_barcodes дополнительно группирует алиасы, объединяет и сортирует штрихкоды, присваивает поля. Его вложенное время за все вызовы в контрольном полном пользовательском отчёте — 16.893 мс. По каждому магазину в JSON приведены фактически посчитанные строки, исполнения и наносекунды отдельного прогона.

## Цепочка вызовов

Обычный вход — web.routers.ozon_economics.products. Стандартный список проходит через OzonProductsCache.get → _checked_build → _encode. Пользовательский период и карточка проходят через cached_response → OzonListCache.lookup_as → build. Карточка дополнительно вызывает product_detail. Облегчённая ручка product_list использует OzonListCache.lookup и проекцию OzonProductList. При отключённом кеше обработчик вызывает загрузчик напрямую. Фоновый вызов идёт через OzonProductsCache._refresh или refresh → _build. Все эти ветви доходят до одного сборщика исходных данных.

```text
infrastructure.ozon_products_report.load_products
  OzonEconomicsRepository.products
    AsyncTurnoverRepository.load                          отдельные транзакции
    InboundReadRepository.snapshots                        отдельная транзакция, сразу все цели
    AsyncReadModels.read → connection.run_sync(load)
      repository_read_scope → base_products → economics.ozon.load_products
        для каждого магазина, до
          db.get_catalog_items → stock_items → attach_barcodes → barcode SELECT + alias SELECT
          db.get_stock_items → stock_items + остатки → attach_barcodes → те же два SELECT
          dict остатков по артикулу
          stock_sheet_inbound.summarize(snapshot, catalog) → собственные индексы поставок
          строки каталога + поиск остатков в dict → строка экономики
        для каждого магазина, после
          catalog.get_ozon_economics_items → _stock_rows → один SELECT
          stock_sheet_inbound.summarize(snapshot, строки) → собственные индексы поставок
          те же строки с остатками, SKU и Product ID → строка экономики
```

У повторных запросов каталога один и тот же sync Connection внутри одного run_sync и одной транзакции AsyncReadModels. Вызовы get_connection создают лёгкие обёртки AsyncReadConnection вокруг этого соединения. close/commit у этой обёртки не завершают внешнюю транзакцию. repository_read_scope хранит фабрику соединения в ContextVar и сбрасывает её в finally. Новый загрузчик не добавляет состояние в контекст.

### Два оставшихся повтора

В полном отчёте одного магазина и в карточке появились те же отпечатки чтения дней заказов.

| Отпечаток | Источник | Исполнения / повторы | Строк за одно исполнение в trusthome |
|---|---|---:|---:|
| `1e58a51478829e05` | ozon_order_days.payload | 2 / 1 | 108 |
| `ef564fb33ae1db9f` | economics_source_days по площадке и типу покрытия заказов | 2 / 1 | 20 |

Первый потребитель — OzonEconomicsRepository.products → AsyncTurnoverRepository.load → AsyncOrdersRepository.days. Второй — products → new_product_costs → AsyncOrdersRepository.fbo_locality → days. Каждый вызов days читает оба источника в собственной транзакции. В этих сценариях список магазинов совпадает, обе границы периода у days отсутствуют. Python валидирует сохранённые дневные состояния и дополняет их строками старого формата. В полном списке семи магазинов первый потребитель передаёт семь кабинетов, а fbo_locality — один кабинет за раз. Эти SQL с разными параметрами не являются точными повторами. Облегчённый путь завершается до расчёта new_product_costs. Совместное чтение состояний заказов требует отдельной проверки правил полноты оборота и локальности.

## Источники и потребители

| Источник и функция | Потребители | Поля и область |
|---|---|---|
| stock_items, get_catalog_items | Каталог, импорты, экспорт, интеграции и прежняя Ozon-экономика | article, barcode, name, mp_sku, mp_product_id, mp_updated_at, image_url. Один магазин и площадка, фильтр услуг настраивается, ORDER BY id |
| catalog_barcodes и catalog_article_aliases, attach_barcodes | Полные каталоги и складские интерфейсы, в том числе ФФ | Полный список штрихкодов, включая основной, и строки перенаправлений. Для Ozon display_barcode возвращает сохранённый основной штрихкод. Для Яндекс Маркета действует отдельное правило выбора |
| stock_items, mp_stock, ff_stock, get_stock_items | Складские страницы, отчёты, аналитика других площадок | Схемы и фильтр артикула задаёт вызывающий код. Группировка ФФ по магазину и артикулу. Полные складские строки по-прежнему получают barcodes и article_aliases |
| Те же три таблицы, get_ozon_economics_items | Строка отчёта, проверка доступности остатков и summarize | Материализованная OzonEconomicsItem. Поля товара, основной штрихкод, SKU, Product ID, время наблюдения каталога, FBS/rFBS/FBO и сумма ФФ. Все обычные товары одного кабинета. Услуги отфильтрованы в SQL |
| Снимки поставок, InboundReadRepository.snapshots | Сборщик отчёта, агентские данные и самостоятельная ручка поставок | Запрос пар (магазин, площадка), статус, даты, ошибка и состав поставок. Пустая цель получает предметный пустой снимок |
| stock_sheet_inbound.summarize и load | Экономика, выгрузки и складские расчёты | Артикул, часть до ` / `, SKU, Product ID, основной штрихкод. Собственная копия строк, индексы ключ → множество артикулов. При конфликте отсутствует произвольный выбор товара. Для WB приоритет уникального штрихкода отдельный |
| stock_items, AsyncCatalogRepository.ozon_products | Связанные товары и акции через app.container | Только article, name, image_url, исключаются услуги и пустой article, порядок имени и артикула. Своя транзакция |
| stock_items, AsyncCatalogRepository.get_ozon_articles | Загрузка заказов Ozon | mp_sku → article, условие mp_sku IS NOT NULL. Другие правила фильтрации |
| OzonWarehouseRepository.load → inbound | Отдельный блок складов | Свой SELECT article/mp_sku/mp_product_id/barcode без фильтра услуг. Индекс по магазину зависит от версии каталога и версии снимка. Транзакция отдельной ручки |
| OzonEconomicsRepository.products и base_products | Отчёт, карточка, облегчённый список, аналитические и агентские сценарии через репозиторий | base_products формирует типизированные строки из одного магазинного набора, оборота и снимка поставок. Узкая карточка сохраняет соседние артикулы до сопоставления поставок |

Внутренний id stock_items по-прежнему задаёт порядок и связывает общую таблицу дополнительных штрихкодов. Экономике не требуется возвращать его как поле. Один товар на (магазин, площадка, артикул) и один остаток на (магазин, артикул, площадка, схема) обеспечиваются ограничениями уникальности. LEFT JOIN сохраняет товар с отсутствующими остатками. В исходной и новой выборках сумма ФФ имеет ту же группировку. Тесты различают NULL и 0, неоднозначный префикс, два основных одинаковых штрихкода, дополнительные штрихкоды и отсутствие основного.

### Прямые обращения к общим функциям

Ниже приведены места вызовов и передачи функций в качестве загрузчиков, найденные в исходном дереве прикладного кода этапа 5. Пути начинаются в app/. Общий read scope также используется в складских, Google- и агентских сценариях. Он остаётся областью управления соединением.

**AsyncReadConnection**

`infrastructure/async_read_models.load`.

**AsyncReadModels**

`application/ozon_google_export.run`, `container.google_stock_test_service`, `infrastructure/agent_ozon_repository.common`, `infrastructure/google_week_repository.validate_export`, `infrastructure/ozon_economics_repository.products`, `web/routers/agent_full.article_stores`, `web/routers/google_export.google_export_data`.

**InboundReadRepository**

`infrastructure/agent_ozon_repository.inbound`, `infrastructure/ozon_economics_repository.products`, `web/routers/inbound_supplies.inbound_data`.

**base_products**

`infrastructure/ozon_economics_repository.products`.

**get_catalog_items**

`analytics/sales_api.load`, `economics/ozon.load_products`, `economics/wb/history.save_daily_margin_snapshots`, `economics/wb/prices._catalog_nm_ids`, `economics/wb/prices._targets`, `economics/yandex/calculations.load_products`, `economics/yandex/reports.catalog`, `exports/stock_sheet._combined_stock_snapshot`, `ff_import/importer._apply_entries`, `infrastructure/google_test_order_catalog.order_catalog`, `infrastructure/wb_hourly_price_repository.catalog_items`, `ozon/reputation.sync_store`, `ozon/sync._sync_store`, `repositories/fulfillment_stock.search_catalog`, `wb/funnel_orders._active_nm_ids`, `wb/sync.sync_store_fbo`, `wb/sync.sync_store_fbs`, `web/routers/analyzer.require_product`, `web/routers/target_prices._target_product_error`, `web/routers/unit_economics.unit_economics_1c_prices_preview`, `web/routers/unit_economics.unit_economics_1c_prices_submit`, `web/routers/unit_economics.unit_economics_1c_product_settings_save`, `yandex/storefront_prices.prepare`, `yandex/sync.sync_store`.

**get_stock_items**

`agents/reports.stock_summary`, `analytics/analyzer.__init__`, `analytics/ephemerides.catalog`, `economics/ozon.load_products`, `economics/wb/catalogue.load_wb_calculator_products`, `economics/wb/prices._inactive_storefront_nm_ids`, `economics/wb/target_prices.load_weekly_metrics`, `economics/yandex/calculations.load_products`, `infrastructure/stock_page_repository.load`, `infrastructure/yandex_analytics_repository.sources`, `jobs/wb_ephemerides.snapshot`, `web/routers/stock_operations._build`, `web/routers/target_prices.load`, `web/routers/unit_economics._unit_profit_report_filter_options`, `web/routers/unit_economics.load_report`, `yandex/economics_history.product_history`.

**ozon_products**

`container.ozon_promotions_service`, `container.ozon_related_service`.

**repository_read_scope**

`infrastructure/async_read_models.load`.

**summarize**

`economics/ozon.load_products`.
