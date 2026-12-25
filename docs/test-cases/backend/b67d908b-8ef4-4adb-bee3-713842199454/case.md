---
allureid: b67d908b-8ef4-4adb-bee3-713842199454
task: codex/react-shared-session-startup
type: automated
---

# B09. Отказ чужому Origin

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#backend-и-публикация). Критерии К4.

[Автотест](../../../../tests/web/routers/test_react_api_cors.py).

## Предусловия

В изолированном контуре настроить канонический HTTPS-хост и точный Origin React. Держать действующую общую сессию для проверки ответа при предъявленном токене.

## Данные

Разрешённый `/api/auth/session`, разрешённый `/api/auth/login` и отличающийся `https://outside.checkstock.test` в качестве Origin.

## Шаги

1. Проверить, что точный настроенный Origin получает разрешение для GET с cookie и для OPTIONS перед POST с `content-type`.
2. Повторить GET и OPTIONS для тех же адресов с посторонним Origin. Cookie передать только в фактический GET из диагностического клиента.
3. Сверить статус, CORS-заголовки и отсутствие новых записей сессий после OPTIONS.

## Ожидаемый результат

Посторонний Origin не получает действительной пары `Access-Control-Allow-Origin` и `Access-Control-Allow-Credentials: true`. Браузер постороннего origin не может прочитать ответ GET или выполнить POST по preflight. Диагностический GET оценивается по правилам CORS в заголовках; его статус зависит от обычных правил маршрута. Preflight не создаёт сессию и не возвращает cookie.
