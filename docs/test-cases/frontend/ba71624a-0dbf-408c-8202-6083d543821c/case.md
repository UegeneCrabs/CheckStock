---
allureid: ba71624a-0dbf-408c-8202-6083d543821c
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-F12 · Оценка цены Пэй не меняет источник цены покупателя (КП3)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md)

[Автотест](../../../../frontend/tests/integration/yandex-economics-v2.test.tsx).

## Предусловия

Действуют React-сессия и флаг ЯМ. Товар A/S присутствует в каталоге, складе и расчёте.

## Данные

В обоих ответах расчёта у A/S `buyer_price: 870`, `buyer_estimated: false`, `pay_price: 810`, `pay_estimated: true`, `seller_price: 1000`, `seller_fresh: true`. Поля `origins` нет. В `price` и значениях калькулятора передать соответствующие вычисленные цены.

## Шаги

Открыть таблицу и карточку A. Сверить покупательскую цену в таблице и подписи покупательской цены и цены Пэй в карточке.

## Ожидаемый результат

Цена Пэй `810 ₽` имеет подпись расчётной оценки по последней скидке Пэй. Цена покупателя `870 ₽` сохраняет подпись наблюдения витрины в карточке и отображается в таблице без отметки оценки.
