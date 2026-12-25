---
allureid: 09acac09-07ff-4dc2-bd6e-607362dce76d
task: codex/react-shared-session-startup
type: automated
---

# B12. Отказ для метода вне списка

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#backend-и-публикация). Критерии К4.

[Автотест](../../../../tests/web/routers/test_react_api_cors.py).

## Предусловия

Настроить тестовый API-хост, точный Origin React и действующую сессию A. Проверить положительным GET, что `/api/auth/session` разрешён и читает профиль.

## Данные

`OPTIONS /api/auth/session`, `Access-Control-Request-Method: POST`, точный `Origin` React и `Access-Control-Request-Headers: content-type`.

## Шаги

1. Отправить предварительный запрос без cookie. Сверить статус и разрешённые методы ответа.
2. Прочитать исходный профиль разрешённым GET и проверить, что запись `sessions` сохранена.

## Ожидаемый результат

Preflight не даёт разрешения на POST к пути чтения. Браузер не выполняет фактическую операцию. Повторное чтение профиля возвращает A с той же сессией, состояние БД не меняется.
