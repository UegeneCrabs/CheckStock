---
allureid: 6c450a5f-08d7-4c84-acf7-644278ba7119
task: codex/feature-toggle-redirect
type: automated
---

# AE02 · Из меню React пользователь без назначения открывает FastAPI (Р3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/ozon-analyzer-redirect.spec.ts).

## Предусловия

B вошёл на оба домена, флаг `false`. Исходная страница `U/stock`.

## Данные

«Аналитика» → «Ozon» → «Анализатор».

## Шаги

1. Нажать ссылку.
2. Проверить загрузку рабочего шаблона и нажать «Назад», затем повторить переход.

## Ожидаемый результат

Открывается `L` + `S?ui=legacy` с анализатором FastAPI. Одно «Назад» возвращает на `U/stock`, повторный переход снова приводит на FastAPI.
