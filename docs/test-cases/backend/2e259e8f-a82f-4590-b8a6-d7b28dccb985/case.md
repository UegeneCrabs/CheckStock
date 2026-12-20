---
allureid: 2e259e8f-a82f-4590-b8a6-d7b28dccb985
task: codex/yandex-unit-economics-toggle
type: automated
---

# B03 · Пользователь без назначения получает HTML FastAPI (AC1, AC2)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). React-origin настроен. A и B имеют доступ к странице, запросы выполняются с разными cookie.

## Данные

Назначение есть у A. B открывает тот же `GET P?Q` со своей FastAPI-сессией.

## Шаги

1. Открыть `P?Q` от A и подтвердить персональный `302` для контрольного запроса.
2. Открыть тот же URL от B и прочитать его первый ответ.

## Ожидаемый результат

Ответ B имеет статус `200`, `Content-Type` с `text/html`, заголовок страницы юнит-экономики Яндекс Маркета и конфигурацию её загрузки данных с `P?data=1`. Заголовок `Location` отсутствует.
