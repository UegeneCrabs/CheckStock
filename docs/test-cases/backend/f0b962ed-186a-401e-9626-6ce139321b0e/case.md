---
allureid: f0b962ed-186a-401e-9626-6ce139321b0e
task: codex/yandex-agent-typed-report-load
type: automated
---

# Тип имени отчёта, диспетчеризация и публичные поля

[План](../../../tasks/codex/yandex-agent-typed-report-load/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-agent-typed-report-load/test-cases.md).

## Предусловия

Использовать локальные фикстуры магазина `alpha` и действующего сотрудника с доступом к Яндекс Маркету. Подготовить активный `SKU-A` и непустой результат каждого источника из таблицы. Подменять при необходимости источники данных, сохраняя реальные HTTP-маршруты, валидацию и ветки `load`.

## Входные данные

Для каждого `GET /api/agent/v1/<имя>` передать `marketplace=YANDEX MARKET` и `store=alpha`. Для `profit`, `advertising` и `yandex-price-history` добавить обе даты локальной фикстуры. Для `profit-calculator` и `economics-history` добавить `article=SKU-A`.

| Имя | Отличительные поля строки и контекста |
| --- | --- |
| `product-newness` | `is_new`, явное `sales_days=null`, `age_known=false` |
| `product-reputation` | `rating`, `reviews_count` |
| `product-tags` | `goal_week`, `status`, текст `ends` |
| `current-economics` | `margin_per_unit_rub`, `spp_percent`, `calculation_available` |
| `profit-calculator` | `inputs`, `results`, `origins`, `pricing`, `tariff`, `advertising`. Контекст `basis=one_unit`, `mode=saved_calculator`. |
| `costs` | `purchase_price`, `fulfillment_cost`, `synced_at` |
| `prices` | `seller_price`, `buyer_price`, `pay_price`. Контекст `basis=current_storefront_prices`. |
| `yandex-price-history` | `day`, `captured_at`, источники цен. Контекст `basis=saved_daily_economics_snapshots`, `coverage=unknown`. |
| `stock-value` | `quantity`, `purchase_price`, `stock_value_rub`, `warehouse_breakdown` для агрегата площадки |
| `profit` | `margin_complete`, `report_margin`, `report_roi`. Контекст `basis=period_orders_not_confirmed_sales`. |
| `target-prices` | `target_price`, `target_spp_price`, `target_warnings`. В контексте фактические `period_from` и `period_to` из источника. |
| `economics-history` | `day=date` для каждой точки. Контекст `basis=website_product_chart`, `max_days=21`, `current_day_incomplete=true`. |
| `advertising` | `article`, `spend`, `impressions`, `clicks`. Контекст `impressions_basis=advertising_only`, `missing_days`, `complete`. |

## Шаги

1. Сверить набор значений предметного типа с 13 именами в таблице и `ECONOMIC`, затем сверить HTTP-пути и справочники полей Яндекса в каталоге и OpenAPI.
2. Выполнить все запросы одной серии. Наблюдать на входе реального `load` фактический тип и значение имени, на выходе — `YandexReportData`, тип строки и `ReportContext`. Для строки сверить результат проекции по справочнику Яндекса и значения с приготовленными данными.
3. Для калькулятора сравнить каждую вложенную часть с сохранённой моделью калькулятора товара. Для целевых цен и графика сверить даты и значения с результатами соответствующих источников.
4. Запросить общий `stock-history` с датами и неподдерживаемый для Яндекса `advertising-campaigns`. Затем повторить `profit-calculator` и `economics-history` без артикула, а `prices` без магазина и артикула. Сверить статус и отсутствие вызова экономического загрузчика в этих запросах.
5. При проверке кода пройти от каждой словарной границы до первого фильтра или расчёта. Сверить преобразование записей каталога, рекламы, остатков и 1С, явное сужение параметров и типизацию промежуточных значений. Выполнить проверки типов из шага 5 плана.

## Ожидаемый результат

Все 13 запросов с полными входными данными возвращают 200, прежние строковые имена и справочники доступны. Имя на входе `load` имеет предметный тип, включая имя новизны. Возвращаются `AgentProfit`, `AgentTarget` и `AgentCalculator` для соответствующих отчётов и `ProductReportRow` для остальных. Отличительные поля и значения совпадают с таблицей, базовый контекст содержит `marketplace=YANDEX MARKET`, для веток без собственного `basis` сохраняется `website_yandex`.

Общий отчёт идёт по своему маршруту. Неподдерживаемый метод возвращает 422 с `Метод не поддерживает выбранную площадку`, калькулятор и график без артикула — 422 с `Укажите article`, цены без магазина и артикула — 422 с `Укажите store или точный article`.

Словарный доступ к предметным полям заканчивается при преобразовании источника. Дальше используются атрибуты, типизированные индексы и именованные записи. Проверка нового контракта в Red падает на прежнем строковом имени, при этом регрессии HTTP могут уже проходить.

Автотест — [`test_typed_agent_dispatch`](../../../../tests/web/routers/test_yandex_reports.py).
