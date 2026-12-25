---
allureid: 31700b3f-35a0-49a9-9a64-f3b6bf1283e2
task: codex/yandex-unit-economics-progressive-loading
type: automated
---

# B21 · Подтверждения и устаревшие данные Ozon

Критерии К8 [утверждённого плана](../../../tasks/codex/yandex-unit-economics-progressive-loading/plan.md#критерии-приёмки). [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-progressive-loading/test-cases.md).

[Автотест](../../../../tests/web/api/test_marketplace_products_turnover.py).

## Предусловия

Есть доступ к четырём кабинетам Ozon. В каждом сохранена неслужебная карточка `A`. Preview включён, московская дата `2026-10-04`.

## Входные данные

| Кабинет | Данные за `2026-10-03` |
| --- | --- |
| `native` | Нативные завершённые подтверждения FBO и FBS, заказов нет. |
| `legacy` | Только старый маркер `economics_source_days` для Ozon/`orders`, заказов нет. |
| `missing` | Ни подтверждений, ни заказов. В глобальном состоянии синхронизации есть недавняя успешная дата. |
| `stale` | Завершённые подтверждения FBO и FBS, сохранённый заказ `140` и отмена `40`. Поздняя попытка синхронизации завершилась ошибкой (`ok=0`). |

## Вход и шаги

Вызвать `GET /api/v2/marketplaces/ozon/turnover?date_from=2026-10-03&date_to=2026-10-03` и сравнить записи четырёх кабинетов с действующими нормализованными признаками ТО.

## Ожидаемый результат

`native` и `legacy` дают `0`, покрытие `1/1` и `complete=true`. `missing` даёт `null`, `0/1`, `complete=false` и дату `2026-10-03` среди пропусков. `stale` даёт `100`, `1/1`, `stale=true` и `complete=false`. Устаревший результат сохраняет дату известного факта.
