---
allureid: 9c4544fd-d70e-467a-baa6-4b0324a4d33b
task: codex/react-shared-session-startup
type: automated
---

# F24. Выход React закрывает доступ в FastAPI

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#react-и-браузер). Критерии К3.

[Автотест](../../../../frontend/tests/e2e/react-shared-session.spec.ts).

## Предусловия

Поднять пару изолированных origin с реальной авторизацией. В одном браузерном контексте войти через форму React и открыть второй вкладкой защищённый профиль FastAPI.

## Данные

Действующая общая `paketa_session` для A. Открытые страницы React `/stock` и FastAPI `/profile`.

## Шаги

1. На вкладке React нажать «Выйти». Сопоставить видимый результат с запросом `POST /api/auth/logout` на основном хосте.
2. Обновить вкладку FastAPI и зафиксировать запрос профиля, переход и экран. Сверить браузерное хранилище cookie.

## Ожидаемый результат

JSON-выход отвечает `204` и React возвращается к форме. `paketa_session` удалена и больше не отправляется. При обновлении защищённый профиль FastAPI перенаправляет на вход и прежний профиль недоступен.
