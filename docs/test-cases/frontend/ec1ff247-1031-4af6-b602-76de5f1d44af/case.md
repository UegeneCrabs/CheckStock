---
allureid: ec1ff247-1031-4af6-b602-76de5f1d44af
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-F06 · Последняя цена продавца помечена по серверному признаку (КП3)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md)

[Автотест](../../../../frontend/tests/integration/yandex-economics-v2.test.tsx).

## Предусловия

Действуют React-сессия и флаг ЯМ. Товар A/S присутствует в каталоге, складе и расчёте.

## Данные

В `price_check` адресного расчёта `seller_price: 990`, `seller_fresh: false`, `seller_checked_at: null`. Цена покупателя и цена Пэй заданы. В значениях калькулятора цена продавца также `990`. Поля `origins` нет.

## Шаги

Открыть карточку A и проверить значение и подпись источника цены продавца.

## Ожидаемый результат

Карточка показывает `990 ₽` с подписью последней цены продавца из API. Отсутствие времени наблюдения не мешает отобразить подпись на основании `seller_fresh`.
