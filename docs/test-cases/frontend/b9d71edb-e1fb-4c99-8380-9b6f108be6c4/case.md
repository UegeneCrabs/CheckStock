---
allureid: b9d71edb-e1fb-4c99-8380-9b6f108be6c4
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Пустой расход и ручной ноль в черновике

[План Ozon](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#компактный-react-калькулятор-ozon) · [Сценарии Ozon](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#компактный-react-калькулятор-ozon) · [Автотест](../../../../frontend/tests/integration/ozon-calculator-layout.test.tsx)

Критерии приёмки — OZ-C2.

## Предусловия

Тестовая сессия с включённым React-интерфейсом Ozon и доступом к магазину GOGOL. Артикул A-17, при отсутствии других данных в кейсе. Подменить ответы API и записывать запросы. Суффиксы маршрутов ниже относятся к префиксу /static/checkstock-ui/api/unit-economics-1c/ozon. Использовать только тестовые ответы для записи цены.

## Входные данные

Исходный `fulfillment=35`. Для первого ответа сценария вернуть `fulfillment=null`, неопределённые прибыль и ROI. Для второго — `fulfillment=0`, `result.margin=0`, `margin_percent=0`, `roi=0`. Связанные цены одинаковы в обоих ответах.

## Шаги

1. Очистить поле «ФФ», дождаться пересчёта и сверить его вход и результат.
2. Ввести `0` в то же поле, дождаться пересчёта и сверить результаты ещё раз.

## Ожидаемый результат

- Очистка передаёт `edits` с `{field: fulfillment, value: null}`. У пустого поля и неизвестных итогов виден прочерк. Вторая правка передаёт строковое числовое значение `'0'`, поле отображает 0, в сводке видны 0 ₽ и 0 %. Связанные цены сохраняются из ответов.
