---
allureid: 6c35189d-1465-476a-936b-f4738d71563c
task: codex/react-shared-session-startup
type: automated
---

# B20. Невалидный DTO JSON-входа

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#backend-и-публикация). Критерий К4.

[Автотест](../../../../tests/web/routers/test_auth.py).

## Предусловия

Подготовить канонический HTTPS-хост FastAPI, настроенный Origin React и чистый cookie jar. Зафиксировать число строк в тестовой таблице `sessions`.

## Данные

Синтаксически корректный JSON `{"login":123,"password":"test-password-marker"}`, где `login` имеет неверный тип. Заголовки `Content-Type: application/json`, `Accept: application/json`, `Origin` равен настроенному React origin.

## Шаги

1. Отправить `POST /api/auth/login` на основной хост с указанными данными.
2. Зафиксировать ответ, CORS и политику кеширования. Проверить cookie jar и повторно сверить таблицу `sessions`.

## Ожидаемый результат

Ответ HTTP `422` с `{"detail":"invalid_login_input"}` доступен React по CORS и содержит `Cache-Control: no-store`. В теле отсутствуют необработанные данные валидации, число из логина и строка пароля. Cookie сессии не выдана, число строк `sessions` не изменилось.
