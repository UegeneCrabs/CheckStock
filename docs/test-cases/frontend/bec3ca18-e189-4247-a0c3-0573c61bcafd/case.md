---
allureid: bec3ca18-e189-4247-a0c3-0573c61bcafd
task: codex/feature-toggle-redirect
type: automated
---

# AE06 · Из меню React при сбое чтения флага доступен FastAPI-анализатор (Р3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/ozon-analyzer-redirect.spec.ts).

## Предусловия

A вошёл на оба домена, FastAPI видит назначение и настроенный React-origin. Личное чтение флагов на `U` возвращает `500`.

## Данные

«Аналитика» → «Ozon» → «Анализатор».

## Шаги

1. Открыть пункт меню и проверить итоговый адрес и содержимое.
2. После загрузки обновить страницу.

## Ожидаемый результат

Виден анализатор на `L` + `S?ui=legacy`. Назначение на FastAPI не возвращает браузер на React.
