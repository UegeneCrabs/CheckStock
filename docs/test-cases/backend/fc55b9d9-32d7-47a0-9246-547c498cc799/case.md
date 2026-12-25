---
allureid: fc55b9d9-32d7-47a0-9246-547c498cc799
task: codex/react-shared-session-startup
type: automated
---

# B03. Выход через JSON и повтор

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#backend-и-публикация). Критерии К3.

[Автотест](../../../../tests/web/routers/test_auth.py).

## Предусловия

Открыть действующую общую сессию A на основном HTTPS-хосте. Сохранить отдельно исходное значение cookie для проверки отзыва.

## Данные

`paketa_session=T`, точный `Origin` React, защищённый HTML-маршрут `/stock`.

## Шаги

1. Отправить `POST /api/auth/logout` на основной хост с Origin React и действующей cookie. Запомнить ответ и состояние cookie jar.
2. Вызвать тот же POST с тем же Origin из jar после удаления cookie.
3. Явно передать старую cookie T в `GET /stock` с `Accept: text/html` и в `GET /api/auth/session` с Origin React. Сверить состояние `sessions`.

## Ожидаемый результат

Оба POST отвечают `204` с пустым телом, разрешённым credentialed CORS и `Cache-Control: no-store`. Первый ответ истекает `paketa_session` на исходном хосте и пути `/`, запись T удаляется. Повторный выход не добавляет сессий. Отозванная cookie даёт `303 /login` на HTML и `401` с `{"detail":"auth_required"}` на JSON.
