---
allureid: db9cb4ec-9160-4744-8ca5-8983d3329876
task: codex/react-shared-session-startup
type: automated
---

# B16. Неверные учётные данные JSON-входа

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#backend-и-публикация). Критерии К4.

[Автотест](../../../../tests/web/routers/test_auth.py).

## Предусловия

Настроить точный Origin React и вход на основном HTTPS-хосте. База содержит активного тестового пользователя A. Клиент отправляет `Accept: application/json`, `Content-Type: application/json` и допустимый Origin.

## Данные

Запрос `POST /api/auth/login` с валидным JSON, содержащим `login` A и заведомо неверный тестовый `password`.

## Шаги

1. Отправить запрос из чистого cookie jar на основной хост. Зафиксировать статус, JSON и заголовки.
2. Проверить cookie jar и число строк `sessions`.

## Ожидаемый результат

Ответ `401` с `{"detail":"invalid_credentials"}` доступен React по CORS и содержит `Cache-Control: no-store`. В теле отсутствуют отправленные логин и пароль. Cookie `paketa_session` не выдана, новые записи `sessions` отсутствуют.
