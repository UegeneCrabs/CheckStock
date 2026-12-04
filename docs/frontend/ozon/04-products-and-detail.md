# Список, полная экономика и карточка

## Список

`GET /api/unit-economics-1c/ozon/products` возвращает `OzonProductList`. Без query — последние 7 завершённых московских дней по доступным кабинетам. При `period_days` допустимы целые 1–366, тогда как текущий переключатель интерфейса предлагает 7, 14 и 30 дней. `date_from` и `date_to` передаются только вместе, имеют приоритет над `period_days` при расчёте диапазона, включают обе границы и охватывают не более 366 дней. Конец строго раньше текущего московского дня. `store` — один доступный slug, при пустом значении берутся доступные кабинеты. Лишний query вроде `page` получает `422`. Здесь нет серверной пагинации, сортировки или текстового поиска. Порядок задаётся каталожной выборкой, видимая сортировка — состояние таблицы. [Параметры и DTO](17-route-reference.md)

Метаданные `period_days`, `period_from`, `period_to`, `period_mode`, `last_complete_day` описывают рассчитанный срез. Имя вложения `economics_7d` сохраняется для пользовательского периода. `current_economics` относится к своему дневному блоку. `stock` имеет отдельный горизонт заказов и покрытия. Идентификатор строки `id` используйте как полученное значение, для запросов отправляйте `store_slug` и `article`. `mp_product_id` и `mp_sku` — другие идентификаторы площадки.

| Колонка или группа | Поле списка | Тип, единица | Отсутствие |
|---|---|---|---|
| Товар, кабинет | `name`, `image_url`, `store_name`, `store_slug` | строки, ссылка может быть null | Отдельный placeholder изображения |
| Артикул, штрихкод, SKU | `article`, `barcode`, `mp_sku`, `mp_product_id` | строки, идентификаторы | Тире для отсутствующего значения |
| Рейтинг, отзывы | `rating`, `reviews_count` | number, integer | Тире, ноль отзывов допустим |
| Тег, новизна | `tag`, `tag_data`, `newness`, `is_new`, `sales_days` | перечисления и признаки, дни | Неполные источники через `data_issues` |
| Текущая цена / СПП | `price.current`, `price.with_spp` | денежные поля модели, ₽ | Тире, источник может отсутствовать |
| Оборот сейчас / период | `current_economics.turnover`, `economics_7d.turnover` | number, ₽ | Флаги покрытия рядом |
| Прибыль, маржа и ROI | `current_economics.day_profit`, `current_economics.margin`, `current_economics.roi`; `economics_7d.margin`, `economics_7d.roi` | ₽ для результата/маржи, % для ROI; типы двух блоков различаются | Читайте `calculation`, `margin_coverage`, `roi_coverage` |
| Реклама и ДРР | `advertising.spend`, `advertising.drr`, `advertising.drr_basis` | ₽ и п.п. | Покрытие расходов и трафика раздельное |
| Трафик | `advertising.impressions`, `clicks`, `ctr`, `cpc` | шт., %, ₽/клик | В части случаев трафик неполон при наличии расходов |
| Остатки и поставки | `stock.total`, `fbo`, `fbs`, `fulfillment`, `inbound`, `days` | шт., дни | `inbound_partial`, `inbound_state`, `coverage`; пустой список складов не подтверждает ноль |
| Причины неполноты | `data_issues[].code`, `source`, `field`, `detail` | смысловые строки | Не сводите все причины к общей ошибке |

В облегчённом списке отсутствуют полные калькуляторы, дневная диагностика детальной модели, исходные комиссии, расходы кабинета, логистика и полные исторические ряды. Категорию, связи, акции и склады запрашивайте по необходимости отдельно.

## Полная ручка и форма карточки

| Форма запроса к `/api/unit-economics-1c/ozon` | Ответ |
|---|---|
| Без параметров | `OzonProducts`, стандартный полный отчёт |
| `period_days=14` или пара дат | `OzonProducts` с указанным периодом |
| `store=trusthome` | `OzonProducts` по магазину |
| `store=trusthome&article=one`, с датами или без | `OzonProductDetail` с `ok` и вложенным `product` |
| `article` без `store` | `403 forbidden` |
| Несуществующий товар с доступным магазином | `404 not_found` |

`OzonProducts` содержит массив `products`, метаданные периода и `advertising_unallocated`. `OzonProductDetail.product` — один `OzonProduct` с расчётами и вложениями `commission`, `logistics`, `storage`, `cabinet`, `details`, `history`, `calculator`, `new_product_costs`. При выборе артикула форма определяется query, а не числом строк полного отчёта. На стенде один и тот же артикул `one` вернулся для двух разных кабинетов с их отдельными данными. У неизвестного кабинета отдельный `403`. [Проверенные варианты](examples/README.md)
