---
allureid: 142766c3-0011-4fe4-b45f-d82a765d6a4c
task: codex/yandex-unit-economics-toggle
type: automated
---

# B21 · Флаг ЯМ не меняет HTML юнит-экономики WB (AC5)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). React-origin настроен. У A есть доступ к юнит-экономике WB.

## Данные

A назначен. `GET /sales/unit-economics-1c`.

## Шаги

1. Открыть `/sales/unit-economics-1c` с FastAPI-сессией A.
2. Проверить первый статус, тип и название страницы.

## Ожидаемый результат

Ответ `200` с `text/html` страницы юнит-экономики Wildberries. Заголовок `Location` отсутствует.
