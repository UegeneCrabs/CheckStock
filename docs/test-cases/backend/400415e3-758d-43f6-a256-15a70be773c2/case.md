---
allureid: 400415e3-758d-43f6-a256-15a70be773c2
task: codex/type-policy-check
type: automated
---

# Публичный Agent JSON и ошибки HTTP и MCP

[План, дополнительные критерии 2–3](../../../tasks/codex/type-policy-check/plan.md#дополнительные-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md) · [Роутер Agent MCP](../../../../app/web/routers/agent_mcp.py)

Автотест [tests/web/routers/test_agent_mcp.py · test_stock_http_mcp](../../../../tests/web/routers/test_agent_mcp.py).

## Предусловия

Локальное приложение, сотрудник с доступом только к первому из двух магазинов Ozon, API-ключ сотрудника для HTTP и OAuth-токен для MCP того же сотрудника. В разрешённом магазине есть локальная строка остатков.

## Входные данные

Использовать `GET /api/agent/v1/stocks` и `getAnalyticsStocks` с `marketplace=OZON`, одинаковым магазином и `limit=1`. Для проверки схемы передать `limit="wrong"` в аргументах MCP и `limit=wrong` в query HTTP.

## Шаги

1. Сделать HTTP-запрос и JSON-RPC `tools/call` через `POST /mcp` для разрешённого магазина. Декодировать JSON из `result.content[0].text`.
2. Повторить оба вызова с запрещённым магазином. Для HTTP отдельно вызвать маршрут без ключа и с неверным `limit`.
3. Вызвать MCP с `limit="wrong"`. Сравнить статусы и JSON с исходной версией, нормализовав только динамическое время `generated_at`.

## Ожидаемый результат

Успешный HTTP возвращает 200. MCP возвращает `isError=false`, текст содержит тот же JSON, включая поля остатков и пагинацию. Для запрещённого магазина HTTP возвращает 403 с прежним `detail`, MCP возвращает `isError=true` и тот же detail в декодированном тексте. Без ключа HTTP возвращает 401, неверный тип `limit` даёт HTTP 422 и JSON-RPC `error.code=-32602` без результата инструмента.
