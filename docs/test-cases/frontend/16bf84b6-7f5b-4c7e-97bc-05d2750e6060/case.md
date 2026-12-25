---
allureid: 16bf84b6-7f5b-4c7e-97bc-05d2750e6060
task: codex/feature-toggle-redirect
type: automated
---

# FE05 · После возврата без сессии FastAPI ведёт на штатную стартовую (КП2, КП3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../frontend/tests/e2e/ozon-economics-redirect.spec.ts).

## Предусловия

B вошёл в React с общей сессией, флаг B выключен. Для B известна штатная стартовая страница FastAPI.

## Данные

Прямой URL React `P`.

## Шаги

1. Открыть ссылку в React, отозвать общую сессию перед выполнением перехода на FastAPI и дождаться формы входа FastAPI.
2. Войти на FastAPI как B.
3. Проверить итоговый домен, маршрут и отображаемую страницу.

## Ожидаемый результат

До входа FastAPI показывает `/login`. После входа открыт штатный стартовый маршрут B на основном сайте.
