---
allureid: c40f15ab-2313-4973-866f-1c535ed13a94
task: codex/yandex-unit-economics-comments
type: automated
---

# B04 · Посторонний метод не проходит через прокси (КП6)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-comments/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md)

[Автотест](../../../../tests/web/routers/test_react_api_cors.py)

## Предусловия

Использовать изолированное приложение с тестовой БД и данными [общей фикстуры](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md#общие-условия). Если условия запроса не оговорены отдельно, использовать точный React Origin, действующую сессию и `Accept: application/json`. Для PUT отправлять `Content-Type: application/json`.

## Входные данные

Действующая сессия и разрешённый Origin. Записано исходное состояние A.

## Шаги

1. Отправить POST на точный путь комментариев Яндекса, затем OPTIONS с запрошенным POST.
2. Прочитать A разрешённым GET.

## Ожидаемый результат

Оба ответа 404 с `detail: "not_found"` и без разрешающих CORS-заголовков. Подтверждённое значение A прежнее.
