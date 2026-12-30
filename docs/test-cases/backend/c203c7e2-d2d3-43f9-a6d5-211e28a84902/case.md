---
allureid: c203c7e2-d2d3-43f9-a6d5-211e28a84902
task: codex/yandex-unit-economics-comments
type: automated
---

# B12 · Preflight отклоняет неподдерживаемый заголовок (КП6)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-comments/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md)

[Автотест](../../../../tests/web/routers/test_react_api_cors.py)

## Предусловия

Использовать изолированное приложение с тестовой БД и данными [общей фикстуры](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md#общие-условия). Если условия запроса не оговорены отдельно, использовать точный React Origin, действующую сессию и `Accept: application/json`. Для PUT отправлять `Content-Type: application/json`.

## Входные данные

Разрешённый Origin, cookie отсутствует.

## Шаги

1. Отправить OPTIONS с методом PUT и списком заголовков `content-type, x-checkstock-unsupported`.
2. Проверить ответ и контрольную запись.

## Ожидаемый результат

HTTP 403 без разрешающих CORS-заголовков. Контрольная запись не меняется.
