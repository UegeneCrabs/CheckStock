---
allureid: eb1bf48a-52cb-4ad1-a628-b2d8d1ae2881
task: codex/yandex-unit-economics-toggle
type: automated
---

# B02 · HTML-переход использует настроенный React-origin и исходный query (AC2)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Использовать отличимый тестовый React-origin и действующую сессию A на FastAPI.

## Данные

A назначен. `GET P?Q`; `CHECKSTOCK_UI_ORIGIN` настроен на тестовый React.

## Шаги

1. Послать `GET P?Q` на FastAPI. Отключить следование за редиректом.
2. Прочитать статус, `Location` и `Cache-Control` первого ответа.

## Ожидаемый результат

Ответ `302`, `Location` точно равен `React + P + '?' + Q`. Сохранены порядок, повторения `tag`, пустое значение и исходное кодирование. В `Cache-Control` есть обе директивы `private` и `no-store`.
