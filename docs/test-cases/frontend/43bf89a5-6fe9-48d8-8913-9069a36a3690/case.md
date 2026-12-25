---
allureid: 43bf89a5-6fe9-48d8-8913-9069a36a3690
task: codex/feature-toggle-redirect
type: automated
---

# FE02 · Прямая ссылка FastAPI сохраняется при переходе в React (КП1, КП3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../frontend/tests/e2e/ozon-economics-redirect.spec.ts).

## Предусловия

A вошёл только на основном сайте. Флаг назначен A, React-origin настроен.

## Данные

Прямая ссылка FastAPI `P?Q#details`.

## Шаги

1. Открыть прямую ссылку на основном сайте.
2. Сравнить итоговый адрес со ссылкой и проверить страницу.

## Ожидаемый результат

После перехода отображается экран Ozon на React `P?Q#details` с общей сессией A, параметрами и фрагментом первоначальной ссылки.
