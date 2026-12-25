---
allureid: 56ad241a-1169-41d5-a30c-2df70b83f817
task: codex/react-shared-session-startup
type: automated
---

# B08. Preflight для разрешённых записей

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#backend-и-публикация). Критерии К4.

[Автотест](../../../../tests/web/routers/test_react_api_cors.py).

## Предусловия

Точный Origin React и основной HTTPS-хост настроены. В изолированной БД имеются тестовые данные Ozon и аккаунты для назначения флага. Зафиксировать исходное состояние затрагиваемых данных.

## Данные

Действующие клиентские операции `POST /api/auth/login`, `POST /api/auth/logout`, `POST /api/analytics/ozon/analyzer/notes`, `PUT /api/admin/feature-toggles/<key>` и `PUT /api/unit-economics-1c/product-comments/OZON`. Использовать их фактические адреса на основном хосте.

## Шаги

1. На адреса операций отправить `OPTIONS` с точным заголовком `Origin` и `Access-Control-Request-Method` для соответствующего фактического запроса. Для JSON-тела добавить `Access-Control-Request-Headers: content-type`. Cookie и тело отсутствуют.
2. Проверить ответ на OPTIONS, заголовки CORS и состояние `sessions`, флагов и примечаний.

## Ожидаемый результат

Preflight отвечает успешным HTTP-статусом без запроса входа. Указаны точный `Access-Control-Allow-Origin`, `Access-Control-Allow-Credentials: true`, разрешённый метод и применимые заголовки. Значения `Vary` учитывают Origin. Cookie, новые записи сессий и предметные изменения отсутствуют.
