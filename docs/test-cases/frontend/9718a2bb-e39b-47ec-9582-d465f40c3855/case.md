---
allureid: 9718a2bb-e39b-47ec-9582-d465f40c3855
task: codex/feature-toggle-redirect
type: automated
---

# NAV11 · Ссылка на FastAPI без его сессии открывает штатный вход (Р2)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/react-header-navigation.spec.ts).

## Предусловия

A открыл React с действующей общей сессией.

## Данные

`U/stock` → «Расписание поставок».

## Шаги

1. Отозвать общую сессию через `L/logout`, сохранив открытый экран React.
2. Нажать ссылку в React, завершить вход на `L` под A и проверить итоговый адрес.

## Ожидаемый результат

FastAPI сначала открывает `L/login`, после успешного входа — штатный `L/stock`.
