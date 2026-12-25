---
allureid: 81de6f42-9b2a-4aa6-9325-b149c79d19b5
task: codex/react-shared-session-startup
type: automated
---

# B10. Отказ на другом Host

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#backend-и-публикация). Критерии К4.

[Автотест](../../../../tests/web/routers/test_react_api_cors.py).

## Предусловия

Привязать интеграционный клиент к приложению, чтобы независимо установить `Host` и `Origin`. Настроить канонический HTTPS API-хост и Origin React.

## Данные

Согласованный Origin React, GET `/api/auth/session`, preflight перед `POST /api/auth/login` и подконтрольный тестовый `Host`, отличающийся от канонического, например хост самого React.

## Шаги

1. На канонический Host направить GET с тестовой сессией и OPTIONS перед POST с `content-type`; подтвердить, что оба запроса используют разрешённый CORS.
2. Повторить запросы с тем же Origin и иными одинаковыми условиями, сменив только `Host` на неканонический.
3. Сравнить CORS-заголовки и результат чтения сессии. Не проходить по перенаправлениям между хостами.

## Ожидаемый результат

Только канонический Host предоставляет из этих двух адресов credentialed CORS для React API. Неканонический Host не возвращает запрошенный JSON-профиль React и не даёт разрешения для предварительного запроса входа.
