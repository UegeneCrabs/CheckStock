---
allureid: 97717f55-2522-4a83-bd28-866cd92ba3f9
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Явный пересчёт без изменения полей

[План Ozon](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#компактный-react-калькулятор-ozon) · [Сценарии Ozon](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#компактный-react-калькулятор-ozon) · [Автотест](../../../../frontend/tests/integration/ozon-calculator-layout.test.tsx)

Критерии приёмки — OZ-C2.

## Предусловия

Тестовая сессия с включённым React-интерфейсом Ozon и доступом к магазину GOGOL. Артикул A-17, при отсутствии других данных в кейсе. Подменить ответы API и записывать запросы. Суффиксы маршрутов ниже относятся к префиксу /static/checkstock-ui/api/unit-economics-1c/ozon. Использовать только тестовые ответы для записи цены.

## Входные данные

В карточке активного товара цена поставщика 1 000 ₽, цена с акцией 900 ₽, закупка 400 ₽, без ручных правок. `/prices/calculate` возвращает исходные цены, `/calculator/calculate` — `result.margin=132`.

## Шаги

1. Дождаться исходной карточки и нажать «Пересчитать» без изменения значений.
2. Дождаться ответа и сравнить журнал запросов и сводку.

## Ожидаемый результат

- Сначала один `POST /prices/calculate` с `initialize=true` и исходными ценами, затем один `POST /calculator/calculate` с исходными сценарными значениями и пустыми правками. Оба адресованы текущим магазину и артикулу. Показана прибыль 132 ₽. Предпросмотра и подтверждения цены нет.
