---
allureid: 2a3e5ae1-c128-4c4c-abd7-88f0d9bd01d2
task: codex/feature-toggle-redirect
type: automated
---

# AE04 · После смены аккаунта анализатор возвращается на FastAPI без цикла (Р3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/ozon-analyzer-redirect.spec.ts).

## Предусловия

Назначенный A вошёл на FastAPI. В том же браузере завершить сессию A и войти в React как B без назначения.

## Данные

Прямая ссылка `U` + `S?tag=a&tag=b#details`.

## Шаги

1. Открыть ссылку и записать последовательность переходов между origin.
2. После открытия анализатора обновить страницу.

## Ожидаемый результат

После открытия `U` происходит один переход на `L` + `S` с обоими `tag`, `ui=legacy` и `#details`. Обновление показывает тот же FastAPI-анализатор.
