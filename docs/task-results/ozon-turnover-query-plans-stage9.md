# SQL-планы и контрольные выборки Ozon

Изолированные копии на PostgreSQL 17.5 и SQLite 3.49.1. Все 847 146 позиций, включая 116 044 позиции Ozon. Данные и значения параметров совпадают между версиями. Для оборота измерены 1, 7 и 30 завершённых дней до 25.10.2026. Склад и маршрут берутся за 25.09–24.10 включительно. В обороте учтены обе схемы, в маршрутах только FBO. В копии нет строк handoff; влияние позднего handoff дополнительно проверено интеграционным тестом на обеих СУБД.

## Селективность и стоимость чтения

В ячейках времени — медиана трёх отдельных вызовов репозитория в миллисекундах (8 → 9). Состояния уже предоставлены микротесту оборота и локальности. Размер — сумма длин текстовых представлений непустых полей результата SQL, служит оценкой объёма; бинарный сетевой протокол имеет другой размер. В JSON лежат также полные SQL, отдельные замеры драйвера, sync execute/fetchall, построения DTO по полученным строкам, ожидания соединения, CPU и RSS для каждого сценария.

| Область | Входные позиции | Строк результата SQL | Полезные байты, этап 9 PG | SQLite, мс | PostgreSQL, мс |
|---|---:|---:|---:|---:|---:|
| item1 | 50 | 1 | 64 | 7,51 → 6,82 | 7,72 → 4,98 |
| item7 | 751 | 7 | 452 | 15 → 12 | 52 → 22 |
| item30 | 1152 | 30 | 1820 | 22 → 15 | 72 → 30 |
| store1 | 213 | 38 | 2073 | 76 → 8,61 | 17 → 6,33 |
| store7 | 2093 | 311 | 17566 | 97 → 21 | 94 → 38 |
| store30 | 6762 | 1160 | 65585 | 140 → 52 | 227 → 98 |
| all1 | 1413 | 272 | 13821 | 37 → 17 | 115 → 21 |
| all7 | 11227 | 2089 | 107757 | 142 → 77 | 413 → 139 |
| all30 | 39814 | 8544 | 439642 | 526 → 269 | 1 099 → 476 |
| locality1 | 6348 | 1 | 21 | 115 → 42 | 462 → 117 |
| locality7 | 38462 | 7 | 119 | 679 → 211 | 2 671 → 640 |
| warehouse | 1152 | 121 | 3552 | 44 → 42 | 38 → 62 |

## Индексы и статистика PostgreSQL

Таблица заказов занимает 1170.1 МиБ, с TOAST и индексами 1496.7 МиБ. Ограничения — PK позиции и PK передачи. В профиле раздел database.pg.stats содержит n_distinct, null_frac и среднюю ширину каждого поля после ANALYZE. Встроенный планировщик сам выбирал планы; настройки enable_seqscan и принудительные индексы не использовались.

| Индекс | Колонки | МиБ |
|---|---|---:|
| sales_order_lines_pkey | (store_slug, marketplace, order_key, line_key) | 92.87 |
| idx_sales_order_lines_returned | (marketplace, store_slug, returned_at) | 5.88 |
| idx_sales_order_lines_ordered | (marketplace, store_slug, ordered_at) | 57.32 |
| idx_sales_order_lines_sold | (marketplace, store_slug, sold_at) | 49.95 |
| idx_sales_article_ordered | (marketplace, store_slug, article, ordered_at) | 116.65 |
| ozon_fbo_handoff_pkey | (store_slug, posting_number) | 0.01 |

Новые индексы не требуются. Полный ключ по дате заказа и его артикульный вариант уже есть. PK handoff покрывает коррелированный поиск. В отдельной пробе продаж магазин использовал idx_sales_order_lines_sold, товар — отбор по существующему индексу артикула с последующей проверкой даты продажи. Разрез sold_at не участвует в обороте заказа. Дополнительный индекс потребовал бы обновления при каждой вставке и изменениях даты продажи; один существующий артикульный индекс занимает около 117 МиБ. Измерений реальной записи с гипотетическим индексом не проводили. Миграция и откат DDL не требуются.

## Извлечение JSON

Медианы пяти отдельных запросов на trusthome за 30 завершённых дней. Сравнение принудительного извлечения одного поля с чтением order_key того же набора. Для полей отмены ограничили строки фактическими отменами по схеме, для маршрута использовали все позиции FBO. Измерение включает отбор строк и функцию длины.

| Поле | Строк | SQLite контроль → поле, мс | PostgreSQL контроль → поле, мс |
|---|---:|---:|---:|
| cancellation.cancelled_after_ship | 17 | 13 → 13 | 1,26 → 1,47 |
| cancellation.cancel_reason_id | 1540 | 14 → 17 | 1,85 → 16 |
| cancel_reason_id | 1540 | 14 → 17 | 1,74 → 16 |
| analytics_data.fact_delivery_date | 1540 | 13 → 17 | 1,65 → 16 |
| fact_delivery_date | 1540 | 14 → 17 | 1,79 → 16 |
| financial_data.cluster_from | 6348 | 14 → 28 | 2,15 → 57 |
| financial_data.cluster_to | 6348 | 13 → 27 | 2,00 → 57 |

## Планы фактических запросов

Ниже вывод EXPLAIN (ANALYZE, BUFFERS, TIMING OFF) для PostgreSQL и EXPLAIN QUERY PLAN для SQLite. У PostgreSQL есть общее время выполнения и фактические строки на узлах. SQLite QUERY PLAN не выдаёт фактических строк; вход сосчитан отдельным COUNT на том же фильтре. Связанные обращения к handoff видны в подпланах, где loops может равняться нулю.

### pg · этап 8

#### item1

```text
GroupAggregate  (cost=35.44..35.87 rows=1 width=155) (actual rows=1 loops=1)
  Group Key: (substr((sales_order_lines.ordered_at)::text, 1, 10))
  Buffers: shared hit=1152
  ->  Sort  (cost=35.44..35.45 rows=1 width=1083) (actual rows=50 loops=1)
        Sort Key: (substr((sales_order_lines.ordered_at)::text, 1, 10))
        Sort Method: quicksort  Memory: 94kB
        Buffers: shared hit=1152
        ->  Index Scan using idx_sales_article_ordered on sales_order_lines  (cost=0.55..35.43 rows=1 width=1083) (actual rows=50 loops=1)
              Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text) AND ((article)::text = '5502433309'::text))
              Filter: ((substr((ordered_at)::text, 1, 10) >= '2026-10-24'::text) AND (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text))
              Rows Removed by Filter: 1692
              Buffers: shared hit=1152
  SubPlan 1
    ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=19)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 3
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_1  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=19)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 5
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_2  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=19)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
Planning:
  Buffers: shared hit=9
Planning Time: 0.309 ms
Execution Time: 3.277 ms
```

#### item7

```text
GroupAggregate  (cost=35.44..35.87 rows=1 width=155) (actual rows=7 loops=1)
  Group Key: (substr((sales_order_lines.ordered_at)::text, 1, 10))
  Buffers: shared hit=1152
  ->  Sort  (cost=35.44..35.45 rows=1 width=1083) (actual rows=751 loops=1)
        Sort Key: (substr((sales_order_lines.ordered_at)::text, 1, 10))
        Sort Method: quicksort  Memory: 1066kB
        Buffers: shared hit=1152
        ->  Index Scan using idx_sales_article_ordered on sales_order_lines  (cost=0.55..35.43 rows=1 width=1083) (actual rows=751 loops=1)
              Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text) AND ((article)::text = '5502433309'::text))
              Filter: ((substr((ordered_at)::text, 1, 10) >= '2026-10-18'::text) AND (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text))
              Rows Removed by Filter: 991
              Buffers: shared hit=1152
  SubPlan 1
    ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=343)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 3
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_1  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=343)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 5
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_2  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=343)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
Planning:
  Buffers: shared hit=9
Planning Time: 0.305 ms
Execution Time: 45.956 ms
```

#### item30

```text
GroupAggregate  (cost=35.44..35.87 rows=1 width=155) (actual rows=30 loops=1)
  Group Key: (substr((sales_order_lines.ordered_at)::text, 1, 10))
  Buffers: shared hit=1278
  ->  Sort  (cost=35.44..35.45 rows=1 width=1083) (actual rows=1152 loops=1)
        Sort Key: (substr((sales_order_lines.ordered_at)::text, 1, 10))
        Sort Method: quicksort  Memory: 1599kB
        Buffers: shared hit=1152
        ->  Index Scan using idx_sales_article_ordered on sales_order_lines  (cost=0.55..35.43 rows=1 width=1083) (actual rows=1152 loops=1)
              Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text) AND ((article)::text = '5502433309'::text))
              Filter: ((substr((ordered_at)::text, 1, 10) >= '2026-09-25'::text) AND (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text))
              Rows Removed by Filter: 590
              Buffers: shared hit=1152
  SubPlan 1
    ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=498)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 3
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_1  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=498)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 5
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_2  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=498)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
Planning:
  Buffers: shared hit=9
Planning Time: 0.275 ms
Execution Time: 64.103 ms
```

#### store1

```text
GroupAggregate  (cost=13060.10..13068.22 rows=19 width=155) (actual rows=38 loops=1)
  Group Key: sales_order_lines.article, (substr((sales_order_lines.ordered_at)::text, 1, 10))
  Buffers: shared hit=4968 read=9
  ->  Sort  (cost=13060.10..13060.15 rows=19 width=1083) (actual rows=213 loops=1)
        Sort Key: sales_order_lines.article, (substr((sales_order_lines.ordered_at)::text, 1, 10))
        Sort Method: quicksort  Memory: 315kB
        Buffers: shared hit=4968 read=9
        ->  Bitmap Heap Scan on sales_order_lines  (cost=53.45..13059.70 rows=19 width=1083) (actual rows=213 loops=1)
              Recheck Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text))
              Filter: ((substr((ordered_at)::text, 1, 10) >= '2026-10-24'::text) AND (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text))
              Rows Removed by Filter: 19210
              Heap Blocks: exact=4959
              Buffers: shared hit=4968 read=9
              ->  Bitmap Index Scan on idx_sales_order_lines_returned  (cost=0.00..53.45 rows=3702 width=0) (actual rows=19423 loops=1)
                    Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text))
                    Buffers: shared hit=18
  SubPlan 1
    ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=41)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 3
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_1  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=41)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 5
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_2  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=41)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
Planning:
  Buffers: shared hit=9
Planning Time: 0.278 ms
Execution Time: 11.511 ms
```

#### store7

```text
GroupAggregate  (cost=13060.10..13068.22 rows=19 width=155) (actual rows=311 loops=1)
  Group Key: sales_order_lines.article, (substr((sales_order_lines.ordered_at)::text, 1, 10))
  Buffers: shared hit=4977
  ->  Sort  (cost=13060.10..13060.15 rows=19 width=1083) (actual rows=2093 loops=1)
        Sort Key: sales_order_lines.article, (substr((sales_order_lines.ordered_at)::text, 1, 10))
        Sort Method: quicksort  Memory: 2962kB
        Buffers: shared hit=4977
        ->  Bitmap Heap Scan on sales_order_lines  (cost=53.45..13059.70 rows=19 width=1083) (actual rows=2093 loops=1)
              Recheck Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text))
              Filter: ((substr((ordered_at)::text, 1, 10) >= '2026-10-18'::text) AND (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text))
              Rows Removed by Filter: 17330
              Heap Blocks: exact=4959
              Buffers: shared hit=4977
              ->  Bitmap Index Scan on idx_sales_order_lines_returned  (cost=0.00..53.45 rows=3702 width=0) (actual rows=19423 loops=1)
                    Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text))
                    Buffers: shared hit=18
  SubPlan 1
    ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=577)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 3
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_1  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=577)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 5
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_2  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=577)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
Planning:
  Buffers: shared hit=9
Planning Time: 0.304 ms
Execution Time: 89.660 ms
```

#### store30

```text
GroupAggregate  (cost=13060.10..13068.22 rows=19 width=155) (actual rows=1160 loops=1)
  Group Key: sales_order_lines.article, (substr((sales_order_lines.ordered_at)::text, 1, 10))
  Buffers: shared hit=5355, temp read=1163 written=1165
  ->  Sort  (cost=13060.10..13060.15 rows=19 width=1083) (actual rows=6762 loops=1)
        Sort Key: sales_order_lines.article, (substr((sales_order_lines.ordered_at)::text, 1, 10))
        Sort Method: external merge  Disk: 9304kB
        Buffers: shared hit=4977, temp read=1163 written=1165
        ->  Bitmap Heap Scan on sales_order_lines  (cost=53.45..13059.70 rows=19 width=1083) (actual rows=6762 loops=1)
              Recheck Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text))
              Filter: ((substr((ordered_at)::text, 1, 10) >= '2026-09-25'::text) AND (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text))
              Rows Removed by Filter: 12661
              Heap Blocks: exact=4959
              Buffers: shared hit=4977
              ->  Bitmap Index Scan on idx_sales_order_lines_returned  (cost=0.00..53.45 rows=3702 width=0) (actual rows=19423 loops=1)
                    Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text))
                    Buffers: shared hit=18
  SubPlan 1
    ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=1540)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 3
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_1  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=1540)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 5
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_2  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=1540)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
Planning:
  Buffers: shared hit=9
Planning Time: 0.291 ms
Execution Time: 206.812 ms
```

#### all1

```text
GroupAggregate  (cost=156300.20..156611.34 rows=572 width=155) (actual rows=272 loops=1)
  Group Key: sales_order_lines.store_slug, sales_order_lines.article, (substr((sales_order_lines.ordered_at)::text, 1, 10))
  Buffers: shared hit=13 read=28538 written=72
  ->  Gather Merge  (cost=156300.20..156366.81 rows=572 width=1083) (actual rows=1413 loops=1)
        Workers Planned: 2
        Workers Launched: 2
        Buffers: shared hit=13 read=28538 written=72
        ->  Sort  (cost=155300.17..155300.77 rows=238 width=1083) (actual rows=471 loops=3)
              Sort Key: sales_order_lines.store_slug, sales_order_lines.article, (substr((sales_order_lines.ordered_at)::text, 1, 10))
              Sort Method: quicksort  Memory: 775kB
              Buffers: shared hit=13 read=28538 written=72
              Worker 0:  Sort Method: quicksort  Memory: 640kB
              Worker 1:  Sort Method: quicksort  Memory: 648kB
              ->  Parallel Bitmap Heap Scan on sales_order_lines  (cost=1542.99..155290.78 rows=238 width=1083) (actual rows=471 loops=3)
                    Recheck Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = ANY ('{gogol,rimili,rockkiddo,sokoloff,toyka,tris,trusthome}'::text[])))
                    Filter: ((substr((ordered_at)::text, 1, 10) >= '2026-10-24'::text) AND (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text))
                    Rows Removed by Filter: 38210
                    Heap Blocks: exact=11745
                    Buffers: shared read=28535 written=72
                    ->  Bitmap Index Scan on idx_sales_order_lines_returned  (cost=0.00..1542.85 rows=114387 width=0) (actual rows=116044 loops=1)
                          Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = ANY ('{gogol,rimili,rockkiddo,sokoloff,toyka,tris,trusthome}'::text[])))
                          Buffers: shared read=97
  SubPlan 1
    ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=210)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 3
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_1  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=210)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 5
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_2  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=210)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
Planning:
  Buffers: shared hit=6 read=3
Planning Time: 0.451 ms
Execution Time: 109.087 ms
```

#### all7

```text
GroupAggregate  (cost=156300.20..156611.34 rows=572 width=155) (actual rows=2089 loops=1)
  Group Key: sales_order_lines.store_slug, sales_order_lines.article, (substr((sales_order_lines.ordered_at)::text, 1, 10))
  Buffers: shared hit=13 read=28538 written=198, temp read=1967 written=1970
  ->  Gather Merge  (cost=156300.20..156366.81 rows=572 width=1083) (actual rows=11227 loops=1)
        Workers Planned: 2
        Workers Launched: 2
        Buffers: shared hit=13 read=28538 written=198, temp read=1967 written=1970
        ->  Sort  (cost=155300.17..155300.77 rows=238 width=1083) (actual rows=3742 loops=3)
              Sort Key: sales_order_lines.store_slug, sales_order_lines.article, (substr((sales_order_lines.ordered_at)::text, 1, 10))
              Sort Method: external merge  Disk: 6104kB
              Buffers: shared hit=13 read=28538 written=198, temp read=1967 written=1970
              Worker 0:  Sort Method: external merge  Disk: 4776kB
              Worker 1:  Sort Method: external merge  Disk: 4856kB
              ->  Parallel Bitmap Heap Scan on sales_order_lines  (cost=1542.99..155290.78 rows=238 width=1083) (actual rows=3742 loops=3)
                    Recheck Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = ANY ('{gogol,rimili,rockkiddo,sokoloff,toyka,tris,trusthome}'::text[])))
                    Filter: ((substr((ordered_at)::text, 1, 10) >= '2026-10-18'::text) AND (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text))
                    Rows Removed by Filter: 34939
                    Heap Blocks: exact=12930
                    Buffers: shared read=28535 written=198
                    ->  Bitmap Index Scan on idx_sales_order_lines_returned  (cost=0.00..1542.85 rows=114387 width=0) (actual rows=116044 loops=1)
                          Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = ANY ('{gogol,rimili,rockkiddo,sokoloff,toyka,tris,trusthome}'::text[])))
                          Buffers: shared read=97
  SubPlan 1
    ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=1886)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 3
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_1  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=1886)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 5
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_2  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=1886)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
Planning:
  Buffers: shared hit=6 read=3
Planning Time: 0.341 ms
Execution Time: 339.571 ms
```

#### all30

```text
GroupAggregate  (cost=156300.20..156611.34 rows=572 width=155) (actual rows=8544 loops=1)
  Group Key: sales_order_lines.store_slug, sales_order_lines.article, (substr((sales_order_lines.ordered_at)::text, 1, 10))
  Buffers: shared hit=1435 read=28538 written=274, temp read=7123 written=7136
  ->  Gather Merge  (cost=156300.20..156366.81 rows=572 width=1083) (actual rows=39814 loops=1)
        Workers Planned: 2
        Workers Launched: 2
        Buffers: shared hit=13 read=28538 written=274, temp read=7123 written=7136
        ->  Sort  (cost=155300.17..155300.77 rows=238 width=1083) (actual rows=13271 loops=3)
              Sort Key: sales_order_lines.store_slug, sales_order_lines.article, (substr((sales_order_lines.ordered_at)::text, 1, 10))
              Sort Method: external merge  Disk: 20392kB
              Buffers: shared hit=13 read=28538 written=274, temp read=7123 written=7136
              Worker 0:  Sort Method: external merge  Disk: 18376kB
              Worker 1:  Sort Method: external merge  Disk: 18216kB
              ->  Parallel Bitmap Heap Scan on sales_order_lines  (cost=1542.99..155290.78 rows=238 width=1083) (actual rows=13271 loops=3)
                    Recheck Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = ANY ('{gogol,rimili,rockkiddo,sokoloff,toyka,tris,trusthome}'::text[])))
                    Filter: ((substr((ordered_at)::text, 1, 10) >= '2026-09-25'::text) AND (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text))
                    Rows Removed by Filter: 25410
                    Heap Blocks: exact=11697
                    Buffers: shared read=28535 written=274
                    ->  Bitmap Index Scan on idx_sales_order_lines_returned  (cost=0.00..1542.85 rows=114387 width=0) (actual rows=116044 loops=1)
                          Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = ANY ('{gogol,rimili,rockkiddo,sokoloff,toyka,tris,trusthome}'::text[])))
                          Buffers: shared read=97
  SubPlan 1
    ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=7180)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 3
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_1  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=7180)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  SubPlan 5
    ->  Seq Scan on ozon_fbo_handoff ozon_fbo_handoff_2  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=7180)
          Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
Planning:
  Buffers: shared hit=6 read=3
Planning Time: 0.515 ms
Execution Time: 1535.214 ms
```

#### locality1

```text
Aggregate  (cost=698.45..698.46 rows=1 width=24) (actual rows=1 loops=1)
  Buffers: shared hit=5691, temp read=1014 written=1016
  ->  GroupAggregate  (cost=669.98..693.91 rows=165 width=46) (actual rows=6348 loops=1)
        Group Key: sales_order_lines.order_key
        Buffers: shared hit=5691, temp read=1014 written=1016
        ->  Sort  (cost=669.98..670.40 rows=165 width=950) (actual rows=6348 loops=1)
              Sort Key: sales_order_lines.order_key
              Sort Method: external merge  Disk: 8112kB
              Buffers: shared hit=2091, temp read=1014 written=1016
              ->  Index Scan using idx_sales_order_lines_ordered on sales_order_lines  (cost=0.42..663.91 rows=165 width=950) (actual rows=6348 loops=1)
                    Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
                    Filter: ((scheme)::text = 'fbo'::text)
                    Rows Removed by Filter: 414
                    Buffers: shared hit=2091
Planning Time: 0.224 ms
Execution Time: 835.343 ms
```

#### locality7

Запрос 1.

```text
Aggregate  (cost=32.75..32.76 rows=1 width=24) (actual rows=1 loops=1)
  Buffers: shared hit=231
  ->  GroupAggregate  (cost=31.54..32.56 rows=7 width=46) (actual rows=588 loops=1)
        Group Key: sales_order_lines.order_key
        Buffers: shared hit=231
        ->  Sort  (cost=31.54..31.56 rows=7 width=950) (actual rows=588 loops=1)
              Sort Key: sales_order_lines.order_key
              Sort Method: quicksort  Memory: 794kB
              Buffers: shared hit=207
              ->  Index Scan using idx_sales_order_lines_ordered on sales_order_lines  (cost=0.42..31.44 rows=7 width=950) (actual rows=588 loops=1)
                    Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'gogol'::text) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
                    Filter: ((scheme)::text = 'fbo'::text)
                    Rows Removed by Filter: 53
                    Buffers: shared hit=207
Planning Time: 0.211 ms
Execution Time: 83.629 ms
```

Запрос 2.

```text
Aggregate  (cost=7696.64..7696.65 rows=1 width=24) (actual rows=1 loops=1)
  Buffers: shared hit=5953
  ->  HashAggregate  (cost=7624.71..7643.89 rows=1918 width=46) (actual rows=5273 loops=1)
        Group Key: sales_order_lines.order_key
        Batches: 1  Memory Usage: 721kB
        Buffers: shared hit=5953
        ->  Bitmap Heap Scan on sales_order_lines  (cost=102.74..7370.58 rows=1918 width=950) (actual rows=5273 loops=1)
              Recheck Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'rimili'::text) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
              Filter: ((scheme)::text = 'fbo'::text)
              Heap Blocks: exact=1422
              Buffers: shared hit=1489
              ->  Bitmap Index Scan on idx_sales_order_lines_ordered  (cost=0.00..102.26 rows=1989 width=0) (actual rows=5273 loops=1)
                    Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'rimili'::text) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
                    Buffers: shared hit=67
Planning Time: 0.228 ms
Execution Time: 637.044 ms
```

Запрос 3.

```text
Aggregate  (cost=3613.44..3613.45 rows=1 width=24) (actual rows=1 loops=1)
  Buffers: shared hit=2856, temp read=128 written=287
  ->  HashAggregate  (cost=3580.97..3589.63 rows=866 width=46) (actual rows=9077 loops=1)
        Group Key: sales_order_lines.order_key
        Batches: 5  Memory Usage: 1201kB  Disk Usage: 1576kB
        Buffers: shared hit=2856, temp read=128 written=287
        ->  Index Scan using idx_sales_order_lines_ordered on sales_order_lines  (cost=0.42..3466.22 rows=866 width=950) (actual rows=9077 loops=1)
              Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'rockkiddo'::text) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
              Filter: ((scheme)::text = 'fbo'::text)
              Rows Removed by Filter: 242
              Buffers: shared hit=2712
Planning Time: 0.233 ms
Execution Time: 1150.184 ms
```

Запрос 4.

```text
Aggregate  (cost=221.99..222.00 rows=1 width=24) (actual rows=1 loops=1)
  Buffers: shared hit=254
  ->  GroupAggregate  (cost=213.02..220.56 rows=52 width=46) (actual rows=306 loops=1)
        Group Key: sales_order_lines.order_key
        Buffers: shared hit=254
        ->  Sort  (cost=213.02..213.15 rows=52 width=950) (actual rows=306 loops=1)
              Sort Key: sales_order_lines.order_key
              Sort Method: quicksort  Memory: 447kB
              Buffers: shared hit=182
              ->  Index Scan using idx_sales_order_lines_ordered on sales_order_lines  (cost=0.42..211.53 rows=52 width=950) (actual rows=306 loops=1)
                    Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'sokoloff'::text) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
                    Filter: ((scheme)::text = 'fbo'::text)
                    Rows Removed by Filter: 30
                    Buffers: shared hit=182
Planning Time: 0.209 ms
Execution Time: 35.153 ms
```

Запрос 5.

```text
Aggregate  (cost=747.03..747.04 rows=1 width=24) (actual rows=1 loops=1)
  Buffers: shared hit=14
  ->  GroupAggregate  (cost=716.49..742.16 rows=177 width=46) (actual rows=13 loops=1)
        Group Key: sales_order_lines.order_key
        Buffers: shared hit=14
        ->  Sort  (cost=716.49..716.94 rows=177 width=950) (actual rows=13 loops=1)
              Sort Key: sales_order_lines.order_key
              Sort Method: quicksort  Memory: 42kB
              Buffers: shared hit=14
              ->  Index Scan using idx_sales_order_lines_ordered on sales_order_lines  (cost=0.42..709.88 rows=177 width=950) (actual rows=13 loops=1)
                    Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'toyka'::text) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
                    Filter: ((scheme)::text = 'fbo'::text)
                    Buffers: shared hit=14
Planning Time: 0.190 ms
Execution Time: 1.659 ms
```

Запрос 6.

```text
Aggregate  (cost=7670.80..7670.81 rows=1 width=24) (actual rows=1 loops=1)
  Buffers: shared hit=12990, temp read=1408 written=2519
  ->  HashAggregate  (cost=7599.14..7618.25 rows=1911 width=46) (actual rows=16857 loops=1)
        Group Key: sales_order_lines.order_key
        Batches: 5  Memory Usage: 1457kB  Disk Usage: 11816kB
        Buffers: shared hit=12990, temp read=1408 written=2519
        ->  Bitmap Heap Scan on sales_order_lines  (cost=102.63..7345.93 rows=1911 width=950) (actual rows=16857 loops=1)
              Recheck Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'tris'::text) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
              Filter: ((scheme)::text = 'fbo'::text)
              Rows Removed by Filter: 613
              Heap Blocks: exact=4473
              Buffers: shared hit=4686
              ->  Bitmap Index Scan on idx_sales_order_lines_ordered  (cost=0.00..102.16 rows=1982 width=0) (actual rows=17470 loops=1)
                    Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'tris'::text) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
                    Buffers: shared hit=213
Planning Time: 0.244 ms
Execution Time: 3187.626 ms
```

Запрос 7.

```text
Aggregate  (cost=698.45..698.46 rows=1 width=24) (actual rows=1 loops=1)
  Buffers: shared hit=5691, temp read=1014 written=1016
  ->  GroupAggregate  (cost=669.98..693.91 rows=165 width=46) (actual rows=6348 loops=1)
        Group Key: sales_order_lines.order_key
        Buffers: shared hit=5691, temp read=1014 written=1016
        ->  Sort  (cost=669.98..670.40 rows=165 width=950) (actual rows=6348 loops=1)
              Sort Key: sales_order_lines.order_key
              Sort Method: external merge  Disk: 8112kB
              Buffers: shared hit=2091, temp read=1014 written=1016
              ->  Index Scan using idx_sales_order_lines_ordered on sales_order_lines  (cost=0.42..663.91 rows=165 width=950) (actual rows=6348 loops=1)
                    Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
                    Filter: ((scheme)::text = 'fbo'::text)
                    Rows Removed by Filter: 414
                    Buffers: shared hit=2091
Planning Time: 0.219 ms
Execution Time: 795.740 ms
```

#### warehouse

```text
GroupAggregate  (cost=8.59..8.62 rows=1 width=55) (actual rows=121 loops=1)
  Group Key: scheme, dispatch_warehouse
  Buffers: shared hit=711
  ->  Sort  (cost=8.59..8.60 rows=1 width=61) (actual rows=1152 loops=1)
        Sort Key: scheme, dispatch_warehouse
        Sort Method: quicksort  Memory: 139kB
        Buffers: shared hit=711
        ->  Index Scan using idx_sales_article_ordered on sales_order_lines  (cost=0.55..8.58 rows=1 width=61) (actual rows=1152 loops=1)
              Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text) AND ((article)::text = '5502433309'::text) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
              Filter: ((scheme)::text = ANY ('{fbo,fbs}'::text[]))
              Buffers: shared hit=711
Planning:
  Buffers: shared hit=3
Planning Time: 0.173 ms
Execution Time: 1.406 ms
```

### pg · этап 9

#### item1

```text
GroupAggregate  (cost=8.74..8.80 rows=1 width=176) (actual rows=1 loops=1)
  Group Key: classified.store_slug, classified.article, classified.day
  Buffers: shared hit=45
  CTE classified
    ->  Index Scan using idx_sales_article_ordered on sales_order_lines  (cost=0.55..8.71 rows=1 width=139) (actual rows=50 loops=1)
          Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text) AND ((article)::text = '5502433309'::text) AND ((ordered_at)::text >= '2026-10-24'::text) AND ((ordered_at)::text < '2026-10-25'::text))
          Filter: (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text)
          Buffers: shared hit=45
          SubPlan 1
            ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=19)
                  Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  ->  Sort  (cost=0.03..0.04 rows=1 width=188) (actual rows=50 loops=1)
        Sort Key: classified.store_slug, classified.article, classified.day
        Sort Method: quicksort  Memory: 29kB
        Buffers: shared hit=45
        ->  CTE Scan on classified  (cost=0.00..0.02 rows=1 width=188) (actual rows=50 loops=1)
              Buffers: shared hit=45
Planning:
  Buffers: shared hit=2
Planning Time: 0.259 ms
Execution Time: 1.084 ms
```

#### item7

```text
GroupAggregate  (cost=8.74..8.80 rows=1 width=176) (actual rows=7 loops=1)
  Group Key: classified.store_slug, classified.article, classified.day
  Buffers: shared hit=391
  CTE classified
    ->  Index Scan using idx_sales_article_ordered on sales_order_lines  (cost=0.55..8.71 rows=1 width=139) (actual rows=751 loops=1)
          Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text) AND ((article)::text = '5502433309'::text) AND ((ordered_at)::text >= '2026-10-18'::text) AND ((ordered_at)::text < '2026-10-25'::text))
          Filter: (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text)
          Buffers: shared hit=391
          SubPlan 1
            ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=343)
                  Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  ->  Sort  (cost=0.03..0.04 rows=1 width=188) (actual rows=751 loops=1)
        Sort Key: classified.store_slug, classified.article, classified.day
        Sort Method: quicksort  Memory: 89kB
        Buffers: shared hit=391
        ->  CTE Scan on classified  (cost=0.00..0.02 rows=1 width=188) (actual rows=751 loops=1)
              Buffers: shared hit=391
Planning:
  Buffers: shared hit=2
Planning Time: 0.237 ms
Execution Time: 18.074 ms
```

#### item30

```text
GroupAggregate  (cost=8.74..8.80 rows=1 width=176) (actual rows=30 loops=1)
  Group Key: classified.store_slug, classified.article, classified.day
  Buffers: shared hit=753
  CTE classified
    ->  Index Scan using idx_sales_article_ordered on sales_order_lines  (cost=0.55..8.71 rows=1 width=139) (actual rows=1152 loops=1)
          Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text) AND ((article)::text = '5502433309'::text) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
          Filter: (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text)
          Buffers: shared hit=753
          SubPlan 1
            ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=498)
                  Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  ->  Sort  (cost=0.03..0.04 rows=1 width=188) (actual rows=1152 loops=1)
        Sort Key: classified.store_slug, classified.article, classified.day
        Sort Method: quicksort  Memory: 148kB
        Buffers: shared hit=753
        ->  CTE Scan on classified  (cost=0.00..0.02 rows=1 width=188) (actual rows=1152 loops=1)
              Buffers: shared hit=753
Planning:
  Buffers: shared hit=2
Planning Time: 0.269 ms
Execution Time: 28.725 ms
```

#### store1

```text
GroupAggregate  (cost=31.76..31.88 rows=2 width=176) (actual rows=38 loops=1)
  Group Key: classified.store_slug, classified.article, classified.day
  Buffers: shared hit=62
  CTE classified
    ->  Index Scan using idx_sales_order_lines_ordered on sales_order_lines  (cost=0.42..31.71 rows=2 width=139) (actual rows=213 loops=1)
          Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text) AND ((ordered_at)::text >= '2026-10-24'::text) AND ((ordered_at)::text < '2026-10-25'::text))
          Filter: (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text)
          Buffers: shared hit=62
          SubPlan 1
            ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=41)
                  Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  ->  Sort  (cost=0.05..0.06 rows=2 width=188) (actual rows=213 loops=1)
        Sort Key: classified.store_slug, classified.article, classified.day
        Sort Method: quicksort  Memory: 43kB
        Buffers: shared hit=62
        ->  CTE Scan on classified  (cost=0.00..0.04 rows=2 width=188) (actual rows=213 loops=1)
              Buffers: shared hit=62
Planning:
  Buffers: shared hit=2
Planning Time: 0.237 ms
Execution Time: 2.432 ms
```

#### store7

```text
GroupAggregate  (cost=230.18..231.32 rows=19 width=176) (actual rows=311 loops=1)
  Group Key: classified.store_slug, classified.article, classified.day
  Buffers: shared hit=617
  CTE classified
    ->  Index Scan using idx_sales_order_lines_ordered on sales_order_lines  (cost=0.42..229.40 rows=19 width=139) (actual rows=2093 loops=1)
          Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text) AND ((ordered_at)::text >= '2026-10-18'::text) AND ((ordered_at)::text < '2026-10-25'::text))
          Filter: (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text)
          Buffers: shared hit=617
          SubPlan 1
            ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=577)
                  Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  ->  Sort  (cost=0.78..0.83 rows=19 width=188) (actual rows=2093 loops=1)
        Sort Key: classified.store_slug, classified.article, classified.day
        Sort Method: quicksort  Memory: 278kB
        Buffers: shared hit=617
        ->  CTE Scan on classified  (cost=0.00..0.38 rows=19 width=188) (actual rows=2093 loops=1)
              Buffers: shared hit=617
Planning:
  Buffers: shared hit=2
Planning Time: 0.224 ms
Execution Time: 31.770 ms
```

#### store30

```text
GroupAggregate  (cost=674.26..677.68 rows=57 width=176) (actual rows=1160 loops=1)
  Group Key: classified.store_slug, classified.article, classified.day
  Buffers: shared hit=2217
  CTE classified
    ->  Index Scan using idx_sales_order_lines_ordered on sales_order_lines  (cost=0.42..671.46 rows=57 width=139) (actual rows=6762 loops=1)
          Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
          Filter: (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text)
          Buffers: shared hit=2217
          SubPlan 1
            ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=1540)
                  Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  ->  Sort  (cost=2.80..2.94 rows=57 width=188) (actual rows=6762 loops=1)
        Sort Key: classified.store_slug, classified.article, classified.day
        Sort Method: quicksort  Memory: 788kB
        Buffers: shared hit=2217
        ->  CTE Scan on classified  (cost=0.00..1.14 rows=57 width=188) (actual rows=6762 loops=1)
              Buffers: shared hit=2217
Planning:
  Buffers: shared hit=2
Planning Time: 0.223 ms
Execution Time: 83.576 ms
```

#### all1

```text
GroupAggregate  (cost=918.89..923.45 rows=76 width=176) (actual rows=272 loops=1)
  Group Key: classified.store_slug, classified.article, classified.day
  Buffers: shared hit=987
  CTE classified
    ->  Index Scan using idx_sales_order_lines_ordered on sales_order_lines  (cost=0.42..915.00 rows=76 width=139) (actual rows=1413 loops=1)
          Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = ANY ('{gogol,rimili,rockkiddo,sokoloff,toyka,tris,trusthome}'::text[])) AND ((ordered_at)::text >= '2026-10-24'::text) AND ((ordered_at)::text < '2026-10-25'::text))
          Filter: (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text)
          Buffers: shared hit=987
          SubPlan 1
            ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=210)
                  Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  ->  Sort  (cost=3.89..4.08 rows=76 width=188) (actual rows=1413 loops=1)
        Sort Key: classified.store_slug, classified.article, classified.day
        Sort Method: quicksort  Memory: 170kB
        Buffers: shared hit=987
        ->  CTE Scan on classified  (cost=0.00..1.52 rows=76 width=188) (actual rows=1413 loops=1)
              Buffers: shared hit=987
Planning:
  Buffers: shared hit=2
Planning Time: 0.243 ms
Execution Time: 14.599 ms
```

#### all7

```text
GroupAggregate  (cost=6868.90..6904.96 rows=601 width=176) (actual rows=2089 loops=1)
  Group Key: classified.store_slug, classified.article, classified.day
  Buffers: shared hit=3402
  CTE classified
    ->  Bitmap Heap Scan on sales_order_lines  (cost=114.22..6829.14 rows=601 width=139) (actual rows=11227 loops=1)
          Recheck Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = ANY ('{gogol,rimili,rockkiddo,sokoloff,toyka,tris,trusthome}'::text[])) AND ((ordered_at)::text >= '2026-10-18'::text) AND ((ordered_at)::text < '2026-10-25'::text))
          Filter: (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text)
          Heap Blocks: exact=2767
          Buffers: shared hit=3402
          ->  Bitmap Index Scan on idx_sales_order_lines_ordered  (cost=0.00..114.06 rows=1803 width=0) (actual rows=11227 loops=1)
                Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = ANY ('{gogol,rimili,rockkiddo,sokoloff,toyka,tris,trusthome}'::text[])) AND ((ordered_at)::text >= '2026-10-18'::text) AND ((ordered_at)::text < '2026-10-25'::text))
                Buffers: shared hit=635
          SubPlan 1
            ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=1886)
                  Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  ->  Sort  (cost=39.76..41.26 rows=601 width=188) (actual rows=11227 loops=1)
        Sort Key: classified.store_slug, classified.article, classified.day
        Sort Method: quicksort  Memory: 1355kB
        Buffers: shared hit=3402
        ->  CTE Scan on classified  (cost=0.00..12.02 rows=601 width=188) (actual rows=11227 loops=1)
              Buffers: shared hit=3402
Planning:
  Buffers: shared hit=2
Planning Time: 0.220 ms
Execution Time: 112.451 ms
```

#### all30

```text
Sort  (cost=18751.78..18756.01 rows=1694 width=176) (actual rows=8544 loops=1)
  Sort Key: classified.store_slug, classified.article, classified.day
  Sort Method: quicksort  Memory: 1457kB
  Buffers: shared hit=11068, temp written=400
  CTE classified
    ->  Bitmap Heap Scan on sales_order_lines  (cost=278.59..18525.19 rows=1760 width=139) (actual rows=39814 loops=1)
          Recheck Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = ANY ('{gogol,rimili,rockkiddo,sokoloff,toyka,tris,trusthome}'::text[])) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
          Filter: (substr((ordered_at)::text, 1, 10) <= '2026-10-24'::text)
          Heap Blocks: exact=9744
          Buffers: shared hit=11068
          ->  Bitmap Index Scan on idx_sales_order_lines_ordered  (cost=0.00..278.15 rows=5281 width=0) (actual rows=39814 loops=1)
                Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = ANY ('{gogol,rimili,rockkiddo,sokoloff,toyka,tris,trusthome}'::text[])) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
                Buffers: shared hit=850
          SubPlan 1
            ->  Seq Scan on ozon_fbo_handoff  (cost=0.00..0.00 rows=1 width=0) (actual rows=0 loops=7180)
                  Filter: (((store_slug)::text = (sales_order_lines.store_slug)::text) AND ((posting_number)::text = (sales_order_lines.order_key)::text))
  ->  HashAggregate  (cost=118.80..135.74 rows=1694 width=176) (actual rows=8544 loops=1)
        Group Key: classified.store_slug, classified.article, classified.day
        Batches: 1  Memory Usage: 3217kB
        Buffers: shared hit=11068, temp written=400
        ->  CTE Scan on classified  (cost=0.00..35.20 rows=1760 width=188) (actual rows=39814 loops=1)
              Buffers: shared hit=11068, temp written=400
Planning:
  Buffers: shared hit=2
Planning Time: 0.225 ms
Execution Time: 362.094 ms
```

#### locality1

```text
HashAggregate  (cost=680.41..682.06 rows=165 width=56) (actual rows=1 loops=1)
  Group Key: routes.store_slug
  Batches: 1  Memory Usage: 40kB
  Buffers: shared hit=2991
  CTE routes
    ->  Index Scan using idx_sales_order_lines_ordered on sales_order_lines  (cost=0.42..668.86 rows=165 width=48) (actual rows=6348 loops=1)
          Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
          Filter: ((scheme)::text = 'fbo'::text)
          Rows Removed by Filter: 414
          Buffers: shared hit=2991
  ->  HashAggregate  (cost=4.95..6.60 rows=165 width=72) (actual rows=6348 loops=1)
        Group Key: routes.store_slug, routes.order_key
        Batches: 1  Memory Usage: 993kB
        Buffers: shared hit=2991
        ->  CTE Scan on routes  (cost=0.00..3.30 rows=165 width=68) (actual rows=6348 loops=1)
              Buffers: shared hit=2991
Planning Time: 0.132 ms
Execution Time: 111.112 ms
```

#### locality7

```text
HashAggregate  (cost=18802.12..18804.12 rows=200 width=56) (actual rows=7 loops=1)
  Group Key: routes.store_slug
  Batches: 1  Memory Usage: 40kB
  Buffers: shared hit=14266
  CTE routes
    ->  Bitmap Heap Scan on sales_order_lines  (cost=279.42..18445.61 rows=5093 width=48) (actual rows=38462 loops=1)
          Recheck Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = ANY ('{gogol,rimili,rockkiddo,sokoloff,toyka,tris,trusthome}'::text[])) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
          Filter: ((scheme)::text = 'fbo'::text)
          Rows Removed by Filter: 1352
          Heap Blocks: exact=9744
          Buffers: shared hit=14266
          ->  Bitmap Index Scan on idx_sales_order_lines_ordered  (cost=0.00..278.15 rows=5281 width=0) (actual rows=39814 loops=1)
                Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = ANY ('{gogol,rimili,rockkiddo,sokoloff,toyka,tris,trusthome}'::text[])) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
                Buffers: shared hit=850
  ->  HashAggregate  (cost=152.79..203.72 rows=5093 width=72) (actual rows=38462 loops=1)
        Group Key: routes.store_slug, routes.order_key
        Batches: 1  Memory Usage: 5905kB
        Buffers: shared hit=14266
        ->  CTE Scan on routes  (cost=0.00..101.86 rows=5093 width=68) (actual rows=38462 loops=1)
              Buffers: shared hit=14266
Planning Time: 0.150 ms
Execution Time: 650.471 ms
```

#### warehouse

```text
GroupAggregate  (cost=8.59..8.62 rows=1 width=55) (actual rows=121 loops=1)
  Group Key: scheme, dispatch_warehouse
  Buffers: shared hit=711
  ->  Sort  (cost=8.59..8.60 rows=1 width=61) (actual rows=1152 loops=1)
        Sort Key: scheme, dispatch_warehouse
        Sort Method: quicksort  Memory: 139kB
        Buffers: shared hit=711
        ->  Index Scan using idx_sales_article_ordered on sales_order_lines  (cost=0.55..8.58 rows=1 width=61) (actual rows=1152 loops=1)
              Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text) AND ((article)::text = '5502433309'::text) AND ((ordered_at)::text >= '2026-09-25'::text) AND ((ordered_at)::text < '2026-10-25'::text))
              Filter: ((scheme)::text = ANY ('{fbo,fbs}'::text[]))
              Buffers: shared hit=711
Planning:
  Buffers: shared hit=3
Planning Time: 0.143 ms
Execution Time: 1.197 ms
```

### sqlite · этап 8

#### item1

```text
SEARCH sales_order_lines USING INDEX idx_sales_article_ordered (marketplace=? AND store_slug=? AND article=?)
USE TEMP B-TREE FOR GROUP BY
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 2
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 3
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
```

#### item7

```text
SEARCH sales_order_lines USING INDEX idx_sales_article_ordered (marketplace=? AND store_slug=? AND article=?)
USE TEMP B-TREE FOR GROUP BY
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 2
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 3
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
```

#### item30

```text
SEARCH sales_order_lines USING INDEX idx_sales_article_ordered (marketplace=? AND store_slug=? AND article=?)
USE TEMP B-TREE FOR GROUP BY
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 2
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 3
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
```

#### store1

```text
SEARCH sales_order_lines USING INDEX sqlite_autoindex_sales_order_lines_1 (store_slug=? AND marketplace=?)
USE TEMP B-TREE FOR GROUP BY
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 2
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 3
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
```

#### store7

```text
SEARCH sales_order_lines USING INDEX sqlite_autoindex_sales_order_lines_1 (store_slug=? AND marketplace=?)
USE TEMP B-TREE FOR GROUP BY
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 2
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 3
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
```

#### store30

```text
SEARCH sales_order_lines USING INDEX sqlite_autoindex_sales_order_lines_1 (store_slug=? AND marketplace=?)
USE TEMP B-TREE FOR GROUP BY
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 2
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 3
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
```

#### all1

```text
SEARCH sales_order_lines USING INDEX idx_sales_article_ordered (marketplace=? AND store_slug=?)
USE TEMP B-TREE FOR GROUP BY
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 2
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 3
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
```

#### all7

```text
SEARCH sales_order_lines USING INDEX idx_sales_article_ordered (marketplace=? AND store_slug=?)
USE TEMP B-TREE FOR GROUP BY
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 2
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 3
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
```

#### all30

```text
SEARCH sales_order_lines USING INDEX idx_sales_article_ordered (marketplace=? AND store_slug=?)
USE TEMP B-TREE FOR GROUP BY
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 2
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
CORRELATED SCALAR SUBQUERY 3
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
```

#### locality1

```text
CO-ROUTINE anon_1
SEARCH sales_order_lines USING INDEX idx_sales_order_lines_ordered (marketplace=? AND store_slug=? AND ordered_at>? AND ordered_at<?)
USE TEMP B-TREE FOR GROUP BY
SCAN anon_1
```

#### locality7

Запрос 1.

```text
CO-ROUTINE anon_1
SEARCH sales_order_lines USING INDEX idx_sales_order_lines_ordered (marketplace=? AND store_slug=? AND ordered_at>? AND ordered_at<?)
USE TEMP B-TREE FOR GROUP BY
SCAN anon_1
```

Запрос 2.

```text
CO-ROUTINE anon_1
SEARCH sales_order_lines USING INDEX idx_sales_order_lines_ordered (marketplace=? AND store_slug=? AND ordered_at>? AND ordered_at<?)
USE TEMP B-TREE FOR GROUP BY
SCAN anon_1
```

Запрос 3.

```text
CO-ROUTINE anon_1
SEARCH sales_order_lines USING INDEX idx_sales_order_lines_ordered (marketplace=? AND store_slug=? AND ordered_at>? AND ordered_at<?)
USE TEMP B-TREE FOR GROUP BY
SCAN anon_1
```

Запрос 4.

```text
CO-ROUTINE anon_1
SEARCH sales_order_lines USING INDEX idx_sales_order_lines_ordered (marketplace=? AND store_slug=? AND ordered_at>? AND ordered_at<?)
USE TEMP B-TREE FOR GROUP BY
SCAN anon_1
```

Запрос 5.

```text
CO-ROUTINE anon_1
SEARCH sales_order_lines USING INDEX idx_sales_order_lines_ordered (marketplace=? AND store_slug=? AND ordered_at>? AND ordered_at<?)
USE TEMP B-TREE FOR GROUP BY
SCAN anon_1
```

Запрос 6.

```text
CO-ROUTINE anon_1
SEARCH sales_order_lines USING INDEX idx_sales_order_lines_ordered (marketplace=? AND store_slug=? AND ordered_at>? AND ordered_at<?)
USE TEMP B-TREE FOR GROUP BY
SCAN anon_1
```

Запрос 7.

```text
CO-ROUTINE anon_1
SEARCH sales_order_lines USING INDEX idx_sales_order_lines_ordered (marketplace=? AND store_slug=? AND ordered_at>? AND ordered_at<?)
USE TEMP B-TREE FOR GROUP BY
SCAN anon_1
```

#### warehouse

```text
SEARCH sales_order_lines USING INDEX idx_sales_article_ordered (marketplace=? AND store_slug=? AND article=? AND ordered_at>? AND ordered_at<?)
USE TEMP B-TREE FOR GROUP BY
```

### sqlite · этап 9

#### item1

```text
MATERIALIZE classified
SEARCH sales_order_lines USING INDEX idx_sales_article_ordered (marketplace=? AND store_slug=? AND article=? AND ordered_at>? AND ordered_at<?)
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
SCAN classified
USE TEMP B-TREE FOR GROUP BY
```

#### item7

```text
MATERIALIZE classified
SEARCH sales_order_lines USING INDEX idx_sales_article_ordered (marketplace=? AND store_slug=? AND article=? AND ordered_at>? AND ordered_at<?)
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
SCAN classified
USE TEMP B-TREE FOR GROUP BY
```

#### item30

```text
MATERIALIZE classified
SEARCH sales_order_lines USING INDEX idx_sales_article_ordered (marketplace=? AND store_slug=? AND article=? AND ordered_at>? AND ordered_at<?)
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
SCAN classified
USE TEMP B-TREE FOR GROUP BY
```

#### store1

```text
MATERIALIZE classified
SEARCH sales_order_lines USING INDEX idx_sales_order_lines_ordered (marketplace=? AND store_slug=? AND ordered_at>? AND ordered_at<?)
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
SCAN classified
USE TEMP B-TREE FOR GROUP BY
```

#### store7

```text
MATERIALIZE classified
SEARCH sales_order_lines USING INDEX idx_sales_order_lines_ordered (marketplace=? AND store_slug=? AND ordered_at>? AND ordered_at<?)
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
SCAN classified
USE TEMP B-TREE FOR GROUP BY
```

#### store30

```text
MATERIALIZE classified
SEARCH sales_order_lines USING INDEX idx_sales_order_lines_ordered (marketplace=? AND store_slug=? AND ordered_at>? AND ordered_at<?)
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
SCAN classified
USE TEMP B-TREE FOR GROUP BY
```

#### all1

```text
MATERIALIZE classified
SEARCH sales_order_lines USING INDEX idx_sales_order_lines_ordered (marketplace=? AND store_slug=? AND ordered_at>? AND ordered_at<?)
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
SCAN classified
USE TEMP B-TREE FOR GROUP BY
```

#### all7

```text
MATERIALIZE classified
SEARCH sales_order_lines USING INDEX idx_sales_order_lines_ordered (marketplace=? AND store_slug=? AND ordered_at>? AND ordered_at<?)
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
SCAN classified
USE TEMP B-TREE FOR GROUP BY
```

#### all30

```text
MATERIALIZE classified
SEARCH sales_order_lines USING INDEX idx_sales_order_lines_ordered (marketplace=? AND store_slug=? AND ordered_at>? AND ordered_at<?)
CORRELATED SCALAR SUBQUERY 1
SEARCH ozon_fbo_handoff USING COVERING INDEX sqlite_autoindex_ozon_fbo_handoff_1 (store_slug=? AND posting_number=?)
SCAN classified
USE TEMP B-TREE FOR GROUP BY
```

#### locality1

```text
CO-ROUTINE anon_1
MATERIALIZE routes
SEARCH sales_order_lines USING INDEX idx_sales_order_lines_ordered (marketplace=? AND store_slug=? AND ordered_at>? AND ordered_at<?)
SCAN routes
USE TEMP B-TREE FOR GROUP BY
SCAN anon_1
USE TEMP B-TREE FOR GROUP BY
```

#### locality7

```text
CO-ROUTINE anon_1
MATERIALIZE routes
SEARCH sales_order_lines USING INDEX idx_sales_order_lines_ordered (marketplace=? AND store_slug=? AND ordered_at>? AND ordered_at<?)
SCAN routes
USE TEMP B-TREE FOR GROUP BY
SCAN anon_1
USE TEMP B-TREE FOR GROUP BY
```

#### warehouse

```text
SEARCH sales_order_lines USING INDEX idx_sales_article_ordered (marketplace=? AND store_slug=? AND article=? AND ordered_at>? AND ordered_at<?)
USE TEMP B-TREE FOR GROUP BY
```

### Дополнительные пробы по дате продажи

sold_article

```text
Aggregate  (cost=35.39..35.40 rows=1 width=8) (actual rows=1 loops=1)
  Buffers: shared hit=1124 read=28
  ->  Index Scan using idx_sales_article_ordered on sales_order_lines  (cost=0.55..35.39 rows=1 width=4) (actual rows=234 loops=1)
        Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text) AND ((article)::text = '5502433309'::text))
        Filter: (((sold_at)::text >= '2026-10-18'::text) AND ((sold_at)::text < '2026-10-25'::text))
        Rows Removed by Filter: 1508
        Buffers: shared hit=1124 read=28
Planning:
  Buffers: shared hit=17 read=2
Planning Time: 0.135 ms
Execution Time: 1.992 ms
```

sold_store

```text
Aggregate  (cost=157.91..157.92 rows=1 width=8) (actual rows=1 loops=1)
  Buffers: shared hit=553 read=21
  ->  Index Scan using idx_sales_order_lines_sold on sales_order_lines  (cost=0.42..157.81 rows=40 width=4) (actual rows=1231 loops=1)
        Index Cond: (((marketplace)::text = 'OZON'::text) AND ((store_slug)::text = 'trusthome'::text) AND ((sold_at)::text >= '2026-10-18'::text) AND ((sold_at)::text < '2026-10-25'::text))
        Buffers: shared hit=553 read=21
Planning Time: 0.088 ms
Execution Time: 0.830 ms
```
