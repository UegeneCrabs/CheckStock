---
allureid: 751716cf-b96a-4df2-a91a-fe8585ec944d
task: codex/feature-toggle-redirect
type: automated
---

# BA06 · Соседние маршруты аналитики и отчётов не используют редирект анализатора (Р3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../tests/web/routers/test_ozon_analytics.py).

## Предусловия

A назначен. React-origin настроен и legacy-сессия действительна.

## Данные

`/analytics/ozon/ephemerides`, `/analytics/ozon/ephemerides/comments`, `/analytics/ozon/sales-api` и `/sales/unit-economics-1c/ozon/reports/{unit-profit,target-price}`.

## Шаги

1. Запросить HTML каждого адреса без следования редиректам.
2. Проверить статус и отличимый признак страницы.

## Ожидаемый результат

Каждый адрес возвращает `200` и собственную страницу FastAPI, `Location` на React отсутствует.
