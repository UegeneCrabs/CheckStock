---
allureid: e2108c9b-0fdb-4608-bbdf-b0ff804ad95d
task: codex/react-shared-session-startup
type: automated
---

# B15. Права на разрешённой поверхности записи

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#backend-и-публикация). Критерии К4.

[Автотест](../../../../tests/web/routers/test_react_api_cors.py).

## Предусловия

На основном HTTPS-хосте настроить точный Origin React. В изолированной БД зарегистрирован флаг `redirect_ozon_economics_to_react`. Созданы активный администратор ID 1 и обычный пользователь A, оба с общей сессией. Подготовить чтение личного флага для A.

## Данные

Начальное назначение пусто. Запрос `PUT /api/admin/feature-toggles/redirect_ozon_economics_to_react` с `{"enabled_user_ids":[<id A>]}` и `Content-Type: application/json`. Для PUT и GET использовать фактические React API-адреса на основном хосте.

## Шаги

1. Запросить список управления от ID 1 штатным GET, затем отправить PUT с этим назначением, сессией ID 1 и точным React Origin.
2. Через `GET /api/ui/feature-toggles` проверить, что A получает включённый флаг. Затем отправить PUT с пустым списком из сессии A с тем же допустимым Origin.
3. Проверить ответ отказа, список назначений и повторное личное чтение A.

## Ожидаемый результат

GET управления и первый PUT дают `200`. Возвращённое `enabled_user_ids` и запись назначения содержат только ID A; личное чтение A показывает `enabled: true`. Попытка A изменить назначение даёт читаемый из React `403` с `{"detail":"forbidden"}`. Состав назначений и личный флаг A сохраняются. Ответы пригодны для credentialed CORS только на разрешённой границе и сохраняют приватный режим кеширования.
