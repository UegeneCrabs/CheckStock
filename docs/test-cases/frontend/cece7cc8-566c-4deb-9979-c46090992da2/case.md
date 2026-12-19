---
allureid: cece7cc8-566c-4deb-9979-c46090992da2
task: codex/feature-toggle-redirect
type: automated
---

# NAV05 · Ссылки на отчёты и юнит-экономику WB и ЯМ идут на FastAPI (Р1, Р3, Р4)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/react-header-navigation.spec.ts).

## Предусловия

A вошёл на оба домена и назначен на флаг.

## Данные

Основа `E=/sales/unit-economics-1c`. Остальные вкладки `E`, `E/yandex-market`. Пути отчётов — `E/reports/{unit-profit,target-price,standard-costs,spp,rating}`, `E/yandex-market/reports/{unit-profit,target-price,spp}`, `E/ozon/reports/{unit-profit,target-price}`.

## Шаги

1. Раскрыть меню «Отчёты» и «Юнит-экономика 1С».
2. Сверить точные `href` двух вкладок и десяти отчётов.
3. Перейти в отчёт Ozon о юниточной прибыли.

## Ожидаемый результат

Все проверяемые пути используют `L`. Отчёт Ozon открывается на FastAPI и отображает отчёт, хотя A назначен на флаг.
