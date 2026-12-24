---
allureid: 2d3c4e57-fbbf-4acc-a7f2-e5866607ddde
task: codex/yandex-agent-typed-report-load
type: automated
---

# Группировка сохранённой рекламы с пропусками и нулями

[План](../../../tasks/codex/yandex-agent-typed-report-load/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-agent-typed-report-load/test-cases.md).

## Предусловия и входные данные

Действующий сотрудник видит магазин `alpha`. `SKU-A` и `SKU-B` принадлежат Ирине, `SKU-C` принадлежит Олегу. В источнике рекламы загружены 1 и 2 июня 2025 года.

| День | Артикул | Расход | Показы | Клики |
| --- | --- | --- | --- | --- |
| 2025-06-01 | SKU-A | 20 | 100 | 5 |
| 2025-06-02 | SKU-A | 0 | 0 | 0 |
| 2025-06-01 | SKU-B | null | 50 | 0 |
| 2025-06-02 | SKU-C | 100 | 500 | 10 |

## Шаги и ожидаемый результат

1. Запросить `GET /api/agent/v1/advertising` с `marketplace=YANDEX MARKET`, `store=alpha`, `manager=иРина`, периодом 1–3 июня, `group_by=article`, `order=asc` и `limit=1`. При `offset=0` ответ 200, `total_rows=2`, `next_offset=1`. Строка `SKU-A` содержит расход 20, показы 100, клики 5, CTR 5 и CPC 4. При `offset=1` строка `SKU-B` содержит явный `spend=null`, показы 50, клики 0, CTR 0 и `cpc_rub=null`, `next_offset=null`. Ключ `day` отсутствует.
2. Для того же периода и менеджера передать `group_by=day`, `order=asc`, `limit=20`. В первой строке 1 июня расход `null`, показы 150, клики 5, CTR равен `5 / 150 * 100`, CPC равен `null`. Во второй строке 2 июня расход, показы и клики равны 0, CTR и CPC равны `null`. Ключ `article` отсутствует. Строки за 3 июня нет, данные `SKU-C` не влияют на сумму 2 июня.
3. В обоих ответах проверить `missing_days=["2025-06-03"]`, `complete=false`, `impressions_basis=advertising_only`. Повторить дневную группировку за 1–2 июня. При тех же строках ожидаются `missing_days=[]` и `complete=true`.

Автотест — [`test_agent_advertising_groups`](../../../../tests/web/routers/test_yandex_reports.py).
