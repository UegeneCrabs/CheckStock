# Этап 13. Планы SQL исторических снимков и журналов

Выполнены SQLite EXPLAIN QUERY PLAN и PostgreSQL EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) для реально сформированных запросов. Полные деревья, SQL и параметры в агрегированном виде включены в [профиль](ozon-profile-stage13.json).

| БД и операция | Строки по запросам | Payload по запросам, Б | План этапа 12 | План этапа 13 |
|---|---|---|---|---|
| sqlite, Загрузка истории в пути карточки | 763 + 0 → 7 + 0 | 328130 + 0 → 3067 + 0 | SEARCH ozon_margin_daily USING INDEX sqlite_autoindex_ozon_margin_daily_1 (2.16 мс fetch) / SCAN economics_daily (21.15 мс fetch) | SEARCH ozon_margin_daily USING INDEX idx_ozon_margin_product_day (1.16 мс fetch) / SCAN economics_daily (21.43 мс fetch) |
| sqlite, История семи магазинов | 5802 + 266 → 5802 + 266 | 2497768 + 257890 → 2497768 + 257890 | SEARCH ozon_margin_daily USING INDEX sqlite_autoindex_ozon_margin_daily_1 (7.26 мс fetch) / SCAN economics_daily (22.66 мс fetch) | SEARCH ozon_margin_daily USING INDEX sqlite_autoindex_ozon_margin_daily_1 (6.85 мс fetch) / SCAN economics_daily (22.26 мс fetch) |
| sqlite, История 35 дней | 12312 + 2904 → 12312 + 2904 | 5432635 + 2921198 → 5432635 + 2921198 | SEARCH ozon_margin_daily USING INDEX sqlite_autoindex_ozon_margin_daily_1 (12.24 мс fetch) / SCAN economics_daily (24.31 мс fetch) | SEARCH ozon_margin_daily USING INDEX sqlite_autoindex_ozon_margin_daily_1 (11.31 мс fetch) / SCAN economics_daily (24.94 мс fetch) |
| sqlite, История и текущие журналы | 5802 + 266 + 816 → 5802 + 1082 | 2497768 + 257890 + 831654 → 2497768 + 1089544 | SEARCH ozon_margin_daily USING INDEX sqlite_autoindex_ozon_margin_daily_1 (7.14 мс fetch) / SCAN economics_daily (22.55 мс fetch) / SCAN economics_daily (20.78 мс fetch) | SEARCH ozon_margin_daily USING INDEX sqlite_autoindex_ozon_margin_daily_1 (7.55 мс fetch) / SCAN economics_daily (22.45 мс fetch) |
| pg, Загрузка истории в пути карточки | 763 + 0 → 7 + 0 | 328130 + 0 → 3067 + 0 | Bitmap Heap Scan, Bitmap Index Scan ozon_margin_daily_pkey (0.04/0.16 мс) / Index Scan idx_economics_daily_period (0.04/0.01 мс) | Index Scan idx_ozon_margin_product_day (0.05/0.02 мс) / Index Scan economics_daily_pkey (0.04/0.01 мс) |
| pg, История семи магазинов | 5802 + 266 → 5802 + 266 | 2497768 + 257890 → 2497768 + 257890 | Seq Scan (0.07/1.59 мс) / Index Scan idx_economics_daily_period (0.04/0.06 мс) | Seq Scan (0.06/1.61 мс) / Index Scan idx_economics_daily_period (0.04/0.12 мс) |
| pg, История 35 дней | 12312 + 2904 → 12312 + 2904 | 5432635 + 2921198 → 5432635 + 2921198 | Seq Scan (0.07/2.22 мс) / Seq Scan (0.06/0.80 мс) | Seq Scan (0.07/2.65 мс) / Seq Scan (0.06/0.79 мс) |
| pg, История и текущие журналы | 5802 + 266 + 816 → 5802 + 1082 | 2497768 + 257890 + 831654 → 2497768 + 1089544 | Seq Scan (0.07/1.73 мс) / Index Scan idx_economics_daily_period (0.04/0.06 мс) / Bitmap Heap Scan, Bitmap Index Scan idx_economics_daily_period (0.06/0.19 мс) | Seq Scan (0.07/1.66 мс) / Bitmap Heap Scan, BitmapOr, Bitmap Index Scan idx_economics_daily_period (0.09/0.32 мс) |


## Адресный снимок

В исходном пути карточки запрос использовал store_slug и day. Теперь он добавляет article. PostgreSQL и SQLite могут применить существующий idx_ozon_margin_product_day (store_slug, article, day). Прямой вызов History уже передавал артикул до этапа 13. Полная выборка использует составной ключ по магазину и дню. Новых индексов и переноса полей JSON в колонки не потребовалось.

## Журналы

Обе группы входов указывают магазин, границы даты и артикул при его однозначности. PostgreSQL применяет существующую комбинацию индексов, планы зависят от объёма и распределения. Даты текущего наблюдения подаются отдельным диапазоном или условием одного дня. SQL не перечисляет тысячи ключей tuple IN, итоговые строки фильтруются точным множеством магазин, артикул и день до model_validate_json. Полный выбор может прочитать дополнительные строки внутри конкретного магазинного диапазона, только идентичные бизнес-ключи преобразуются в DTO. Эта проверка сохраняет изоляцию одинаковых артикулов разных магазинов.

Для семи магазинов и двух групп в контрольной пробе загружались одинаковые 1 082 релевантных журнала, но SQL выполнялся один раз вместо двух. При пересечении групп один и тот же журнал также возникает в результате SQL только один раз. В длинном реальном периоде источник вернул 12 312 снимков и 2 904 журнала. На обширном диапазоне доля дорогой работы приходится на объём выборки и декодирование полезных DTO. Отдельная миграция индексов требует других распределений данных.

## Модели и публикация

Исходный снимок и журнал валидируются отдельно. Строки с заведомо чужим ключом остаются на границе запроса. Для журнала без переопределений исключены пересборка его source, валидация прежних денежных параметров и создание копии эффективного снимка.

Фоновый save сохраняет текущее сравнение observed_at. Запись одной публикации включает чтение последнего наблюдения, upsert снимка, чтение заблокированного журнала, upsert журнала и общий UUID магазина. Для PostgreSQL единственная новая запись на магазин находится в той же транзакции. План наложения правок не удерживает соединение после получения строк. Слепой bulk-upsert пропустил бы проверки версии наблюдения, оригинала и текущих поправок.
