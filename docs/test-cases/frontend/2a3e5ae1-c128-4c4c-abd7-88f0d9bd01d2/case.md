---
allureid: 2a3e5ae1-c128-4c4c-abd7-88f0d9bd01d2
task: codex/feature-toggle-redirect
type: automated
---

# AE04 · При разных аккаунтах анализатор возвращается на FastAPI без цикла (Р3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/ozon-analyzer-redirect.spec.ts).

## Предусловия

На FastAPI вошёл назначенный A, на React — неназначенный B. Сессии раздельные.

## Данные

Прямая ссылка `L` + `S?tag=a&tag=b#details`.

## Шаги

1. Открыть ссылку и записать последовательность переходов между origin.
2. После открытия анализатора обновить страницу.

## Ожидаемый результат

После `L` → `U` запрос заканчивается на `L` + `S` с обоими `tag`, `ui=legacy` и `#details`. Обновление показывает тот же FastAPI-анализатор.
