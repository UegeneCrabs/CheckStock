---
allureid: f94c9aef-e198-458c-9484-7d94b14d406f
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-F08 · Отсутствующая цена имеет подпись об отсутствии данных (КП3)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md)

[Автотест](../../../../frontend/tests/integration/yandex-economics-v2.test.tsx).

## Предусловия

Действуют React-сессия и флаг ЯМ. Товар A/S есть в пакетном ответе благодаря наличию остатка.

## Данные

В каталоге нет сохранённых цен A/S. В обоих ответах расчёта и в значениях калькулятора цены продавца, покупателя и Пэй равны `null`. Передать `seller_fresh: false`, `buyer_estimated: false`, `pay_estimated: false`. Поля `origins` нет.

## Шаги

Открыть карточку A и проверить значения и подписи источников всех трёх цен.

## Ожидаемый результат

Для каждой неизвестной цены виден прочерк с подписью отсутствия цены или сохранённой скидки. Прочерк сохраняется при `seller_fresh: false` и не получает подпись последней цены.
