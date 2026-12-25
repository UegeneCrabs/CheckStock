---
allureid: 14240575-a3c6-4d7c-a5d3-da01bd545d6e
task: codex/react-shared-session-startup
type: automated
---

# B05. Блокировка учётной записи

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#backend-и-публикация). Критерии К3.

[Автотест](../../../../tests/web/routers/test_auth.py).

## Предусловия

Пользователь A активен, имеет общую сессию на основном хосте. Уполномоченный администратор может заблокировать A через текущую операцию управления пользователями.

## Данные

Действующий `paketa_session=T` A и точный Origin React. До блокировки `/stock` и JSON-сессия авторизуют A.

## Шаги

1. Отключить A через действующую операцию блокировки. Проверить, что A неактивен и T отозвана в `sessions`.
2. Явно передать T в `GET /stock` с `Accept: text/html` и `GET /api/auth/session` с Origin React.

## Ожидаемый результат

Проверки возвращают `303 /login` для HTML и `401` с `{"detail":"auth_required"}` для React. T не становится действующей. В БД A остаётся заблокированным, новой сессии нет.
