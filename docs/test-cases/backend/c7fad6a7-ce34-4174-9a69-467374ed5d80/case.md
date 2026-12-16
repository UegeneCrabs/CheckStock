---
allureid: c7fad6a7-ce34-4174-9a69-467374ed5d80
task: codex/feature-toggle-redirect
type: automated
---

# BA11 · Прокси оставляет соседнюю аналитику и посторонние операции закрытыми (Р3, Р5)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../tests/web/routers/test_ozon_analytics.py).

## Предусловия

A имеет активную UI-сессию. Для записей указан `Origin: U`. Для прямого доступа активна legacy-сессия.

## Данные

GET `X/{ephemerides,ephemerides/comments,ephemerides/comments/revisions,sales-api,analyzer/extra}`, PUT `X/ephemerides/comments`, DELETE `X/analyzer/notes/{id}`. Прокси-анализатор также с Host FastAPI.

## Шаги

1. Проверить отказ на прокси и отсутствие изменений у действительной заметки.
2. Запросить прямые GET `/api/analytics/ozon/ephemerides` и `/api/analytics/ozon/sales-api` на `L`.

## Ожидаемый результат

Закрытые пути и обращение к прокси с legacy Host дают `404` без раскрытия данных. Неподдерживаемый метод даёт `4xx`. Заметка и недельный комментарий сохранены. Прямой JSON соседних отчётов продолжает отвечать штатно.
