---
allureid: 0a163806-ae34-46a1-a084-400da37f2b59
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-D13 · Отчёт агента сохраняет частичный результат, проекцию и контекст

[КП19 и КП20](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#дополнение-к-спецификации-dto-для-полей-отклонённых-tp010) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md#переход-на-именованные-dto).

## Предусловия

Действуют тестовая сессия или учётные данные агента с доступом на чтение к `alpha`. В каталоге доступны `SKU-A` и `SKU-B`, у `SKU-A` есть вычислимая часть прибыли и неполное покрытие. Ещё один товар недоступен по предметному фильтру или области менеджера.

## Входные данные

`GET /api/agent/v1/profit?marketplace=YANDEX%20MARKET&store=alpha` с датами фикстуры, `sort_by=article`, `order=asc`, `limit=1`. Выполнить запрос с `offset=0` и `offset=1`.

## Шаги

1. Прочитать [данные отчёта агента](../../../../app/agents/yandex_reports.py) штатной функцией загрузки и сверить значения предметных полей строк и контекста через атрибуты.
2. Получить обе страницы HTTP и сравнить поля, значения и служебную часть с исходным ответом. Сверить числовую часть `SKU-A` с тем же периодом веб-отчёта.

## Ожидаемый результат

`total_rows` равен 2, первая страница содержит только `SKU-A`, `next_offset` указывает на вторую страницу с `SKU-B`. `context` содержит `marketplace: YANDEX MARKET` и `basis: period_orders_not_confirmed_sales`. Для неполного `SKU-A` `margin` и `roi` равны `null`, частичные значения сохраняются в `report_margin` и `report_roi`. Поля соответствуют каталогу отчёта, `daily_calculations` и недоступный товар в результат не попадают.

Автотест — [`test_agent`](../../../../tests/web/routers/test_yandex_reports.py).

## Повторное использование при типизации загрузки

[План типизации](../../../tasks/codex/yandex-agent-typed-report-load/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-agent-typed-report-load/test-cases.md).

В прямом вызове передать предметное имя `profit` и проверить выходные `YandexReportData`, `AgentProfit` и `ReportContext`. На обеих страницах явно запросить менеджера из фикстуры и проверить, что товар другого менеджера исключён из `total_rows`. У неполного товара проверить даты из `margin_missing_days` и сохранить числовые показатели сайта в `report_margin` и `report_roi`. На последней странице проверить `next_offset=null`, в контексте обеих страниц проверить отсутствие ключа `missing_days`, который относится к рекламе.
