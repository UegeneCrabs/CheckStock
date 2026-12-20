---
allureid: cece7cc8-566c-4deb-9979-c46090992da2
task: codex/feature-toggle-redirect
type: automated
---

# NAV05 · Флаг Ozon не переключает отчёты, вкладку WB и юнит-экономику ЯМ (Р1, Р3, Р4)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/react-header-navigation.spec.ts).

## Предусловия

A вошёл на оба домена. Назначен только флаг Ozon.

## Данные

Основа `E=/sales/unit-economics-1c`. Остальные вкладки `E`, `E/yandex-market`. Пути отчётов — `E/reports/{unit-profit,target-price,standard-costs,spp,rating}`, `E/yandex-market/reports/{unit-profit,target-price,spp}`, `E/ozon/reports/{unit-profit,target-price}`.

## Шаги

1. Раскрыть меню «Юнит-экономика 1С» и проверить `href` вкладки WB.
2. Открыть «Яндекс Маркет» и проверить адрес после проверки флага ЯМ. Вернуться на исходную страницу.
3. Раскрыть меню «Отчёты», сверить точные `href` десяти отчётов и перейти в отчёт Ozon о юниточной прибыли.

## Ожидаемый результат

Ссылки на вкладку WB и отчёты используют `L`. Юнит-экономика ЯМ открывается на `L + E/yandex-market?ui=legacy`. Отчёт Ozon открывается на FastAPI, хотя A назначен на флаг Ozon.
