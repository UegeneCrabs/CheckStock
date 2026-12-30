---
allureid: eaf1a3e9-b807-4d3c-be2f-5d1d235100ac
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Тарифная оценка логистики для новинки

[План Ozon](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md#компактный-react-калькулятор-ozon) · [Сценарии Ozon](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md#компактный-react-калькулятор-ozon) · [Автотест](../../../../frontend/tests/integration/ozon-calculator-layout.test.tsx)

Критерии приёмки — OZ-C3.

## Предусловия

Тестовая сессия с включённым React-интерфейсом Ozon и доступом к магазину GOGOL. Артикул A-17, при отсутствии других данных в кейсе. Подменить ответы API и записывать запросы. Суффиксы маршрутов ниже относятся к префиксу /static/checkstock-ui/api/unit-economics-1c/ozon. Использовать только тестовые ответы для записи цены.

## Входные данные

Новинка со снимком тарифной оценки `volume_l=2`. Вернуть `new_logistics_estimate.inputs.forward=50`, итог 70 ₽. Для ручной прямой логистики `62,50` вернуть итог 82,50 ₽. После очистки вернуть исходные 50 ₽ и 70 ₽. Ответы должны сохранять источник оценки в `new_product_costs.logistics`.

## Шаги

1. Открыть «Подробная логистика FBO» и задержать первичный расчёт. Проверить состояние загрузки и выдать ответ с оценкой.
2. Изменить «Прямая логистика» на `62,50` и отправить форму оценки. Затем очистить поле и отправить ещё раз.

## Ожидаемый результат

- Показаны источник оценки, объём 2 л, исходные 50 ₽ и итог 70 ₽/шт. Запросы используют `/prices/calculate` и `/calculator/calculate`, без чтения маршрутных тарифов и без POST `/logistics/calculate`.
- Первая отправка передаёт `values.new_logistics_overrides.forward='62.50'` и обновляет итог до 82,50 ₽. Очистка убирает ручной `forward` из overrides и возвращает 50 ₽ и 70 ₽ из ответа.
