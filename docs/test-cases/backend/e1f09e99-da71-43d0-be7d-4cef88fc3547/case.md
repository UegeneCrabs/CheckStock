---
allureid: e1f09e99-da71-43d0-be7d-4cef88fc3547
task: codex/yandex-unit-economics-comments
type: automated
---

# B09 · Несуществующий артикул не создаёт комментарий (КП6)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-comments/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md)

[Автотест](../../../../tests/web/routers/test_react_api_cors.py)

## Предусловия

Использовать изолированное приложение с тестовой БД и данными [общей фикстуры](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md#общие-условия). Если условия запроса не оговорены отдельно, использовать точный React Origin, действующую сессию и `Accept: application/json`. Для PUT отправлять `Content-Type: application/json`.

## Входные данные

`north` доступен, но артикула `MISSING-01` в каталоге и таблице комментариев нет.

## Шаги

1. Отправить PUT для `north` / `MISSING-01` и выполнить разрешённый GET.

## Ожидаемый результат

HTTP 404 с `detail: "not_found"`. В последующем GET нет записи для `MISSING-01`.
