---
allureid: fb0a7d30-abdd-4ad3-b488-1f3cdb5d6e68
task: codex/type-policy-check
type: automated
---

# Одна кампания в отчёте и active_low_ctr

[План, дополнительные критерии 2–3](../../../tasks/codex/type-policy-check/plan.md#дополнительные-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md) · [Контракт отчётов Ozon](../../../../docs/agent-ozon-reports.md)

Автотест [tests/web/routers/test_agent_full.py · test_campaign_consumers](../../../../tests/web/routers/test_agent_full.py).

## Предусловия

Локальный магазин Ozon, доступ к отчёту кампаний и к сценарию анализа. Карточки присутствуют в каталоге и отчёте прибыли. Фиксированные время и период.

## Входные данные

Сохранить полный снимок доступного периода. У A активная кампания `CAMPAIGN_STATE_RUNNING` с 100 показами и 2 кликами, у B активная с нулём показов, у C активная с 100 показами и 5 кликами, у D выключенная с 1 кликом на 100 показов. Зафиксировать ID, расходы и время наблюдения кампаний. Для второго запроса анализа использовать период, выбранные снимки за который отсутствуют.

## Шаги

1. Запросить `GET /api/agent/v1/advertising-campaigns` с `active_only=false` и без фильтра по CTR для полного периода.
2. Запросить `GET /api/agent/v1/product-analysis` с `scenario=active_low_ctr&ctr_below=5&include_unknown=true` для того же магазина, площадки и периода.
3. Повторить отчёт и анализ для периода без снимков, сохранив применимые исходные данные прибыли. Сравнить публичные ответы до и после.

## Ожидаемый результат

Отчёт возвращает CTR A=2, B=null, C=5 и D=1. В анализе A даёт `match` с прежними ID, показами, кликами, CTR, расходами и временем кампании, B даёт `unknown` с `campaign_ctr_unknown`. Равенство порогу и неактивная кампания совпадений не дают. Без снимка отчёт возвращает `context.available=false`, анализ указывает `campaign_snapshot_unavailable` в `missing_data`.
