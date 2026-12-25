---
allureid: 1156ff53-39f6-478e-a5d9-afe458432a02
task: codex/react-shared-session-startup
type: automated
---

# B13. Отказ для заголовка вне списка

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#backend-и-публикация). Критерии К4.

[Автотест](../../../../tests/web/routers/test_react_api_cors.py).

## Предусловия

Настроить канонический API-хост, точный Origin React и конечную точку JSON-входа. Зафиксировать число строк `sessions`.

## Данные

`OPTIONS /api/auth/login`, `Access-Control-Request-Method: POST`; положительный контроль `Access-Control-Request-Headers: content-type`, проверка `Access-Control-Request-Headers: content-type, x-checkstock-outside-contract`.

## Шаги

1. Вызвать положительный контроль без cookie и убедиться, что он разрешён.
2. Повторить OPTIONS с дополнительным заголовком вне перечня. Сравнить ответ, `Access-Control-Allow-Headers` и состояние `sessions`.

## Ожидаемый результат

Проверочный preflight не разрешает полный набор заголовков для фактического POST. Браузер не отправляет этот POST. Cookie в ответе нет, число записей сессий не меняется.
