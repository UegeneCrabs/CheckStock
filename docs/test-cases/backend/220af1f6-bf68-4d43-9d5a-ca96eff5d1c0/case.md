---
allureid: 220af1f6-bf68-4d43-9d5a-ca96eff5d1c0
task: codex/yandex-unit-economics-comments
type: automated
---

# B03 · Preflight PUT проходит для точного Origin и JSON (КП6)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-comments/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md)

[Автотест](../../../../tests/web/routers/test_react_api_cors.py)

## Предусловия

Использовать изолированное приложение с тестовой БД и данными [общей фикстуры](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md#общие-условия). Если условия запроса не оговорены отдельно, использовать точный React Origin, действующую сессию и `Accept: application/json`. Для PUT отправлять `Content-Type: application/json`.

## Входные данные

Канонический хост FastAPI и точный React Origin настроены. Cookie отсутствует.

## Шаги

1. Отправить OPTIONS на путь комментариев Яндекса с разрешённым Origin, `Access-Control-Request-Method: PUT` и `Access-Control-Request-Headers: content-type`.
2. Проверить ответ и состояние тестовой записи A.

## Ожидаемый результат

HTTP 204. Разрешены точный Origin, credentials, PUT и content-type. `Vary` включает Origin, Access-Control-Request-Method и Access-Control-Request-Headers. `Cache-Control: no-store`. Запись и сессия не создаются.
