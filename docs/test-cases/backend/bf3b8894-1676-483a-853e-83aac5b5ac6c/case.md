---
allureid: bf3b8894-1676-483a-853e-83aac5b5ac6c
task: codex/react-shared-session-startup
type: automated
---

# B02. Выход через FastAPI

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#backend-и-публикация). Критерии К3.

[Автотест](../../../../tests/web/routers/test_auth.py).

## Предусловия

Открыть общую сессию A на основном HTTPS-хосте. Подготовить HTTP-клиент, который сохраняет cookie и позволяет проверить ответ `303` до перехода.

## Данные

`paketa_session=T` для активного A с доступом к `/stock`, действующая запись `sessions`, точный Origin React.

## Шаги

1. Проверить `200` от `GET /stock` с `Accept: text/html` и `GET /api/auth/session` с Origin React. Сохранить T в тестовой фикстуре.
2. Вызвать `GET /logout` с T на основном хосте. Проверить `Set-Cookie` и состояние `sessions`.
3. В диагностическом клиенте явно передать прежний T отдельно на обе границы из шага 1. Снова проверить запись.

## Ожидаемый результат

Выход отвечает `303` с `Location: /login`. Заголовок истекает `paketa_session` на том же хосте и `Path=/`, браузерная cookie удаляется. Запись T удалена из `sessions`. При явной передаче старого T `/stock` отвечает `303` на `/login`, сессия React отвечает `401` с JSON `{"detail":"auth_required"}`. Запись не восстанавливается.
