---
allureid: a671db90-5ddb-4fb8-a86f-058745c34c33
task: codex/yandex-unit-economics-progressive-loading
type: automated
---

# B13 · Отклонение периода с одной датой

Критерии К8 [утверждённого плана](../../../tasks/codex/yandex-unit-economics-progressive-loading/plan.md#критерии-приёмки). [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-progressive-loading/test-cases.md).

[Автотест](../../../../tests/web/api/test_marketplace_products_turnover.py).

## Предусловия

Москва `2026-10-04`. У пользователя действующая сессия и права на каждую площадку, preview Ozon включён. Подготовить контроль обращения к репозиториям товарных данных.

## Вход и шаги

Для каждого из трёх новых GET `turnover` отправить `date_from=2026-10-01` без `date_to`. Повторить с `date_to=2026-10-03` без `date_from`.

## Ожидаемый результат

Возвращается `400`, JSON с `ok: false` и непустым `error`, заголовок `Cache-Control: private, no-store`. Ошибка указывает, что нужны обе границы периода. Репозитории товарооборота за время запроса не вызваны.
