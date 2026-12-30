---
allureid: 44c0a341-edc6-4670-b321-31543adb15d7
task: codex/yandex-unit-economics-comments
type: automated
---

# B05 · Соседний маршрут импорта не открывается в React-прокси (КП6)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-comments/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md)

[Автотест](../../../../tests/web/routers/test_react_api_cors.py)

## Предусловия

Использовать изолированное приложение с тестовой БД и данными [общей фикстуры](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md#общие-условия). Если условия запроса не оговорены отдельно, использовать точный React Origin, действующую сессию и `Accept: application/json`. Для PUT отправлять `Content-Type: application/json`.

## Входные данные

Действующая сессия и разрешённый Origin. Для существующего товара C записи нет.

## Шаги

1. Отправить POST на путь комментариев с суффиксом `/import`, передав валидный комментарий для C.
2. Затем прочитать записи разрешённым GET.

## Ожидаемый результат

HTTP 404 с `detail: "not_found"`, без разрешающих CORS-заголовков. Запись C отсутствует.
