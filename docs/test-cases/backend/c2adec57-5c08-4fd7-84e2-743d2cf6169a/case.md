---
allureid: c2adec57-5c08-4fd7-84e2-743d2cf6169a
task: codex/yandex-unit-economics-progressive-loading
type: automated
---

# B07 · Точные пути и методы React-прокси

Критерии К1 [утверждённого плана](../../../tasks/codex/yandex-unit-economics-progressive-loading/plan.md#критерии-приёмки). [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-progressive-loading/test-cases.md).

[Автотест](../../../../tests/web/api/test_marketplace_products_turnover.py).

## Предусловия

Оба хоста обслуживаются приложением, на React-хосте есть действующая React-cookie, на основном хосте есть действующая основная cookie.

## Вход и шаги

1. Для каждого из шести точных путей через `/static/checkstock-ui` на React-хосте проверить разрешённый GET.
2. Там же послать к этим путям `POST`, `PUT`, `PATCH`, `DELETE`, `HEAD`, `OPTIONS`. Для каждого пути отправить GET к соседним вариантам с суффиксами `/` и `-extra`.
3. Запросить точные пути с префиксом `/static/checkstock-ui` на основном хосте.

## Ожидаемый результат

Точные GET проходят через React-прокси с `200`. Остальные перечисленные обращения отклоняются на границе прокси с `404` и `Cache-Control: no-store`, без редиректа и без чтения товарных данных. Для отказов с телом действует JSON-формат прокси.
