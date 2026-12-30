---
allureid: 5de1651f-6e22-4c86-924b-a977ab9eba3b
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Категория и логистика ЯМ

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md) · КП 1, 2

[Автотест](../../../../frontend/tests/integration/yandex-calculator.test.tsx)

## Предусловия

Активны React-сессия и флаг ЯМ. В таблице есть товар A магазина S. Использовать тестовые ответы API v2 за выбранный период.

## Данные

В calculator_values передать logistics_total 146, delivery_customer 50, middle_mile 60, delivery_other 10, transit_cost 20, logistics_returns 6, volume_l 2.5. Категорию, маршрут, оценку и пояснение не передавать.

## Шаги

Включить подробности. Без дополнительных нажатий найти строку категории и весь блок логистики. Попробовать ввести категорию и открыть выбор.

## Ожидаемый результат

Поиск и выбор категории подписаны и отключены. Логистика на один выкуп 146 ₽, части доставки 50, 60 и 10 ₽, транзит 20 ₽, возвраты 6 ₽, объём 2,5 л. У отсутствующих категории, маршрута, оценки и пояснения видны «—». Нет Кошелька Ozon, кластеров FBO и тарифов другой площадки.
