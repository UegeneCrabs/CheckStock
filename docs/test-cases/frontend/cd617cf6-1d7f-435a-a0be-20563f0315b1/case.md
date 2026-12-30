---
allureid: cd617cf6-1d7f-435a-a0be-20563f0315b1
task: codex/yandex-unit-economics-calculator-layout
type: automated
---

# Загрузка с изменением ширины

[План](../../../tasks/codex/yandex-unit-economics-calculator-layout/plan.md) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-calculator-layout/test-cases.md) · КП 6

[Автотест](../../../../frontend/tests/e2e/yandex-economics-layout.spec.ts)

## Предусловия

Активны React-сессия и флаг ЯМ. В таблице есть товар A магазина S. Использовать тестовые ответы API v2 за выбранный период.

## Данные

Окно 1440 px. Удерживать адресный ответ A с историей за один день.

## Шаги

Открыть A, проверить фокус и состояние, расширить до 700 px, завершить ответ.

## Ожидаемый результат

Изначально фокус на «Закрыть», статус «Загружаем данные товара…», нет ложных итогов. После единственного чтения видны расчёт A и история, ширина осталась 700 px.
