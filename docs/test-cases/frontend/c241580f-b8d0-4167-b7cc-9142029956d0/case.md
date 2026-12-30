---
allureid: c241580f-b8d0-4167-b7cc-9142029956d0
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Пустой адресный ответ

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md) · КП 6

[Автотест](../../../../frontend/tests/integration/yandex-calculator.test.tsx)

## Предусловия

Активны React-сессия и флаг ЯМ. В таблице есть товар A магазина S. Использовать тестовые ответы API v2 за выбранный период.

## Данные

В таблице A и B. Для A вернуть пустой массив с текущим периодом.

## Шаги

Открыть A, дождаться ответа, осмотреть тело и закрыть карточку.

## Ожидаемый результат

Видно оповещение «Товар не найден.». Нет кнопки «Повторить», калькулятора и истории другого товара. Таблица доступна.
