---
allureid: 2ab9f2e0-24bd-4999-8278-619ccefd7834
task: codex/yandex-unit-economics-progressive-loading
type: automated
---

# B17 · Отклонение периода из 367 дней

Критерии К8 [утверждённого плана](../../../tasks/codex/yandex-unit-economics-progressive-loading/plan.md#критерии-приёмки). [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-progressive-loading/test-cases.md).

[Автотест](../../../../tests/web/api/test_marketplace_products_turnover.py).

## Предусловия

Москва `2026-10-04`. У пользователя действующая сессия и права на каждую площадку, preview Ozon включён. Подготовить контроль обращения к репозиториям товарных данных.

## Вход и шаги

Для каждого из трёх новых GET `turnover` отправить `date_from=2025-10-02&date_to=2026-10-03`. Длина между границами с учётом обеих дат равна 367 дням.

## Ожидаемый результат

Возвращается `400`, JSON с `ok: false` и непустым `error`, заголовок `Cache-Control: private, no-store`. Ошибка указывает на ограничение 366 дней. Репозитории товарооборота за время запроса не вызваны.
