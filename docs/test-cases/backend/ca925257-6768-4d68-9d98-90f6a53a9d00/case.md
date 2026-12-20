---
allureid: ca925257-6768-4d68-9d98-90f6a53a9d00
task: codex/yandex-unit-economics-toggle
type: automated
---

# B07 · FastAPI проверяет сессию до выбора версии страницы (AC2, AC4)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Сохранить назначение A, но отправить запрос без FastAPI-cookie. Установить `Accept: text/html`.

## Данные

A назначен, React-origin настроен. HTML-запрос `GET P?Q` без действующей FastAPI-cookie.

## Шаги

1. Послать `GET P?Q` на FastAPI без автоматического следования за редиректом.
2. Проверить его первый статус и `Location`.

## Ожидаемый результат

Первый ответ `303` с `Location: /login`. До входа HTML страницы и переход на React отсутствуют.
