---
allureid: dbd99c52-cd69-4a7e-af68-5b960c2d9bf3
task: codex/yandex-unit-economics-comments
type: automated
---

# B10 · Сервер отклоняет текст длиннее лимита (КП2, КП6)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-comments/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md)

[Автотест](../../../../tests/web/routers/test_react_api_cors.py)

## Предусловия

Использовать изолированное приложение с тестовой БД и данными [общей фикстуры](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md#общие-условия). Если условия запроса не оговорены отдельно, использовать точный React Origin, действующую сессию и `Accept: application/json`. Для PUT отправлять `Content-Type: application/json`.

## Входные данные

Доступный товар A с текстом `План`, правильные Origin и сессия.

## Шаги

1. Отправить PUT с текстом из 481 символа `a`, затем выполнить разрешённый GET.

## Ожидаемый результат

HTTP 422 с ошибкой валидации поля `text`. Последующий GET для A возвращает `План`.
