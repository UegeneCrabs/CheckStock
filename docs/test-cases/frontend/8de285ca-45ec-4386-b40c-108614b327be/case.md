---
allureid: 8de285ca-45ec-4386-b40c-108614b327be
task: codex/feature-toggle-redirect
type: automated
---

# FI04 · Маршрут отчёта Ozon в React сохраняет своё представление (КП4)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../frontend/tests/integration/ozon-economics-redirect.test.tsx).

## Предусловия

B вошёл в React, флаг B выключен. На базовой ветке этот маршрут выводит заглушку отчёта.

## Данные

React `/sales/unit-economics-1c/ozon/reports/unit-profit`.

## Шаги

1. Открыть прямой адрес отчёта и дождаться подтверждения сессии и результата чтения флагов.
2. Проверить адрес и содержимое маршрута.

## Ожидаемый результат

Адрес остаётся `/sales/unit-economics-1c/ozon/reports/unit-profit` на React. Видны заголовок «Ozon · Юниточная прибыль» и штатная заглушка отчёта.
