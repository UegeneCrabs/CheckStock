---
allureid: f1465feb-2216-4546-bedc-7604bf1662cf
task: codex/yandex-unit-economics-progressive-loading
type: automated
---

# B04 · Область доступных кабинетов

Критерии К1 [утверждённого плана](../../../tasks/codex/yandex-unit-economics-progressive-loading/plan.md#критерии-приёмки). [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-progressive-loading/test-cases.md).

[Автотест](../../../../tests/web/api/test_marketplace_products_turnover.py).

## Предусловия

Активные сессии обоих хостов, preview Ozon включён. На границе действующего провайдера доступа настроить изолированную выборку `alpha` и `beta`; кабинет `hidden` заполнить данными того же формата. Один и тот же артикул или `nmID` в разных кабинетах имеет разные названия и суммы.

## Вход и шаги

1. Для каждой площадки вызвать `products` и `turnover` без `store`, затем с `store=alpha` и `store=beta`.
2. Вызвать все шесть GET с `store=hidden` и проверить штатный отказ на основном хосте и через React-прокси. Если подменяется провайдер доступа, сохранить штатную обработку сессии и выбора кабинета.

## Ожидаемый результат

Без `store` выданы только строки `alpha` и `beta`. В адресованном кабинете выданы его собственные значения, используя `store_slug` даже при совпадающем `product_key`. Для `hidden` возвращается `403` с JSON `ok: false`, непустым `error` и `Cache-Control: private, no-store`, без коллекции или данных кабинета.
