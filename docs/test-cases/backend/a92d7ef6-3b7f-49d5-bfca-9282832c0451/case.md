---
allureid: a92d7ef6-3b7f-49d5-bfca-9282832c0451
task: codex/yandex-unit-economics-progressive-loading
type: automated
---

# B12 · Явный период на нижней и верхней границах

Критерии К8 [утверждённого плана](../../../tasks/codex/yandex-unit-economics-progressive-loading/plan.md#критерии-приёмки). [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-progressive-loading/test-cases.md).

[Автотест](../../../../tests/web/api/test_marketplace_products_turnover.py).

## Предусловия

Москва `2026-10-04`, активный пользователь имеет доступ на всех трёх площадках, preview Ozon включён.

## Вход и шаги

Для каждого из трёх `turnover` отправить `period_days=14` и обе пары ISO-дат отдельными GET.

| Запрос | `date_from` | `date_to` |
| --- | --- | --- |
| Один день | `2026-10-03` | `2026-10-03` |
| 366 дней | `2025-10-03` | `2026-10-03` |

## Ожидаемый результат

Оба ответа по каждой площадке имеют `200` и `period_mode=custom`. `period_from` и `period_to` соответствуют паре запроса. `period_days` равен `1` или `366` соответственно. `last_complete_day=2026-10-03`.
