---
allureid: 991ffe3c-dccf-482c-9487-dae8287d44d6
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Одинаковый перенос кнопкой и мышью

[План · R4](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#возврат-карточки-ozon-и-выделение-общих-хуков) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#возврат-ozon-и-общие-хуки)

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

Открыть «Экономику» ЯМ на тестовых данных. До открытия задать порядок в localStorage по ключу `checkstock.yandex.unitEconomics.blockOrder.v1`. При проверке переноса использовать чистый профиль.

## Входные данные

Есть дневные данные. Исходный порядок calculator, chart, history. Раскрыты только первые два блока.

## Шаги

Перенести chart на одно место вверх кнопкой. Восстановить исходные условия и перетащить chart на calculator. В обоих случаях проверить фокус, ARIA, хранилище и перезагрузку.

## Ожидаемый результат

В обоих случаях порядок chart, calculator, history в DOM и в сохранённом массиве, после перезагрузки тот же. Сразу после переноса фокус на видимом заголовке chart, aria-expanded и aria-controls соответствуют секциям. Первая кнопка вверх и последняя вниз недоступны. Перенос не загружает данные.
