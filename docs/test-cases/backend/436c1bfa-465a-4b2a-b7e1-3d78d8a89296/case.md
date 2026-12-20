---
allureid: 436c1bfa-465a-4b2a-b7e1-3d78d8a89296
task: codex/feature-toggle-redirect
type: automated
---

# BE01 · Включённый флаг перенаправляет HTML-запрос на React (КП1, КП4)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_economics_redirect.py).

## Предусловия

Сессия A на основном сайте действительна. Флаг назначен A, React-origin настроен.

## Данные

GET `P?Q` на основном сайте.

## Шаги

1. Отправить запрос с cookie A и `Accept: text/html`, отключив автоматический переход.
2. Проверить статус и заголовки первого ответа.

## Ожидаемый результат

Статус `302`. `Location` равен `https://ui.example.test` + `P?Q`. `Cache-Control` содержит `private` и `no-store`.
