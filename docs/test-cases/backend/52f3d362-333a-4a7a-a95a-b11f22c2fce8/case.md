---
allureid: 52f3d362-333a-4a7a-a95a-b11f22c2fce8
task: codex/feature-toggle-redirect
type: automated
---

# BA17 · Конфликт коэффициентов сохраняет последнюю записанную версию (Р5)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../tests/web/routers/test_ozon_analytics.py).

## Предусловия

После чтения revision R другим клиентом сохранена новая версия коэффициентов.

## Данные

PUT `X/settings/test-ozon` со старой revision R и отличимым набором из 24 допустимых значений.

## Шаги

1. Выполнить запрос с `Origin: U`, затем перечитать настройки.

## Ожидаемый результат

`409 conflict`. Ответ последующего GET содержит победившие значения и revision.
