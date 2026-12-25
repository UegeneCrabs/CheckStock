---
allureid: b3d0972c-25f6-47b2-978a-aaa47c510896
task: codex/react-shared-session-startup
type: automated
---

# B11. Отказ для пути вне списка

[План](../../../tasks/codex/react-shared-session-startup/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/react-shared-session-startup/test-cases.md#backend-и-публикация). Критерии К4.

[Автотест](../../../../tests/web/routers/test_react_api_cors.py).

## Предусловия

Настроить точную пару origin. Подготовить действующую общую сессию с доступом к `/admin/integrations` и отдельный действующий тестовый Bearer-ключ агента с правом предложенного чтения.

## Данные

`/admin/integrations`, `/api/agent/v1/stores` и отсутствующий `/api/auth/session-extra`. Для сравнения использовать действующий `/api/auth/session`.

## Шаги

1. Запросить все три контрольных пути на основном хосте с точным Origin React и общей cookie. Для HTML указать `Accept: text/html`. Проверить CORS и отсутствие ожидаемого профиля на похожем, но незарегистрированном пути.
2. Открыть `/admin/integrations` штатной навигацией на основном хосте с общей cookie. Отдельно запросить `/api/agent/v1/stores` с Bearer-ключом обычным клиентом и без cookie.
3. С теми же Host и Origin запросить разрешённый `/api/auth/session` с действующей cookie как положительный контроль.

## Ожидаемый результат

У трёх контрольных путей нет credentialed CORS для React. Админ-страница штатно возвращает защищённый HTML `200` при разрешённой сессии. Агент получает `200` и свои магазины при действующем Bearer-ключе, а общая cookie без Bearer-ключа по-прежнему даёт `401` с `WWW-Authenticate: Bearer`. Неизвестный путь возвращает `404`. Положительный контроль по-прежнему разрешает CORS.
