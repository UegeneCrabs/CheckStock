---
allureid: 92f0669f-1c06-4f12-be1b-5e2b80abb541
task: codex/type-policy-check
type: automated
---

# Одна прибыль в отчёте, сводке и анализе

[План, дополнительные критерии 2–3](../../../tasks/codex/type-policy-check/plan.md#дополнительные-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md) · [Контракт отчётов Ozon](../../../../docs/agent-ozon-reports.md)

Автотест [tests/web/routers/test_agent_full.py · test_profit_consumers](../../../../tests/web/routers/test_agent_full.py).

## Предусловия

Локальный HTTP-клиент с доступом к прибыли Ozon. Фиксированный период и доступный магазин с покрытием заказов через источник, общий для трёх вызовов.

## Входные данные

В периоде у P1 оборот 100, маржа −20, отрицательный ROI и DRR 5%, расчёт маржи полон. У P2 оборот 50, оценка маржи −5 и отрицательная оценка ROI при DRR 5%, один компонент расчёта отсутствует. У P3 подтверждены 0 заказов и нулевой оборот. Все артикулы присутствуют в каталоге.

## Шаги

1. Запросить `GET /api/agent/v1/profit` с `marketplace=OZON`, магазином и диапазоном дат, сохранить все страницы при `limit=1`.
2. Вызвать `GET /api/agent/v1/profit-summary` за тот же период, затем `GET /api/agent/v1/product-analysis` с `scenario=drr_negative_roi&drr_max=10&include_unknown=true`.
3. Сравнить статусы, JSON и признаки полноты с исходной версией.

## Ожидаемый результат

Отчёт сохраняет `orders_complete=true` и `context.orders_coverage`. У P1 `margin_complete=true`, у P2 `false` с прежними частичными числовыми значениями, у P3 0 остаётся числом. В `rows[0].current` сводки `orders_amount=150`, `ordered_products_report_margin=-20`, `margin_included_products=1`, `margin_excluded_products=1` и `data_status=partial`. В анализе P1 даёт `match`, P2 даёт `unknown` с `economics_incomplete` в `missing_data`.
