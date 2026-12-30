---
allureid: 420d4da7-c39e-4637-881e-2965b9356793
task: codex/yandex-unit-economics-comments
type: automated
---

# B01 · GET возвращает комментарии доступных магазинов Яндекса (КП3, КП6)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-comments/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md)

[Автотест](../../../../tests/web/routers/test_react_api_cors.py)

## Предусловия

Использовать изолированное приложение с тестовой БД и данными [общей фикстуры](../../../tasks/codex/yandex-unit-economics-comments/test-cases.md#общие-условия). Если условия запроса не оговорены отдельно, использовать точный React Origin, действующую сессию и `Accept: application/json`. Для PUT отправлять `Content-Type: application/json`.

## Входные данные

В тестовой базе есть записи для `north` и `south` на Яндексе, запись `hidden` вне разрешённого набора магазинов и комментарий Ozon с ключом A.

## Шаги

1. Вызвать GET через прокси с действующей сессией и разрешённым Origin.
2. Сопоставить записи ответа по ключам без учёта порядка.

## Ожидаемый результат

HTTP 200, JSON `comments` содержит только записи `north` и `south` Яндекса с точными значениями текстов. Есть credentialed CORS для разрешённого Origin и `Cache-Control: private, no-store`.
