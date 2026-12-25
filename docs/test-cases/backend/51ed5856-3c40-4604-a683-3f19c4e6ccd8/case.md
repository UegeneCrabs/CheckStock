---
allureid: 51ed5856-3c40-4604-a683-3f19c4e6ccd8
task: codex/yandex-unit-economics-progressive-loading
type: automated
---

# B05 · Пустой доступный кабинет

Критерии К1, К2 [утверждённого плана](../../../tasks/codex/yandex-unit-economics-progressive-loading/plan.md#критерии-приёмки). [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-progressive-loading/test-cases.md).

[Автотест](../../../../tests/web/api/test_marketplace_products_turnover.py).

## Предусловия

Настроен доступный кабинет `empty` без карточек всех трёх площадок. Другой доступный кабинет заполнен. Preview Ozon включён. У `empty` сохранены подтверждения заказов без строк.

## Вход и шаги

С действующей сессией вызвать оба ресурса каждой площадки с `store=empty`. У ТО указать `date_from=2026-10-03&date_to=2026-10-03` при московской дате `2026-10-04`.

## Ожидаемый результат

Все ответы имеют `200` и `ok: true`. `products` и `turnovers` равны `[]` в соответствующих ответах. Для ТО переданы метаданные однодневного периода. Указанная область сохраняется даже при наличии данных в другом кабинете.
