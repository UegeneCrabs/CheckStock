---
allureid: 926488b2-7c6e-4adb-b14c-af7c2dd04aae
task: codex/yandex-unit-economics-comments
type: automated
---

# B08 · Отказ записи в магазин вне доступной области (КП6)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-comments/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md)

[Автотест](../../../../tests/web/routers/test_react_api_cors.py)

## Предусловия

Использовать изолированное приложение с тестовой БД и данными [общей фикстуры](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md#общие-условия). Если условия запроса не оговорены отдельно, использовать точный React Origin, действующую сессию и `Accept: application/json`. Для PUT отправлять `Content-Type: application/json`.

## Входные данные

Товар `SKU-01` и комментарий есть в `hidden`, но магазин отсутствует в разрешённой области этой тестовой сессии.

## Шаги

1. Отправить PUT с `store_slug: "hidden"` и корректными остальными полями.
2. Проверить запись `hidden` в изолированной БД.

## Ожидаемый результат

HTTP 403 с `detail: "forbidden"`. Текст в `hidden` не меняется.
