---
allureid: ca0481bc-414d-44dc-8d43-f0f2bb0d5675
task: codex/yandex-unit-economics-comments
type: automated
---

# B06 · Запись с постороннего Origin отклоняется (КП6)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-comments/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md)

[Автотест](../../../../tests/web/routers/test_react_api_cors.py)

## Предусловия

Использовать изолированное приложение с тестовой БД и данными [общей фикстуры](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md#общие-условия). Если условия запроса не оговорены отдельно, использовать точный React Origin, действующую сессию и `Accept: application/json`. Для PUT отправлять `Content-Type: application/json`.

## Входные данные

У действующей сессии есть доступ к A с текстом `План`. Origin отличается от разрешённого. Тело PUT корректно.

## Шаги

1. Отправить OPTIONS с методом PUT и допустимым заголовком content-type с постороннего Origin.
2. Затем отдельно отправить фактический PUT с тем же Origin и действующей cookie.
3. Прочитать A с разрешённого Origin.

## Ожидаемый результат

OPTIONS даёт 403 без разрешающих CORS-заголовков. PUT даёт 403 с `detail: "invalid_origin"` без разрешающих CORS-заголовков. A содержит `План`.
