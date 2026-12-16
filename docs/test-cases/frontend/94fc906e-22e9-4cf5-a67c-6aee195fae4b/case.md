---
allureid: 94fc906e-22e9-4cf5-a67c-6aee195fae4b
task: codex/feature-toggle-redirect
type: automated
---

# NAV07 · Обычная ссылка поддерживает клавиатуру, новую вкладку и историю (Р1)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/react-header-navigation.spec.ts).

## Предусловия

A вошёл на оба домена. Исходная вкладка на `U/stock`.

## Данные

Пункт «Расписание поставок» (`L/supply-schedule`).

## Шаги

1. Дойти до ссылки клавишей Tab и открыть Enter.
2. Нажать «Назад» и «Вперёд».
3. Вернуться на React и открыть ту же ссылку через Ctrl+клик или штатное действие браузера «Открыть в новой вкладке».

## Ожидаемый результат

Enter загружает документ FastAPI. «Назад» восстанавливает React, «Вперёд» — FastAPI. Новая вкладка содержит целевой документ. Исходная остаётся на React.
