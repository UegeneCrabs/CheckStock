---
allureid: f7456f0c-c1be-4934-83ff-bec9acde8aeb
task: codex/yandex-unit-economics-progressive-loading
type: automated
---

# B24 · Подтверждённый ноль и неизвестный ТО WB

Критерии К8 [утверждённого плана](../../../tasks/codex/yandex-unit-economics-progressive-loading/plan.md#критерии-приёмки). [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-progressive-loading/test-cases.md).

[Автотест](../../../../tests/infrastructure/test_marketplace_wb_repository.py).

## Предусловия

У WB в `alpha` и `beta` доступны одинаковые карточки `12345678 / S`. У обеих сохранён положительный факт заказа `2026-09-30`. Вчера по Москве `2026-10-03`.

## Вход и шаги

1. Для `alpha` сохранить маркер `WB/orders` успешной загрузки `2026-10-03`, оставив воронку пустой. В `beta` нет маркера, дневных фактов и агрегата за эти даты.
2. Вызвать `GET /api/v2/marketplaces/wb/turnover?date_from=2026-10-03&date_to=2026-10-03`.

## Ожидаемый результат

В `alpha` числовой `turnover=0`, известен один день из одного, `complete=true`. В `beta` `turnover=null`, известно ноль дней из одного, `complete=false`. Оба результата адресуемы по `store_slug` и одному строковому `product_key="12345678"`.
