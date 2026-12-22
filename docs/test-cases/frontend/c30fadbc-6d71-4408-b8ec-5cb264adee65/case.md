---
allureid: c30fadbc-6d71-4408-b8ec-5cb264adee65
task: codex/yandex-unit-economics-api-v2-performance
type: automated
---

# P-F07 · Оценка цены покупателя не меняет источник цены Пэй (КП3)

[План и критерии приёмки](../../../tasks/codex/yandex-unit-economics-api-v2-performance/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-api-v2-performance/test-cases.md)

[Автотест](../../../../frontend/tests/integration/yandex-economics-v2.test.tsx).

## Предусловия

Действуют React-сессия и флаг ЯМ. В каталоге у A/S наблюдавшаяся ранее цена покупателя `910 ₽`.

## Данные

В обоих ответах расчёта у A/S `buyer_price: 870`, `buyer_estimated: true`, `pay_price: 820`, `pay_estimated: false`, `seller_price: 1000`, `seller_fresh: true`. Поля `origins` нет. В `price` и значениях калькулятора передать соответствующие вычисленные цены.

## Шаги

Открыть таблицу и карточку A. Сверить покупательскую цену и её пометку в таблице, затем источники покупательской цены и цены Пэй в карточке.

## Ожидаемый результат

Таблица и карточка показывают цену покупателя `870 ₽` как расчётную оценку. Подпись в карточке поясняет оценку по последнему СПП. Цена Пэй `820 ₽` сохраняет подпись наблюдения витрины.
