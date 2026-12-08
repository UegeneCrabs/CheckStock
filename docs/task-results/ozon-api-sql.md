# Какие SQL реально выполнялись

[HTTP-замеры и разбор этапов](ozon-api-baseline.md). Сбор сделан при 264 успешных запросах на локальной SQLite. Один и тот же digest означает ту же строку SQL у драйвера. Разное число placeholders в IN может дать разные идентификаторы. Реальные bind-параметры, значения литералов и комментарии в приложение не включены. Измеряется количество вызовов курсора, а не количество прочитанных строк.

## Матрица вызовов

Каждое число — количество исполнений внутри одного HTTP-запроса, диапазон показывает минимум и максимум. «—» означает отсутствующий запрос. Для кабинета, настроек графика и цели использованы настоящие запросы из параллельной группы. Для остальных колонок — одиночные запросы. Колонка max — наибольшее время одного вызова в любом из профилей, в мс.

| SQL ID | Таблицы | Список | HIT | Период | Магазин | Артикул | Склады | История | Кабинет | График | Цель | max, мс | ≥100 мс, раз |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `8272c0bfeaa3be08` | catalog_article_aliases | 14 | — | 14 | 2 | 2 | — | — | — | — | 2 | 22,80 | 0 |
| `ec9205d4fa9b7580` | catalog_barcodes, stock_items | 14 | — | 14 | 2 | 2 | — | — | — | — | 2 | 27,02 | 0 |
| `05857cc180dbed91` | economics_daily | — | — | — | 1 | 1 | — | 1 | — | — | 1 | 105,65 | 1 |
| `0942d2912f469b96` | economics_daily | 1 | — | 1 | — | — | — | — | — | — | — | 26,30 | 0 |
| `603fe6caddfb3ef3` | economics_source_days | 1 | — | 1 | — | — | — | — | — | — | — | 0,58 | 0 |
| `66cd193334cf3d59` | economics_source_days | — | — | — | 1 | 1 | — | 1 | — | — | 2 | 29,92 | 0 |
| `70d2c46190206772` | economics_source_days | 1 | — | 1 | — | — | — | — | — | — | — | 0,94 | 0 |
| `8261ef30698be5b8` | economics_source_days | — | — | — | — | — | 1 | — | — | — | — | 27,24 | 0 |
| `ef564fb33ae1db9f` | economics_source_days | 7 | — | 7 | 2 | 2 | — | 1 | — | — | 3 | 28,15 | 0 |
| `0bc6f2d8ac82fe6f` | ff_stock | — | — | — | — | — | 1 | — | — | — | — | 25,29 | 0 |
| `2ecd9b60227c1141` | ff_stock | — | — | — | 1 | — | — | — | — | — | 1 | 2,51 | 0 |
| `95f830fe5b39fa75` | ff_stock | — | — | — | — | 1 | — | — | — | — | — | 2,83 | 0 |
| `a4ef946d97575304` | ff_stock | 1 | — | 1 | — | — | — | — | — | — | — | 2,88 | 0 |
| `0049589a48d504d8` | fulfillment_stock_daily_history | — | — | — | — | — | — | 1 | — | — | — | 3,42 | 0 |
| `00febea8dcee319b` | fulfillment_stock_daily_history | — | — | — | — | — | — | — | — | — | 1 | 0,55 | 0 |
| `4e4497a372740092` | fulfillments | — | — | — | — | — | 1 | — | — | — | — | 16,44 | 0 |
| `278c55aab97e7b4d` | inbound_supply_snapshots | — | — | — | 1 | 1 | — | — | — | — | 1 | 18,26 | 0 |
| `4b54c68a5e865890` | inbound_supply_snapshots | — | — | — | — | — | 0–1 | — | — | — | — | 4,10 | 0 |
| `db3a5e5fd9bfd126` | inbound_supply_snapshots | — | — | — | — | — | 0–1 | — | — | — | — | 16,48 | 0 |
| `ef39b497d60bb772` | inbound_supply_snapshots | 1 | — | 1 | — | — | — | — | — | — | — | 20,39 | 0 |
| `4a903e0cc31549ec` | marketplace_stock_daily_history | — | — | — | — | — | — | — | — | — | 1 | 0,50 | 0 |
| `7045458ddc672b4f` | marketplace_stock_daily_history | — | — | — | — | — | — | 1 | — | — | — | 4,53 | 0 |
| `afd7eea265b8c691` | marketplace_stock_daily_history | 1 | — | 1 | — | — | — | — | — | — | — | 4,05 | 0 |
| `c6cd3275923e7588` | marketplace_stock_daily_history | — | — | — | 1 | 1 | — | — | — | — | 1 | 2,15 | 0 |
| `2f3e7a7d8b635518` | mp_stock | — | — | — | — | — | 1 | — | — | — | — | 3,05 | 0 |
| `c7d6a239d00afa7e` | mp_warehouse_stock | — | — | — | — | — | 1 | — | — | — | — | 11,10 | 0 |
| `73b4d1f57ec7998a` | ozon_advertising_source_windows | — | — | — | 1 | 1 | — | 1 | — | — | 1 | 25,18 | 0 |
| `c3d27f7105cad030` | ozon_advertising_source_windows | 1 | — | 1 | — | — | — | — | — | — | — | 3,64 | 0 |
| `dd0e76ae61cfdc67` | ozon_analytics_funnel_daily, json_each | — | — | — | — | — | — | 1 | — | — | — | 17,88 | 0 |
| `27f1ce0afea40a88` | ozon_buyout_daily | — | — | — | 1 | 1 | — | — | — | — | 1 | 11,30 | 0 |
| `9774f37a3e6d45ee` | ozon_buyout_daily | 1 | — | 1 | — | — | — | — | — | — | — | 4,42 | 0 |
| `c3f4f44a1bba36f6` | ozon_buyout_daily | — | — | — | — | — | — | 1 | — | — | — | 25,03 | 0 |
| `0b2807ab46adc689` | ozon_buyout_runs | 1 | — | 1 | — | — | — | — | — | — | — | 0,70 | 0 |
| `8fab7015c37c987d` | ozon_buyout_runs | — | — | — | 1 | 1 | — | — | — | — | 1 | 150,79 | 1 |
| `805badbe65284a1e` | ozon_cabinet_settings | — | — | — | 1 | 1 | — | — | 1 | — | 1 | 23,67 | 0 |
| `87671b581754f6e4` | ozon_cabinet_settings | 1 | — | 1 | — | — | — | — | — | — | — | 2,42 | 0 |
| `87c2cf1f9c083727` | ozon_fbo_commissions_current | 1 | — | 1 | — | — | — | — | — | — | — | 3,90 | 0 |
| `9eea627800c45bec` | ozon_fbo_commissions_current | — | — | — | 1 | 1 | — | — | — | — | 1 | 125,20 | 1 |
| `2781abbd0bd0e006` | ozon_fbo_handoff, sales_order_lines | 1 | — | 1 | — | — | — | — | — | — | — | 17,81 | 0 |
| `6bb27586a4b576d3` | ozon_fbo_handoff, sales_order_lines | — | — | — | 1 | — | — | — | — | — | 2 | 104,28 | 3 |
| `ab2d02dc19b5c3dd` | ozon_fbo_handoff, sales_order_lines | — | — | — | — | 1 | — | 1 | — | — | — | 22,29 | 0 |
| `c284cbfd78d385b1` | ozon_history_chart_settings | — | — | — | — | — | — | — | — | 1 | — | 21,59 | 0 |
| `32582ceb4ceca022` | ozon_logistics_daily, ozon_logistics_runs | — | — | — | 1 | 1 | — | — | — | — | 1 | 140,40 | 1 |
| `9b6e6c2b88785989` | ozon_logistics_daily, ozon_logistics_runs | 1 | — | 1 | — | — | — | — | — | — | — | 13,04 | 0 |
| `4b122559f3aed042` | ozon_logistics_runs | — | — | — | 1 | 1 | — | — | — | — | 1 | 32,23 | 0 |
| `fafb17600fbb8878` | ozon_logistics_runs | 1 | — | 1 | — | — | — | — | — | — | — | 0,91 | 0 |
| `07227a41c416caca` | ozon_margin_daily | 1 | — | 1 | — | — | — | — | — | — | — | 2,95 | 0 |
| `490b49e7799564db` | ozon_margin_daily | — | — | — | 1 | 1 | — | — | — | — | 1 | 227,66 | 1 |
| `be95bb9949425ee9` | ozon_margin_daily | — | — | — | — | — | — | 1 | — | — | — | 36,43 | 0 |
| `0306de62b1fc8dae` | ozon_order_days | — | — | — | — | — | 1 | — | — | — | — | 24,09 | 0 |
| `1e58a51478829e05` | ozon_order_days | 7 | — | 7 | 2 | 2 | — | 1 | — | — | 3 | 31,18 | 0 |
| `60afa7381bde31ab` | ozon_order_days | 1 | — | 1 | — | — | — | — | — | — | — | 2,90 | 0 |
| `9d63a8ba314d4d08` | ozon_prices_current | 1 | — | 1 | — | — | — | — | — | — | — | 5,39 | 0 |
| `9f9b143d9435d9d1` | ozon_prices_current | — | — | — | 1 | 1 | — | — | — | — | 1 | 15,14 | 0 |
| `bc4c3be5a4acaa19` | ozon_prices_daily | — | — | — | — | — | — | 1 | — | — | — | 25,53 | 0 |
| `bd5062e22bdce3e7` | ozon_product_reputation | 7 | — | 7 | 1 | 1 | — | — | — | — | 1 | 20,86 | 0 |
| `9ef5cafa944c4f5d` | ozon_storage_daily, ozon_storage_runs | 1 | — | 1 | — | — | — | — | — | — | — | 174,65 | 3 |
| `d239be90a1e69c18` | ozon_storage_daily, ozon_storage_runs | — | — | — | 1 | 1 | — | — | — | — | 1 | 127,21 | 1 |
| `1338c7c9b61a18fa` | ozon_storage_runs | 1 | — | 1 | — | — | — | — | — | — | — | 0,94 | 0 |
| `2b2c103662e7164e` | ozon_storage_runs | — | — | — | 1 | 1 | — | — | — | — | 1 | 8,83 | 0 |
| `307928fa0cf9bcbf` | sales_order_lines | 7 | — | 7 | 1 | 1 | — | — | — | — | 1 | 236,19 | 1 |
| `9c76e64708ab6b66` | sales_order_lines | — | — | — | 1 | 1 | — | — | — | — | 1 | 346,15 | 21 |
| `b0c5f7e499687bb5` | sales_order_lines | — | — | — | — | — | 1 | — | — | — | — | 17,55 | 0 |
| `de0228f4d6656cbc` | sales_order_lines | 1 | — | 1 | — | — | — | — | — | — | — | 431,09 | 24 |
| `f288cf1e3b4e0159` | sales_order_lines | — | — | — | — | — | — | 1 | — | — | — | 12,52 | 0 |
| `4498b08ed853dbee` | sales_sync_state | — | — | — | 1 | 1 | — | 1 | — | — | 2 | 19,02 | 0 |
| `ed0017031517cf17` | sales_sync_state | 1 | — | 1 | — | — | — | — | — | — | — | 0,47 | 0 |
| `2c9527212c56d15f` | sessions | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 105,26 | 1 |
| `18a127b9e2766416` | stock_items | — | — | — | — | — | — | 1 | — | — | — | 28,51 | 0 |
| `32945a1a83ef90a2` | stock_items | — | — | — | — | — | 0–1 | — | — | — | — | 0,59 | 0 |
| `91ebe8108ef9ac15` | stock_items | — | — | — | — | — | 1 | — | — | — | — | 21,53 | 0 |
| `9fcbbf24bf61bd30` | stock_items | 7 | — | 7 | 1 | 1 | — | — | — | — | 1 | 37,40 | 0 |
| `caab0fc024d524c6` | stock_items | — | — | — | — | — | — | — | — | — | 1 | 3,24 | 0 |
| `f0428f259d04c672` | stock_items, mp_stock, ff_stock | 7 | — | 7 | 1 | 1 | — | — | — | — | 1 | 38,42 | 0 |
| `182ecf4674ea18ed` | stock_items, unit_economics_1c_source_values | 1 | — | 1 | — | — | — | — | — | — | — | 8,52 | 0 |
| `87951ab74f3d4a15` | stock_items, unit_economics_1c_source_values | — | — | — | 1 | 1 | — | — | — | — | 1 | 16,92 | 0 |
| `4f698e7a827d8b99` | sync_health | — | — | — | 1 | 1 | — | — | — | — | 1 | 33,85 | 0 |
| `74cf6942ae4efc02` | sync_health | 1 | — | 1 | — | — | — | — | — | — | — | 2,85 | 0 |
| `78d8caef27f81668` | sync_health | — | — | — | — | — | 1 | — | — | — | — | 20,34 | 0 |
| `50825babd61e6f13` | unit_economics_1c_product_settings | — | — | — | 1 | 1 | — | — | — | — | 1 | 7,83 | 0 |
| `68a94eee944b0be0` | unit_economics_1c_product_settings | 1 | — | 1 | — | — | — | — | — | — | — | 2,43 | 0 |
| `d58911f67ab69b2d` | unit_economics_1c_product_settings | — | — | — | — | — | — | — | — | — | 1 | 2,01 | 0 |
| `02d09de59c701090` | users | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 2,58 | 0 |
| `8bc121f4ca82a42e` | — | 1 | — | 1 | 1 | 1 | — | — | — | — | 1 | 22,33 | 0 |
| `c1620568ffc599ab` | — | 1 | — | 1 | 1 | 1 | — | — | — | — | 1 | 22,90 | 0 |

## Подтверждённые повторы

Совпадение учитывает параметры в границах одного request ID. В ячейках — лишние исполнения сверх первого, диапазон по повторам. Одинаковая форма запроса для разных магазинов сама по себе сюда не попадает.

| ID | Таблицы | Список | HIT | Период | Магазин | Артикул | Склады | История | Кабинет | График | Цель |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `8272c0bfeaa3be08` | catalog_article_aliases | 7 | — | 7 | 1 | 1 | — | — | — | — | 1 |
| `ec9205d4fa9b7580` | catalog_barcodes, stock_items | 7 | — | 7 | 1 | 1 | — | — | — | — | 1 |
| `ef564fb33ae1db9f` | economics_source_days | — | — | — | 1 | 1 | — | — | — | — | 2 |
| `1e58a51478829e05` | ozon_order_days | — | — | — | 1 | 1 | — | — | — | — | 2 |
| `4498b08ed853dbee` | sales_sync_state | — | — | — | — | — | — | — | — | — | 1 |

## Текст выполненных запросов

В выборке 85 форм SQL. Группировка по полному тексту драйвера, представление ниже нормализовано только для публикации. Показаны обращения к сессиям и таблице пользователей, поскольку они входят в фактическую стоимость каждого запроса.

### driver.8272c0bfeaa3be08

```sql
SELECT article,target_article FROM catalog_article_aliases WHERE store_slug=? AND marketplace=?
```

### driver.ec9205d4fa9b7580

```sql
SELECT si.article, cb.barcode FROM catalog_barcodes cb JOIN stock_items si ON si.id=cb.stock_item_id WHERE si.store_slug=? AND si.marketplace=? ORDER BY cb.barcode
```

### driver.05857cc180dbed91

```sql
SELECT economics_daily.payload_json FROM economics_daily WHERE economics_daily.marketplace = ? AND economics_daily.store_slug IN (?) AND economics_daily.day BETWEEN ? AND ?
```

### driver.0942d2912f469b96

```sql
SELECT economics_daily.payload_json FROM economics_daily WHERE economics_daily.marketplace = ? AND economics_daily.store_slug IN (?, ?, ?, ?, ?, ?, ?) AND economics_daily.day BETWEEN ? AND ?
```

### driver.603fe6caddfb3ef3

```sql
SELECT economics_source_days.store_slug, economics_source_days.day FROM economics_source_days WHERE economics_source_days.marketplace = ? AND economics_source_days.source = ? AND economics_source_days.store_slug IN (?, ?, ?, ?, ?, ?, ?) AND economics_source_days.day BETWEEN ? AND ?
```

### driver.66cd193334cf3d59

```sql
SELECT economics_source_days.store_slug, economics_source_days.day FROM economics_source_days WHERE economics_source_days.marketplace = ? AND economics_source_days.source = ? AND economics_source_days.store_slug IN (?) AND economics_source_days.day BETWEEN ? AND ?
```

### driver.70d2c46190206772

```sql
SELECT economics_source_days.marketplace, economics_source_days.store_slug, economics_source_days.source, economics_source_days.day, economics_source_days.updated_at FROM economics_source_days WHERE economics_source_days.marketplace = ? AND economics_source_days.source = ? AND economics_source_days.store_slug IN (?, ?, ?, ?, ?, ?, ?)
```

### driver.8261ef30698be5b8

```sql
SELECT economics_source_days.marketplace, economics_source_days.store_slug, economics_source_days.source, economics_source_days.day, economics_source_days.updated_at FROM economics_source_days WHERE economics_source_days.marketplace = ? AND economics_source_days.source = ? AND economics_source_days.store_slug IN (?) AND economics_source_days.day >= ? AND economics_source_days.day <= ?
```

### driver.ef564fb33ae1db9f

```sql
SELECT economics_source_days.marketplace, economics_source_days.store_slug, economics_source_days.source, economics_source_days.day, economics_source_days.updated_at FROM economics_source_days WHERE economics_source_days.marketplace = ? AND economics_source_days.source = ? AND economics_source_days.store_slug IN (?)
```

### driver.0bc6f2d8ac82fe6f

```sql
SELECT ff_stock.fulfillment, ff_stock.quantity FROM ff_stock WHERE ff_stock.store_slug = ? AND ff_stock.marketplace = ? AND ff_stock.article = ?
```

### driver.2ecd9b60227c1141

```sql
SELECT ff_stock.store_slug, ff_stock.article, ff_stock.fulfillment, ff_stock.quantity FROM ff_stock WHERE ff_stock.store_slug IN (?) AND ff_stock.marketplace = ? AND ff_stock.quantity > ? ORDER BY ff_stock.fulfillment
```

### driver.95f830fe5b39fa75

```sql
SELECT ff_stock.store_slug, ff_stock.article, ff_stock.fulfillment, ff_stock.quantity FROM ff_stock WHERE ff_stock.store_slug IN (?) AND ff_stock.marketplace = ? AND ff_stock.quantity > ? AND ff_stock.article = ? ORDER BY ff_stock.fulfillment
```

### driver.a4ef946d97575304

```sql
SELECT ff_stock.store_slug, ff_stock.article, ff_stock.fulfillment, ff_stock.quantity FROM ff_stock WHERE ff_stock.store_slug IN (?, ?, ?, ?, ?, ?, ?) AND ff_stock.marketplace = ? AND ff_stock.quantity > ? ORDER BY ff_stock.fulfillment
```

### driver.0049589a48d504d8

```sql
SELECT fulfillment_stock_daily_history.day, sum(fulfillment_stock_daily_history.quantity) AS fulfillment FROM fulfillment_stock_daily_history WHERE fulfillment_stock_daily_history.store_slug = ? AND fulfillment_stock_daily_history.marketplace = ? AND fulfillment_stock_daily_history.article = ? AND fulfillment_stock_daily_history.day BETWEEN ? AND ? GROUP BY fulfillment_stock_daily_history.day
```

### driver.00febea8dcee319b

```sql
SELECT DISTINCT fulfillment_stock_daily_history.store_slug, fulfillment_stock_daily_history.article FROM fulfillment_stock_daily_history WHERE fulfillment_stock_daily_history.marketplace = ? AND fulfillment_stock_daily_history.store_slug IN (?) AND fulfillment_stock_daily_history.day BETWEEN ? AND ? AND fulfillment_stock_daily_history.quantity > ?
```

### driver.4e4497a372740092

```sql
SELECT fulfillments.name FROM fulfillments
```

### driver.278c55aab97e7b4d

```sql
SELECT inbound_supply_snapshots.store_slug, inbound_supply_snapshots.marketplace, inbound_supply_snapshots.payload_json, inbound_supply_snapshots.status, inbound_supply_snapshots.last_attempt, inbound_supply_snapshots.last_success, inbound_supply_snapshots.last_finished, inbound_supply_snapshots.error, inbound_supply_snapshots.run_token, inbound_supply_snapshots.lease_until FROM inbound_supply_snapshots WHERE (inbound_supply_snapshots.store_slug, inbound_supply_snapshots.marketplace) IN (VALUES (?, ?))
```

### driver.4b54c68a5e865890

```sql
SELECT inbound_supply_snapshots.last_success, inbound_supply_snapshots.status, inbound_supply_snapshots.error, inbound_supply_snapshots.payload_json AS payload FROM inbound_supply_snapshots WHERE inbound_supply_snapshots.store_slug = ? AND inbound_supply_snapshots.marketplace = ?
```

### driver.db3a5e5fd9bfd126

```sql
SELECT inbound_supply_snapshots.last_success, inbound_supply_snapshots.status, inbound_supply_snapshots.error, CASE WHEN (inbound_supply_snapshots.last_success = ?) THEN NULL ELSE inbound_supply_snapshots.payload_json END AS payload FROM inbound_supply_snapshots WHERE inbound_supply_snapshots.store_slug = ? AND inbound_supply_snapshots.marketplace = ?
```

### driver.ef39b497d60bb772

```sql
SELECT inbound_supply_snapshots.store_slug, inbound_supply_snapshots.marketplace, inbound_supply_snapshots.payload_json, inbound_supply_snapshots.status, inbound_supply_snapshots.last_attempt, inbound_supply_snapshots.last_success, inbound_supply_snapshots.last_finished, inbound_supply_snapshots.error, inbound_supply_snapshots.run_token, inbound_supply_snapshots.lease_until FROM inbound_supply_snapshots WHERE (inbound_supply_snapshots.store_slug, inbound_supply_snapshots.marketplace) IN (VALUES (?, ?), (?, ?), (?, ?), (?, ?), (?, ?), (?, ?), (?, ?))
```

### driver.4a903e0cc31549ec

```sql
SELECT DISTINCT marketplace_stock_daily_history.store_slug, marketplace_stock_daily_history.article FROM marketplace_stock_daily_history WHERE marketplace_stock_daily_history.marketplace = ? AND marketplace_stock_daily_history.store_slug IN (?) AND marketplace_stock_daily_history.day BETWEEN ? AND ? AND marketplace_stock_daily_history.quantity > ?
```

### driver.7045458ddc672b4f

```sql
SELECT marketplace_stock_daily_history.day, sum(CASE WHEN (marketplace_stock_daily_history.scheme = ?) THEN marketplace_stock_daily_history.quantity END) AS fbo, sum(CASE WHEN (marketplace_stock_daily_history.scheme = ?) THEN marketplace_stock_daily_history.quantity END) AS fbs FROM marketplace_stock_daily_history WHERE marketplace_stock_daily_history.store_slug = ? AND marketplace_stock_daily_history.marketplace = ? AND marketplace_stock_daily_history.article = ? AND marketplace_stock_daily_history.day BETWEEN ? AND ? AND marketplace_stock_daily_history.scheme IN (?, ?) GROUP BY marketplace_stock_daily_history.day
```

### driver.afd7eea265b8c691

```sql
SELECT marketplace_stock_daily_history.store_slug, marketplace_stock_daily_history.article, min(marketplace_stock_daily_history.day) AS day FROM marketplace_stock_daily_history WHERE marketplace_stock_daily_history.marketplace = ? AND marketplace_stock_daily_history.store_slug IN (?, ?, ?, ?, ?, ?, ?) AND marketplace_stock_daily_history.article != ? AND marketplace_stock_daily_history.scheme IN (?, ?) AND marketplace_stock_daily_history.quantity > ? AND marketplace_stock_daily_history.day <= ? GROUP BY marketplace_stock_daily_history.store_slug, marketplace_stock_daily_history.article
```

### driver.c6cd3275923e7588

```sql
SELECT marketplace_stock_daily_history.store_slug, marketplace_stock_daily_history.article, min(marketplace_stock_daily_history.day) AS day FROM marketplace_stock_daily_history WHERE marketplace_stock_daily_history.marketplace = ? AND marketplace_stock_daily_history.store_slug IN (?) AND marketplace_stock_daily_history.article != ? AND marketplace_stock_daily_history.scheme IN (?, ?) AND marketplace_stock_daily_history.quantity > ? AND marketplace_stock_daily_history.day <= ? GROUP BY marketplace_stock_daily_history.store_slug, marketplace_stock_daily_history.article
```

### driver.2f3e7a7d8b635518

```sql
SELECT mp_stock.scheme, mp_stock.quantity FROM mp_stock WHERE mp_stock.store_slug = ? AND mp_stock.marketplace = ? AND mp_stock.article = ? AND mp_stock.scheme IN (?, ?, ?)
```

### driver.c7d6a239d00afa7e

```sql
SELECT mp_warehouse_stock.scheme, mp_warehouse_stock.warehouse, mp_warehouse_stock.quantity FROM mp_warehouse_stock WHERE mp_warehouse_stock.store_slug = ? AND mp_warehouse_stock.marketplace = ? AND mp_warehouse_stock.article = ? AND mp_warehouse_stock.scheme IN (?, ?, ?)
```

### driver.73b4d1f57ec7998a

```sql
SELECT ozon_advertising_source_windows.payload FROM ozon_advertising_source_windows WHERE ozon_advertising_source_windows.store_slug IN (?) AND ozon_advertising_source_windows.period_from <= ? AND ozon_advertising_source_windows.period_to >= ?
```

### driver.c3d27f7105cad030

```sql
SELECT ozon_advertising_source_windows.payload FROM ozon_advertising_source_windows WHERE ozon_advertising_source_windows.store_slug IN (?, ?, ?, ?, ?, ?, ?) AND ozon_advertising_source_windows.period_from <= ? AND ozon_advertising_source_windows.period_to >= ?
```

### driver.dd0e76ae61cfdc67

```sql
SELECT d.source_day, CAST(p.value AS TEXT) AS product, json_extract(d.payload, ?) AS complete FROM ozon_analytics_funnel_daily d JOIN json_each(d.payload, ?) p ON json_extract(p.value, ?) = ? WHERE d.store_slug = ? AND d.source_day BETWEEN ? AND ?
```

### driver.27f1ce0afea40a88

```sql
SELECT ozon_buyout_daily.payload FROM ozon_buyout_daily JOIN (SELECT ozon_buyout_daily.store_slug AS store_slug, max(ozon_buyout_daily.day) AS day FROM ozon_buyout_daily WHERE ozon_buyout_daily.store_slug IN (?) AND ozon_buyout_daily.day <= ? GROUP BY ozon_buyout_daily.store_slug) AS anon_1 ON ozon_buyout_daily.store_slug = anon_1.store_slug AND ozon_buyout_daily.day = anon_1.day
```

### driver.9774f37a3e6d45ee

```sql
SELECT ozon_buyout_daily.payload FROM ozon_buyout_daily JOIN (SELECT ozon_buyout_daily.store_slug AS store_slug, max(ozon_buyout_daily.day) AS day FROM ozon_buyout_daily WHERE ozon_buyout_daily.store_slug IN (?, ?, ?, ?, ?, ?, ?) AND ozon_buyout_daily.day <= ? GROUP BY ozon_buyout_daily.store_slug) AS anon_1 ON ozon_buyout_daily.store_slug = anon_1.store_slug AND ozon_buyout_daily.day = anon_1.day
```

### driver.c3f4f44a1bba36f6

```sql
SELECT ozon_buyout_daily.payload FROM ozon_buyout_daily WHERE ozon_buyout_daily.store_slug = ? AND ozon_buyout_daily.day BETWEEN ? AND ?
```

### driver.0b2807ab46adc689

```sql
SELECT ozon_buyout_runs.store_slug, ozon_buyout_runs.attempted_at, ozon_buyout_runs.error FROM ozon_buyout_runs WHERE ozon_buyout_runs.store_slug IN (?, ?, ?, ?, ?, ?, ?)
```

### driver.8fab7015c37c987d

```sql
SELECT ozon_buyout_runs.store_slug, ozon_buyout_runs.attempted_at, ozon_buyout_runs.error FROM ozon_buyout_runs WHERE ozon_buyout_runs.store_slug IN (?)
```

### driver.805badbe65284a1e

```sql
SELECT ozon_cabinet_settings.store_slug, ozon_cabinet_settings.revision, ozon_cabinet_settings.payload, ozon_cabinet_settings.updated_at, ozon_cabinet_settings.updated_by FROM ozon_cabinet_settings WHERE ozon_cabinet_settings.store_slug IN (?)
```

### driver.87671b581754f6e4

```sql
SELECT ozon_cabinet_settings.store_slug, ozon_cabinet_settings.revision, ozon_cabinet_settings.payload, ozon_cabinet_settings.updated_at, ozon_cabinet_settings.updated_by FROM ozon_cabinet_settings WHERE ozon_cabinet_settings.store_slug IN (?, ?, ?, ?, ?, ?, ?)
```

### driver.87c2cf1f9c083727

```sql
SELECT ozon_fbo_commissions_current.store_slug, ozon_fbo_commissions_current.product_id, ozon_fbo_commissions_current.offer_id, ozon_fbo_commissions_current.payload FROM ozon_fbo_commissions_current WHERE ozon_fbo_commissions_current.store_slug IN (?, ?, ?, ?, ?, ?, ?)
```

### driver.9eea627800c45bec

```sql
SELECT ozon_fbo_commissions_current.store_slug, ozon_fbo_commissions_current.product_id, ozon_fbo_commissions_current.offer_id, ozon_fbo_commissions_current.payload FROM ozon_fbo_commissions_current WHERE ozon_fbo_commissions_current.store_slug IN (?)
```

### driver.2781abbd0bd0e006

```sql
SELECT sales_order_lines.store_slug, sales_order_lines.article, substr(sales_order_lines.ordered_at, ?, ?) AS day, sum(sales_order_lines.order_amount - sales_order_lines.cancelled_amount) AS amount, sum(sales_order_lines.order_amount) AS gross_amount, sum(sales_order_lines.cancelled_amount) AS cancelled_amount, sum(sales_order_lines.quantity - sales_order_lines.cancelled_quantity) AS ordered, sum(CASE WHEN (CASE WHEN (sales_order_lines.cancelled_quantity <= ?) THEN NULL WHEN (sales_order_lines.scheme = ?) THEN CASE WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? END WHEN (sales_order_lines.scheme = ? AND ((EXISTS (SELECT ozon_fbo_handoff.posting_number FROM ozon_fbo_handoff WHERE ozon_fbo_handoff.store_slug = sales_order_lines.store_slug AND ozon_fbo_handoff.posting_number = sales_order_lines.order_key)) OR substr(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?), ?), ?, ?) BETWEEN substr(sales_order_lines.ordered_at, ?, ?) AND ? OR CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?, ?))) THEN ? WHEN (sales_order_lines.scheme = ? AND CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?)) THEN ? END = ?) THEN sales_order_lines.cancelled_quantity ELSE ? END) AS cancelled_before, sum(CASE WHEN (CASE WHEN (sales_order_lines.cancelled_quantity <= ?) THEN NULL WHEN (sales_order_lines.scheme = ?) THEN CASE WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? END WHEN (sales_order_lines.scheme = ? AND ((EXISTS (SELECT ozon_fbo_handoff.posting_number FROM ozon_fbo_handoff WHERE ozon_fbo_handoff.store_slug = sales_order_lines.store_slug AND ozon_fbo_handoff.posting_number = sales_order_lines.order_key)) OR substr(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?), ?), ?, ?) BETWEEN substr(sales_order_lines.ordered_at, ?, ?) AND ? OR CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?, ?))) THEN ? WHEN (sales_order_lines.scheme = ? AND CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?)) THEN ? END = ?) THEN sales_order_lines.cancelled_quantity ELSE ? END) AS cancelled_after, sum(CASE WHEN (CASE WHEN (sales_order_lines.cancelled_quantity <= ?) THEN NULL WHEN (sales_order_lines.scheme = ?) THEN CASE WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? END WHEN (sales_order_lines.scheme = ? AND ((EXISTS (SELECT ozon_fbo_handoff.posting_number FROM ozon_fbo_handoff WHERE ozon_fbo_handoff.store_slug = sales_order_lines.store_slug AND ozon_fbo_handoff.posting_number = sales_order_lines.order_key)) OR substr(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?), ?), ?, ?) BETWEEN substr(sales_order_lines.ordered_at, ?, ?) AND ? OR CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?, ?))) THEN ? WHEN (sales_order_lines.scheme = ? AND CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?)) THEN ? END = ?) THEN sales_order_lines.cancelled_amount ELSE ? END) AS early_cancelled_amount, sum(sales_order_lines.sold_quantity) AS received, sum(sales_order_lines.cancelled_quantity) AS cancelled, sum(CASE WHEN (sales_order_lines.scheme = ?) THEN sales_order_lines.quantity ELSE ? END) AS fbs_ordered FROM sales_order_lines WHERE sales_order_lines.marketplace = ? AND sales_order_lines.store_slug IN (?, ?, ?, ?, ?, ?, ?) AND substr(sales_order_lines.ordered_at, ?, ?) BETWEEN ? AND ? GROUP BY sales_order_lines.store_slug, sales_order_lines.article, substr(sales_order_lines.ordered_at, ?, ?)
```

### driver.6bb27586a4b576d3

```sql
SELECT sales_order_lines.store_slug, sales_order_lines.article, substr(sales_order_lines.ordered_at, ?, ?) AS day, sum(sales_order_lines.order_amount - sales_order_lines.cancelled_amount) AS amount, sum(sales_order_lines.order_amount) AS gross_amount, sum(sales_order_lines.cancelled_amount) AS cancelled_amount, sum(sales_order_lines.quantity - sales_order_lines.cancelled_quantity) AS ordered, sum(CASE WHEN (CASE WHEN (sales_order_lines.cancelled_quantity <= ?) THEN NULL WHEN (sales_order_lines.scheme = ?) THEN CASE WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? END WHEN (sales_order_lines.scheme = ? AND ((EXISTS (SELECT ozon_fbo_handoff.posting_number FROM ozon_fbo_handoff WHERE ozon_fbo_handoff.store_slug = sales_order_lines.store_slug AND ozon_fbo_handoff.posting_number = sales_order_lines.order_key)) OR substr(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?), ?), ?, ?) BETWEEN substr(sales_order_lines.ordered_at, ?, ?) AND ? OR CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?, ?))) THEN ? WHEN (sales_order_lines.scheme = ? AND CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?)) THEN ? END = ?) THEN sales_order_lines.cancelled_quantity ELSE ? END) AS cancelled_before, sum(CASE WHEN (CASE WHEN (sales_order_lines.cancelled_quantity <= ?) THEN NULL WHEN (sales_order_lines.scheme = ?) THEN CASE WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? END WHEN (sales_order_lines.scheme = ? AND ((EXISTS (SELECT ozon_fbo_handoff.posting_number FROM ozon_fbo_handoff WHERE ozon_fbo_handoff.store_slug = sales_order_lines.store_slug AND ozon_fbo_handoff.posting_number = sales_order_lines.order_key)) OR substr(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?), ?), ?, ?) BETWEEN substr(sales_order_lines.ordered_at, ?, ?) AND ? OR CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?, ?))) THEN ? WHEN (sales_order_lines.scheme = ? AND CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?)) THEN ? END = ?) THEN sales_order_lines.cancelled_quantity ELSE ? END) AS cancelled_after, sum(CASE WHEN (CASE WHEN (sales_order_lines.cancelled_quantity <= ?) THEN NULL WHEN (sales_order_lines.scheme = ?) THEN CASE WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? END WHEN (sales_order_lines.scheme = ? AND ((EXISTS (SELECT ozon_fbo_handoff.posting_number FROM ozon_fbo_handoff WHERE ozon_fbo_handoff.store_slug = sales_order_lines.store_slug AND ozon_fbo_handoff.posting_number = sales_order_lines.order_key)) OR substr(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?), ?), ?, ?) BETWEEN substr(sales_order_lines.ordered_at, ?, ?) AND ? OR CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?, ?))) THEN ? WHEN (sales_order_lines.scheme = ? AND CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?)) THEN ? END = ?) THEN sales_order_lines.cancelled_amount ELSE ? END) AS early_cancelled_amount, sum(sales_order_lines.sold_quantity) AS received, sum(sales_order_lines.cancelled_quantity) AS cancelled, sum(CASE WHEN (sales_order_lines.scheme = ?) THEN sales_order_lines.quantity ELSE ? END) AS fbs_ordered FROM sales_order_lines WHERE sales_order_lines.marketplace = ? AND sales_order_lines.store_slug IN (?) AND substr(sales_order_lines.ordered_at, ?, ?) BETWEEN ? AND ? GROUP BY sales_order_lines.store_slug, sales_order_lines.article, substr(sales_order_lines.ordered_at, ?, ?)
```

### driver.ab2d02dc19b5c3dd

```sql
SELECT sales_order_lines.store_slug, sales_order_lines.article, substr(sales_order_lines.ordered_at, ?, ?) AS day, sum(sales_order_lines.order_amount - sales_order_lines.cancelled_amount) AS amount, sum(sales_order_lines.order_amount) AS gross_amount, sum(sales_order_lines.cancelled_amount) AS cancelled_amount, sum(sales_order_lines.quantity - sales_order_lines.cancelled_quantity) AS ordered, sum(CASE WHEN (CASE WHEN (sales_order_lines.cancelled_quantity <= ?) THEN NULL WHEN (sales_order_lines.scheme = ?) THEN CASE WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? END WHEN (sales_order_lines.scheme = ? AND ((EXISTS (SELECT ozon_fbo_handoff.posting_number FROM ozon_fbo_handoff WHERE ozon_fbo_handoff.store_slug = sales_order_lines.store_slug AND ozon_fbo_handoff.posting_number = sales_order_lines.order_key)) OR substr(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?), ?), ?, ?) BETWEEN substr(sales_order_lines.ordered_at, ?, ?) AND ? OR CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?, ?))) THEN ? WHEN (sales_order_lines.scheme = ? AND CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?)) THEN ? END = ?) THEN sales_order_lines.cancelled_quantity ELSE ? END) AS cancelled_before, sum(CASE WHEN (CASE WHEN (sales_order_lines.cancelled_quantity <= ?) THEN NULL WHEN (sales_order_lines.scheme = ?) THEN CASE WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? END WHEN (sales_order_lines.scheme = ? AND ((EXISTS (SELECT ozon_fbo_handoff.posting_number FROM ozon_fbo_handoff WHERE ozon_fbo_handoff.store_slug = sales_order_lines.store_slug AND ozon_fbo_handoff.posting_number = sales_order_lines.order_key)) OR substr(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?), ?), ?, ?) BETWEEN substr(sales_order_lines.ordered_at, ?, ?) AND ? OR CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?, ?))) THEN ? WHEN (sales_order_lines.scheme = ? AND CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?)) THEN ? END = ?) THEN sales_order_lines.cancelled_quantity ELSE ? END) AS cancelled_after, sum(CASE WHEN (CASE WHEN (sales_order_lines.cancelled_quantity <= ?) THEN NULL WHEN (sales_order_lines.scheme = ?) THEN CASE WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? WHEN (CAST(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?) AS VARCHAR) IN (?, ?)) THEN ? END WHEN (sales_order_lines.scheme = ? AND ((EXISTS (SELECT ozon_fbo_handoff.posting_number FROM ozon_fbo_handoff WHERE ozon_fbo_handoff.store_slug = sales_order_lines.store_slug AND ozon_fbo_handoff.posting_number = sales_order_lines.order_key)) OR substr(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?), ?), ?, ?) BETWEEN substr(sales_order_lines.ordered_at, ?, ?) AND ? OR CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?, ?))) THEN ? WHEN (sales_order_lines.scheme = ? AND CAST(coalesce(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?), JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)) AS VARCHAR) IN (?)) THEN ? END = ?) THEN sales_order_lines.cancelled_amount ELSE ? END) AS early_cancelled_amount, sum(sales_order_lines.sold_quantity) AS received, sum(sales_order_lines.cancelled_quantity) AS cancelled, sum(CASE WHEN (sales_order_lines.scheme = ?) THEN sales_order_lines.quantity ELSE ? END) AS fbs_ordered FROM sales_order_lines WHERE sales_order_lines.marketplace = ? AND sales_order_lines.store_slug IN (?) AND substr(sales_order_lines.ordered_at, ?, ?) BETWEEN ? AND ? AND sales_order_lines.article = ? GROUP BY sales_order_lines.store_slug, sales_order_lines.article, substr(sales_order_lines.ordered_at, ?, ?)
```

### driver.c284cbfd78d385b1

```sql
SELECT ozon_history_chart_settings.payload FROM ozon_history_chart_settings WHERE ozon_history_chart_settings.user_id = ?
```

### driver.32582ceb4ceca022

```sql
SELECT ozon_logistics_daily.store_slug, ozon_logistics_daily.payload FROM ozon_logistics_daily JOIN (SELECT ozon_logistics_runs.store_slug AS store_slug, max(ozon_logistics_runs.day) AS day FROM ozon_logistics_runs WHERE ozon_logistics_runs.store_slug IN (?) AND ozon_logistics_runs.day <= ? AND ozon_logistics_runs.completed_at IS NOT NULL GROUP BY ozon_logistics_runs.store_slug) AS anon_1 ON ozon_logistics_daily.store_slug = anon_1.store_slug AND ozon_logistics_daily.day = anon_1.day
```

### driver.9b6e6c2b88785989

```sql
SELECT ozon_logistics_daily.store_slug, ozon_logistics_daily.payload FROM ozon_logistics_daily JOIN (SELECT ozon_logistics_runs.store_slug AS store_slug, max(ozon_logistics_runs.day) AS day FROM ozon_logistics_runs WHERE ozon_logistics_runs.store_slug IN (?, ?, ?, ?, ?, ?, ?) AND ozon_logistics_runs.day <= ? AND ozon_logistics_runs.completed_at IS NOT NULL GROUP BY ozon_logistics_runs.store_slug) AS anon_1 ON ozon_logistics_daily.store_slug = anon_1.store_slug AND ozon_logistics_daily.day = anon_1.day
```

### driver.4b122559f3aed042

```sql
SELECT ozon_logistics_runs.store_slug, ozon_logistics_runs.day, ozon_logistics_runs.completed_at, ozon_logistics_runs.attempted_at, ozon_logistics_runs.error FROM ozon_logistics_runs WHERE ozon_logistics_runs.store_slug IN (?) AND ozon_logistics_runs.day = ?
```

### driver.fafb17600fbb8878

```sql
SELECT ozon_logistics_runs.store_slug, ozon_logistics_runs.day, ozon_logistics_runs.completed_at, ozon_logistics_runs.attempted_at, ozon_logistics_runs.error FROM ozon_logistics_runs WHERE ozon_logistics_runs.store_slug IN (?, ?, ?, ?, ?, ?, ?) AND ozon_logistics_runs.day = ?
```

### driver.07227a41c416caca

```sql
SELECT ozon_margin_daily.payload FROM ozon_margin_daily WHERE ozon_margin_daily.store_slug IN (?, ?, ?, ?, ?, ?, ?) AND ozon_margin_daily.day BETWEEN ? AND ?
```

### driver.490b49e7799564db

```sql
SELECT ozon_margin_daily.payload FROM ozon_margin_daily WHERE ozon_margin_daily.store_slug IN (?) AND ozon_margin_daily.day BETWEEN ? AND ?
```

### driver.be95bb9949425ee9

```sql
SELECT ozon_margin_daily.payload FROM ozon_margin_daily WHERE ozon_margin_daily.store_slug IN (?) AND ozon_margin_daily.day BETWEEN ? AND ? AND ozon_margin_daily.article = ?
```

### driver.0306de62b1fc8dae

```sql
SELECT ozon_order_days.payload FROM ozon_order_days WHERE ozon_order_days.store_slug IN (?) AND ozon_order_days.day >= ? AND ozon_order_days.day <= ?
```

### driver.1e58a51478829e05

```sql
SELECT ozon_order_days.payload FROM ozon_order_days WHERE ozon_order_days.store_slug IN (?)
```

### driver.60afa7381bde31ab

```sql
SELECT ozon_order_days.payload FROM ozon_order_days WHERE ozon_order_days.store_slug IN (?, ?, ?, ?, ?, ?, ?)
```

### driver.9d63a8ba314d4d08

```sql
SELECT ozon_prices_current.store_slug, ozon_prices_current.product_id, ozon_prices_current.offer_id, ozon_prices_current.payload FROM ozon_prices_current WHERE ozon_prices_current.store_slug IN (?, ?, ?, ?, ?, ?, ?)
```

### driver.9f9b143d9435d9d1

```sql
SELECT ozon_prices_current.store_slug, ozon_prices_current.product_id, ozon_prices_current.offer_id, ozon_prices_current.payload FROM ozon_prices_current WHERE ozon_prices_current.store_slug IN (?)
```

### driver.bc4c3be5a4acaa19

```sql
SELECT ozon_prices_daily.day, ozon_prices_daily.last_payload FROM ozon_prices_daily WHERE ozon_prices_daily.store_slug = ? AND ozon_prices_daily.product_id = ? AND ozon_prices_daily.offer_id = ? AND ozon_prices_daily.day BETWEEN ? AND ?
```

### driver.bd5062e22bdce3e7

```sql
SELECT sku, rating, reviews_count, synced_at FROM ozon_product_reputation WHERE store_slug=?
```

### driver.9ef5cafa944c4f5d

```sql
SELECT ozon_storage_daily.store_slug, ozon_storage_daily.payload FROM ozon_storage_daily JOIN (SELECT ozon_storage_runs.store_slug AS store_slug, max(ozon_storage_runs.day) AS day FROM ozon_storage_runs WHERE ozon_storage_runs.store_slug IN (?, ?, ?, ?, ?, ?, ?) AND ozon_storage_runs.day <= ? AND ozon_storage_runs.completed_at IS NOT NULL GROUP BY ozon_storage_runs.store_slug) AS anon_1 ON ozon_storage_daily.store_slug = anon_1.store_slug AND ozon_storage_daily.day = anon_1.day
```

### driver.d239be90a1e69c18

```sql
SELECT ozon_storage_daily.store_slug, ozon_storage_daily.payload FROM ozon_storage_daily JOIN (SELECT ozon_storage_runs.store_slug AS store_slug, max(ozon_storage_runs.day) AS day FROM ozon_storage_runs WHERE ozon_storage_runs.store_slug IN (?) AND ozon_storage_runs.day <= ? AND ozon_storage_runs.completed_at IS NOT NULL GROUP BY ozon_storage_runs.store_slug) AS anon_1 ON ozon_storage_daily.store_slug = anon_1.store_slug AND ozon_storage_daily.day = anon_1.day
```

### driver.1338c7c9b61a18fa

```sql
SELECT ozon_storage_runs.store_slug, ozon_storage_runs.day, ozon_storage_runs.completed_at, ozon_storage_runs.attempted_at, ozon_storage_runs.error FROM ozon_storage_runs WHERE ozon_storage_runs.store_slug IN (?, ?, ?, ?, ?, ?, ?) AND ozon_storage_runs.day = ?
```

### driver.2b2c103662e7164e

```sql
SELECT ozon_storage_runs.store_slug, ozon_storage_runs.day, ozon_storage_runs.completed_at, ozon_storage_runs.attempted_at, ozon_storage_runs.error FROM ozon_storage_runs WHERE ozon_storage_runs.store_slug IN (?) AND ozon_storage_runs.day = ?
```

### driver.307928fa0cf9bcbf

```sql
SELECT count(*) AS total, count(CASE WHEN (anon_1.min_route = anon_1.max_route AND anon_1.min_route = ?) THEN ? END) AS local, count(CASE WHEN (anon_1.min_route = anon_1.max_route AND anon_1.min_route = ?) THEN ? END) AS nonlocal_count FROM (SELECT min(CASE WHEN (nullif(trim(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?)), ?) IS NOT NULL AND nullif(trim(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?)), ?) IS NOT NULL) THEN CASE WHEN (nullif(trim(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?)), ?) = nullif(trim(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?)), ?)) THEN ? ELSE ? END END) AS min_route, max(CASE WHEN (nullif(trim(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?)), ?) IS NOT NULL AND nullif(trim(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?)), ?) IS NOT NULL) THEN CASE WHEN (nullif(trim(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?)), ?) = nullif(trim(JSON_EXTRACT(JSON_QUOTE(JSON_EXTRACT(CASE WHEN json_valid(sales_order_lines.raw_json) THEN sales_order_lines.raw_json END, ?)), ?)), ?)) THEN ? ELSE ? END END) AS max_route FROM sales_order_lines WHERE sales_order_lines.store_slug = ? AND sales_order_lines.marketplace = ? AND sales_order_lines.scheme = ? AND sales_order_lines.ordered_at >= ? AND sales_order_lines.ordered_at < ? GROUP BY sales_order_lines.order_key) AS anon_1
```

### driver.9c76e64708ab6b66

```sql
SELECT sales_order_lines.store_slug, sales_order_lines.article, min(substr(sales_order_lines.ordered_at, ?, ?)) AS day FROM sales_order_lines WHERE sales_order_lines.marketplace = ? AND sales_order_lines.store_slug IN (?) AND sales_order_lines.article IS NOT NULL AND sales_order_lines.article != ? AND sales_order_lines.quantity > ? AND substr(sales_order_lines.ordered_at, ?, ?) <= ? GROUP BY sales_order_lines.store_slug, sales_order_lines.article
```

### driver.b0c5f7e499687bb5

```sql
SELECT sales_order_lines.scheme, sales_order_lines.dispatch_warehouse, sum(CASE WHEN (sales_order_lines.ordered_at >= ?) THEN sales_order_lines.quantity ELSE ? END) AS week, sum(CASE WHEN (sales_order_lines.ordered_at >= ?) THEN sales_order_lines.quantity ELSE ? END) AS fortnight, sum(sales_order_lines.quantity) AS month FROM sales_order_lines WHERE sales_order_lines.store_slug = ? AND sales_order_lines.marketplace = ? AND sales_order_lines.article = ? AND sales_order_lines.scheme IN (?, ?) AND sales_order_lines.ordered_at >= ? AND sales_order_lines.ordered_at < ? GROUP BY sales_order_lines.scheme, sales_order_lines.dispatch_warehouse
```

### driver.de0228f4d6656cbc

```sql
SELECT sales_order_lines.store_slug, sales_order_lines.article, min(substr(sales_order_lines.ordered_at, ?, ?)) AS day FROM sales_order_lines WHERE sales_order_lines.marketplace = ? AND sales_order_lines.store_slug IN (?, ?, ?, ?, ?, ?, ?) AND sales_order_lines.article IS NOT NULL AND sales_order_lines.article != ? AND sales_order_lines.quantity > ? AND substr(sales_order_lines.ordered_at, ?, ?) <= ? GROUP BY sales_order_lines.store_slug, sales_order_lines.article
```

### driver.f288cf1e3b4e0159

```sql
SELECT substr(sales_order_lines.sold_at, ?, ?) AS day, sum(sales_order_lines.sold_quantity) AS units FROM sales_order_lines WHERE sales_order_lines.marketplace = ? AND sales_order_lines.store_slug = ? AND sales_order_lines.article = ? AND sales_order_lines.sold_at >= ? AND sales_order_lines.sold_at < ? GROUP BY substr(sales_order_lines.sold_at, ?, ?)
```

### driver.4498b08ed853dbee

```sql
SELECT sales_sync_state.store_slug FROM sales_sync_state WHERE sales_sync_state.marketplace = ? AND sales_sync_state.store_slug IN (?) AND sales_sync_state.ok = ?
```

### driver.ed0017031517cf17

```sql
SELECT sales_sync_state.store_slug FROM sales_sync_state WHERE sales_sync_state.marketplace = ? AND sales_sync_state.store_slug IN (?, ?, ?, ?, ?, ?, ?) AND sales_sync_state.ok = ?
```

### driver.2c9527212c56d15f

```sql
SELECT sessions.token AS sessions_token, sessions.user_id AS sessions_user_id, sessions.created_at AS sessions_created_at, sessions.expires_at AS sessions_expires_at FROM sessions WHERE sessions.token = ?
```

### driver.18a127b9e2766416

```sql
SELECT stock_items.mp_product_id FROM stock_items WHERE stock_items.store_slug = ? AND stock_items.marketplace = ? AND stock_items.article = ? AND stock_items.is_service = ?
```

### driver.32945a1a83ef90a2

```sql
SELECT stock_items.article, stock_items.mp_sku, stock_items.mp_product_id, stock_items.barcode FROM stock_items WHERE stock_items.store_slug = ? AND stock_items.marketplace = ?
```

### driver.91ebe8108ef9ac15

```sql
SELECT stock_items.mp_updated_at FROM stock_items WHERE stock_items.store_slug = ? AND stock_items.marketplace = ? AND stock_items.article = ?
```

### driver.9fcbbf24bf61bd30

```sql
SELECT article, barcode, name, mp_sku, mp_product_id, mp_updated_at, image_url FROM stock_items WHERE store_slug = ? AND marketplace = ? AND is_service = ? ORDER BY id
```

### driver.caab0fc024d524c6

```sql
SELECT stock_items.store_slug, stock_items.article FROM stock_items WHERE stock_items.marketplace = ? AND stock_items.store_slug IN (?) AND stock_items.is_service = ?
```

### driver.f0428f259d04c672

```sql
SELECT si.article, si.barcode, si.name, si.mp_updated_at, si.image_url, ff.total_qty AS ff_available, s0.quantity AS fbs_stock, s1.quantity AS rfbs_stock, s2.quantity AS fbo_stock FROM stock_items si LEFT JOIN mp_stock s0 ON s0.store_slug = si.store_slug AND s0.article = si.article AND s0.marketplace = ? AND s0.scheme = ? LEFT JOIN mp_stock s1 ON s1.store_slug = si.store_slug AND s1.article = si.article AND s1.marketplace = ? AND s1.scheme = ? LEFT JOIN mp_stock s2 ON s2.store_slug = si.store_slug AND s2.article = si.article AND s2.marketplace = ? AND s2.scheme = ? LEFT JOIN ( SELECT store_slug, article, SUM(quantity) AS total_qty FROM ff_stock WHERE marketplace = ? GROUP BY store_slug, article ) ff ON ff.store_slug = si.store_slug AND ff.article = si.article WHERE si.store_slug = ? AND si.marketplace = ? AND si.is_service = ? ORDER BY si.id
```

### driver.182ecf4674ea18ed

```sql
SELECT items.store_slug, items.article, source.purchase_price, source.fulfillment_cost, source.team_commission_percent, source.manager, source.tag_raw, source.goal_week, source.goal_day, source.stock_status, source.stock_end_week, source.abc_code, source.fact_sales, source.plan_sales, source.source_sheet_id, source.source_sheet_title, source.source_row, source.synced_at FROM stock_items items LEFT JOIN unit_economics_1c_source_values source ON source.stock_item_id=items.id WHERE items.store_slug IN (?, ?, ?, ?, ?, ?, ?) AND items.marketplace=? AND items.is_service=?
```

### driver.87951ab74f3d4a15

```sql
SELECT items.store_slug, items.article, source.purchase_price, source.fulfillment_cost, source.team_commission_percent, source.manager, source.tag_raw, source.goal_week, source.goal_day, source.stock_status, source.stock_end_week, source.abc_code, source.fact_sales, source.plan_sales, source.source_sheet_id, source.source_sheet_title, source.source_row, source.synced_at FROM stock_items items LEFT JOIN unit_economics_1c_source_values source ON source.stock_item_id=items.id WHERE items.store_slug IN (?) AND items.marketplace=? AND items.is_service=?
```

### driver.4f698e7a827d8b99

```sql
SELECT store_slug, scope, ok, error, checked_at FROM sync_health WHERE marketplace=? AND store_slug IN (?)
```

### driver.74cf6942ae4efc02

```sql
SELECT store_slug, scope, ok, error, checked_at FROM sync_health WHERE marketplace=? AND store_slug IN (?, ?, ?, ?, ?, ?, ?)
```

### driver.78d8caef27f81668

```sql
SELECT sync_health.scope, sync_health.checked_at, sync_health.ok FROM sync_health WHERE sync_health.store_slug = ? AND sync_health.marketplace = ? AND sync_health.scope IN (?, ?)
```

### driver.50825babd61e6f13

```sql
SELECT unit_economics_1c_product_settings.store_slug, unit_economics_1c_product_settings.marketplace, unit_economics_1c_product_settings.article, unit_economics_1c_product_settings.delivery_wb_rub, unit_economics_1c_product_settings.return_cost_rub, unit_economics_1c_product_settings.volume_l, unit_economics_1c_product_settings.storage_wb_rub, unit_economics_1c_product_settings.target_drr_percent, unit_economics_1c_product_settings.target_roi_percent, unit_economics_1c_product_settings.updated_at, unit_economics_1c_product_settings.updated_by_user_id, unit_economics_1c_product_settings.updated_by_name FROM unit_economics_1c_product_settings WHERE unit_economics_1c_product_settings.store_slug IN (?) AND unit_economics_1c_product_settings.marketplace = ?
```

### driver.68a94eee944b0be0

```sql
SELECT unit_economics_1c_product_settings.store_slug, unit_economics_1c_product_settings.marketplace, unit_economics_1c_product_settings.article, unit_economics_1c_product_settings.delivery_wb_rub, unit_economics_1c_product_settings.return_cost_rub, unit_economics_1c_product_settings.volume_l, unit_economics_1c_product_settings.storage_wb_rub, unit_economics_1c_product_settings.target_drr_percent, unit_economics_1c_product_settings.target_roi_percent, unit_economics_1c_product_settings.updated_at, unit_economics_1c_product_settings.updated_by_user_id, unit_economics_1c_product_settings.updated_by_name FROM unit_economics_1c_product_settings WHERE unit_economics_1c_product_settings.store_slug IN (?, ?, ?, ?, ?, ?, ?) AND unit_economics_1c_product_settings.marketplace = ?
```

### driver.d58911f67ab69b2d

```sql
SELECT unit_economics_1c_product_settings.store_slug, unit_economics_1c_product_settings.marketplace, unit_economics_1c_product_settings.article, unit_economics_1c_product_settings.delivery_wb_rub, unit_economics_1c_product_settings.return_cost_rub, unit_economics_1c_product_settings.volume_l, unit_economics_1c_product_settings.storage_wb_rub, unit_economics_1c_product_settings.target_drr_percent, unit_economics_1c_product_settings.target_roi_percent, unit_economics_1c_product_settings.updated_at, unit_economics_1c_product_settings.updated_by_user_id, unit_economics_1c_product_settings.updated_by_name FROM unit_economics_1c_product_settings WHERE unit_economics_1c_product_settings.marketplace = ? AND unit_economics_1c_product_settings.store_slug IN (?)
```

### driver.02d09de59c701090

```sql
SELECT users.id AS users_id, users.full_name AS users_full_name, users.google_email AS users_google_email, users.login AS users_login, users.password_hash AS users_password_hash, users.is_active AS users_is_active, users.created_at AS users_created_at FROM users WHERE users.id = ?
```

### driver.8bc121f4ca82a42e

```sql
PRAGMA query_only = OFF
```

### driver.c1620568ffc599ab

```sql
PRAGMA query_only = ON
```
