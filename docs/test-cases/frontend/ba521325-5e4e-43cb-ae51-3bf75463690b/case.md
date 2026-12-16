---
allureid: ba521325-5e4e-43cb-ae51-3bf75463690b
task: codex/feature-toggle-redirect
type: automated
---

# NAV12 · Прямой адрес прочей React-заглушки остаётся доступен (Р1)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/react-header-navigation.spec.ts).

## Предусловия

A вошёл в React и назначен на флаг.

## Данные

Прямой ввод `U/stock/total`, в отличие от пункта меню «Остатки Тотал».

## Шаги

1. Открыть адрес напрямую и обновить вкладку.
2. Из отдельной исходной React-вкладки открыть этот же раздел через шапку.

## Ожидаемый результат

Прямой адрес остаётся на `U` и показывает текущую заглушку, ссылка в шапке открывает `L/stock/total`.
