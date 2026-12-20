---
allureid: 345dd4d2-7b47-4c24-807f-43f172c65352
task: codex/yandex-unit-economics-toggle
type: automated
---

# B05 · Сбой чтения назначения оставляет HTML доступным (AC2)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Сессия A и данные страницы доступны. Фикстура имитирует сбой только при чтении назначения, например ошибку хранилища.

## Данные

React-origin настроен, чтение персональных флагов падает. `GET P?Q` от A.

## Шаги

1. Включить сбой чтения на время запроса.
2. Открыть `P?Q` с действующей FastAPI-сессией A.

## Ожидаемый результат

Ответ `200` с `text/html` и заголовком юнит-экономики Яндекс Маркета. Заголовок `Location` отсутствует.
