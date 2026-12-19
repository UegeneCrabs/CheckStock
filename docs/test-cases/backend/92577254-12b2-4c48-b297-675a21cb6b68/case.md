---
allureid: 92577254-12b2-4c48-b297-675a21cb6b68
task: codex/feature-toggle-redirect
type: automated
---

# BE02 · Пользователь без назначения получает шаблон FastAPI (КП1, КП4)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_economics_redirect.py).

## Предусловия

React-origin настроен. Флаг назначен только A. У A и B отдельные действительные сессии на основном сайте.

## Данные

Один и тот же GET `P?Q` от A и B.

## Шаги

1. С cookie A получить первый ответ на `P?Q`.
2. Отправить тот же запрос с cookie B и проверить статус, тип ответа и содержимое.

## Ожидаемый результат

A получает `302` на React. B получает `200`, `text/html` и шаблон «Юнит-экономика Ozon» без заголовка `Location`.
