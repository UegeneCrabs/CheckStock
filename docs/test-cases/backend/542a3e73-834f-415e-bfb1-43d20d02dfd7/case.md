---
allureid: 542a3e73-834f-415e-bfb1-43d20d02dfd7
task: codex/feature-toggle-redirect
type: automated
---

# BE03 · При ненастроенном React-origin доступен FastAPI (КП1)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_economics_redirect.py).

## Предусловия

Флаг назначен A. Основной сайт настроен без `CHECKSTOCK_UI_ORIGIN`; сессия A действительна.

## Данные

GET `P?Q` от A.

## Шаги

1. Запросить страницу по маршруту `P?Q` без автоматического перехода.
2. Проверить HTTP-ответ.

## Ожидаемый результат

Получен `200` с `Content-Type: text/html` и шаблоном «Юнит-экономика Ozon», заголовок `Location` отсутствует.
