---
allureid: 164291a8-8ef9-4716-8d11-03c45cc91b20
task: codex/yandex-unit-economics-comments
type: automated
---

# B07 · Истёкшая сессия блокирует GET и PUT (КП6)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-comments/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md)

[Автотест](../../../../tests/web/routers/test_react_api_cors.py)

## Предусловия

Использовать изолированное приложение с тестовой БД и данными [общей фикстуры](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md#общие-условия). Если условия запроса не оговорены отдельно, использовать точный React Origin, действующую сессию и `Accept: application/json`. Для PUT отправлять `Content-Type: application/json`.

## Входные данные

Cookie с просроченной сессией, разрешённый Origin, валидный запрос записи A с новым текстом.

## Шаги

1. Отправить GET и PUT на точный путь.
2. Повторно прочитать A с другой действующей сессией.

## Ожидаемый результат

Оба ответа 401 с `ok: false` и `error: "Требуется вход в систему"`, без данных комментариев и без редиректа. Разрешающий CORS-заголовок для настроенного Origin включён. A сохранил прежний текст.
