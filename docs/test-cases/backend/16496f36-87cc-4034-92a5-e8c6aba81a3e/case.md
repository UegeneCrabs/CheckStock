---
allureid: 16496f36-87cc-4034-92a5-e8c6aba81a3e
task: codex/yandex-unit-economics-progressive-loading
type: automated
---

# B15 · Отклонение обратных границ периода

Критерии К8 [утверждённого плана](../../../tasks/codex/yandex-unit-economics-progressive-loading/plan.md#критерии-приёмки). [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-progressive-loading/test-cases.md).

[Автотест](../../../../tests/web/api/test_marketplace_products_turnover.py).

## Предусловия

Москва `2026-10-04`. У пользователя действующая сессия и права на каждую площадку, preview Ozon включён. Подготовить контроль обращения к репозиториям товарных данных.

## Вход и шаги

Для каждого из трёх новых GET `turnover` отправить `date_from=2026-10-03&date_to=2026-10-02`.

## Ожидаемый результат

Возвращается `400`, JSON с `ok: false` и непустым `error`, заголовок `Cache-Control: private, no-store`. Ошибка указывает на порядок границ периода. Репозитории товарооборота за время запроса не вызваны.
