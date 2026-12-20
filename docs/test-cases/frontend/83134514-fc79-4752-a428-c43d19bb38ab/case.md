---
allureid: 83134514-fc79-4752-a428-c43d19bb38ab
task: codex/yandex-unit-economics-toggle
type: automated
---

# V06 · Точный маршрут React не затрагивает соседний отчёт ЯМ (AC5)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../frontend/tests/integration/yandex-economics-redirect.test.tsx).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Взять представление отчёта из базы реализации. В текущей ревизии для этого адреса зарегистрирован раздел «ЯМ · Юниточная прибыль».

## Данные

Сессия B подтверждена, флаг `false`. Прямой `React + P/reports/unit-profit`.

## Шаги

1. Открыть на React `P/reports/unit-profit` с подтверждённой сессией B.
2. Дождаться чтения флагов и загрузки штатного представления маршрута.
3. Сверить URL и название раздела.

## Ожидаемый результат

React остаётся на точном URL отчёта и показывает штатный раздел. На FastAPI и на страницу юнит-экономики ЯМ навигации нет.
