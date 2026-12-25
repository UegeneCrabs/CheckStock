---
allureid: 72e55fdd-02c8-42d6-aec6-8dd27993fef5
task: codex/yandex-unit-economics-progressive-loading
type: automated
---

# B16 · Отклонение незавершённого дня

Критерии К8 [утверждённого плана](../../../tasks/codex/yandex-unit-economics-progressive-loading/plan.md#критерии-приёмки). [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-progressive-loading/test-cases.md).

[Автотест](../../../../tests/web/api/test_marketplace_products_turnover.py).

## Предусловия

Москва `2026-10-04`. У пользователя действующая сессия и права на каждую площадку, preview Ozon включён. Подготовить контроль обращения к репозиториям товарных данных.

## Вход и шаги

Для каждого из трёх новых GET `turnover` отправить `date_from=2026-10-03&date_to=2026-10-04`.

## Ожидаемый результат

Возвращается `400`, JSON с `ok: false` и непустым `error`, заголовок `Cache-Control: private, no-store`. Ошибка указывает на незавершённый день 4 октября. Репозитории товарооборота за время запроса не вызваны.
