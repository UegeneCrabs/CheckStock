---
allureid: 1ce47698-daac-4153-a0e2-ef8db8bfd666
task: codex/type-policy-check
type: automated
---

# OpenAPI и tools/list для затронутых Agent-операций

[План, дополнительные критерии 2–3](../../../tasks/codex/type-policy-check/plan.md#дополнительные-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md) · [Роутер Agent MCP](../../../../app/web/routers/agent_mcp.py)

Автотест [tests/web/routers/test_agent_mcp.py · test_discovery](../../../../tests/web/routers/test_agent_mcp.py).

## Предусловия

Локальное приложение и валидный OAuth-токен MCP для сотрудника. В MCP передавать JSON с Accept для application/json и text/event-stream. Использовать одинаковую версию протокола и набор площадок в обоих снимках.

## Входные данные

Операции `getAnalyticsStocks`, `getAnalyticsProductDetails`, `getAnalyticsProfit`, `getAnalyticsProfitSummary`, `getAnalyticsProductAnalysis`, `getAnalyticsAdvertisingCampaigns`, `getAnalyticsOzonProfitDetails`, `getAnalyticsOzonLogistics`, `getAnalyticsOzonStorage` и `getAnalyticsOzonAnalyticsComments`.

## Шаги

1. Запросить `GET /api/agent/v1/openapi.json` и выполнить JSON-RPC `tools/list` через `POST /mcp`.
2. Для каждой операции сравнить идентификатор, описания и OpenAPI `x-marketplace-support` и `x-marketplace-guides`. Сверить описание MCP и `inputSchema` со схемой соответствующего маршрута.
3. Сравнить публичные схемы и каталог инструментов до и после типизации.

## Ожидаемый результат

В OpenAPI сохранены имена операций, прежние платформенные подсказки Ozon и признаки поддержки, в том числе ограничения специфичных операций Ozon. Имя MCP-инструмента совпадает с `operationId`, описание сохраняет подсказку площадки. `inputSchema.additionalProperties=false`, `article` обязателен для деталей, пара дат обязательна для `profit`, `advertising-campaigns` и `ozon-profit-details`. Флаги `details` и `include_history` остаются булевыми и доступны у соответствующих операций.
