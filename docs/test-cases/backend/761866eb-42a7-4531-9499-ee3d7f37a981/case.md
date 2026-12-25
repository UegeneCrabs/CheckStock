---
allureid: 761866eb-42a7-4531-9499-ee3d7f37a981
task: codex/yandex-unit-economics-progressive-loading
type: automated
---

# B03 · Проверка сессии на новых GET

Критерии К1 [утверждённого плана](../../../tasks/codex/yandex-unit-economics-progressive-loading/plan.md#критерии-приёмки). [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-progressive-loading/test-cases.md).

[Автотест](../../../../tests/web/api/test_marketplace_products_turnover.py).

## Предусловия

На каноническом хосте доступны прямые маршруты и маршруты React API. Имеются действующая и истёкшая сессии, а также отдельная учётная запись, деактивированная после выдачи сессии. Preview Ozon включён.

## Вход и шаги

1. Для шести GET послать запросы без cookie на обоих штатных входах с `Accept: text/html`. Для React использовать `/static/checkstock-ui`.
2. Повторить с действующим токеном в прежней `__Host-paketa_ui_session`, с истёкшей сессией и сессией деактивированного пользователя.
3. Пробу ложного успеха обеспечить данными в доступном кабинете. Зафиксировать обращения к чтению каталога и ТО за время запросов.

## Ожидаемый результат

Для каждого отказа `401` и JSON с `ok: false` и непустым `error`, заголовок `Cache-Control: private, no-store`. Заголовок `Location` отсутствует. Наблюдаемые вызовы чтения товарных данных отсутствуют.
