---
allureid: 341eac0d-59ad-429b-a24c-ee9f8c490562
task: codex/yandex-unit-economics-progressive-loading
type: automated
---

# B02 · Рабочие сессии и приватная выдача

Критерии К1 [утверждённого плана](../../../tasks/codex/yandex-unit-economics-progressive-loading/plan.md#критерии-приёмки). [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-progressive-loading/test-cases.md).

[Автотест](../../../../tests/web/api/test_marketplace_products_turnover.py).

## Предусловия

Активному пользователю доступны тестовые кабинеты трёх площадок. Preview Ozon включён. Для одного пользователя создать отдельные штатные сессии и cookie основного и React-хоста.

## Вход и шаги

1. Сохранить по одной товарной карточке и известному денежному факту для каждой площадки в кабинете `alpha`. Зафиксировать московскую дату запроса.
2. Вызвать оба ресурса каждой площадки на основном хосте с `store=alpha` и cookie основного хоста.
3. Вызвать те же GET с теми же параметрами на React-хосте по пути с префиксом `/static/checkstock-ui` и React-cookie. Сравнить ответы каждого ресурса попарно.

## Ожидаемый результат

Каждый вызов возвращает `200`, `Content-Type: application/json`, `Cache-Control: private, no-store` и `ok: true`. JSON на двух входах совпадает, коллекция содержит факты кабинета `alpha`. `marketplace` идентифицирует площадку запрошенного пути. Привязка проверяется через полноразмерное HTTP-приложение, включая переписывание пути и разбор cookie.
