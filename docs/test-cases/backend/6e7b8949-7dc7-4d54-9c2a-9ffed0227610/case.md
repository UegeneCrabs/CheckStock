---
allureid: 6e7b8949-7dc7-4d54-9c2a-9ffed0227610
task: codex/feature-toggle-redirect
type: automated
---

# BA18 · Невалидный набор коэффициентов не меняет прогноз (Р5)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../tests/web/routers/test_ozon_analytics.py).

## Предусловия

A активен в React. Исходные значения и revision установлены.

## Данные

Тело PUT `X/settings/test-ozon` содержит 24 элемента, но час 12 повторяется, час 13 отсутствует.

## Шаги

1. Выполнить PUT с корректным `Origin: U`.
2. Перечитать настройки.

## Ожидаемый результат

`422` с ошибкой валидации. Значения и revision остались прежними.
