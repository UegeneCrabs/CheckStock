---
allureid: ed0d7141-751c-4c8e-8a4e-8fcbd584a085
task: codex/feature-toggle-redirect
type: automated
---

# NAV08 · Пункт «Фичи» остаётся рабочей страницей React для администратора (Р2)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/react-header-navigation.spec.ts).

## Предусловия

Администратор ID 1 вошёл в React. Есть отдельный браузерный контекст с React-сессией B.

## Данные

`/admin/feature-toggles`, флаг `redirect_ozon_economics_to_react`.

## Шаги

1. Найти пункт «Фичи» в шапке администратора и открыть.
2. Проверить адрес, список флагов и наличие действующего ключа.
3. Открыть шапку B.

## Ожидаемый результат

Администратор переходит на `U/admin/feature-toggles` и видит форму управления текущим флагом. В шапке B пункта нет.
