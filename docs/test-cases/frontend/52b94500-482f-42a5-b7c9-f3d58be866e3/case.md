---
allureid: 52b94500-482f-42a5-b7c9-f3d58be866e3
task: codex/feature-toggle-redirect
type: automated
---

# NAV04 · Меню аналитики открывает рабочие страницы FastAPI (Р1, Р3)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/e2e/react-header-navigation.spec.ts).

## Предусловия

A вошёл на оба домена и назначен на флаг.

## Данные

Префикс `/analytics` (WB) и `/analytics/yandex-market` (ЯМ) с суффиксами `/analyzer`, `/ephemerides`, `/sales-api`. Префикс `/analytics/ozon` с суффиксами `/ephemerides`, `/sales-api`.

## Шаги

1. Раскрыть три ветки меню «Аналитика», сверить все восемь ссылок с конкретным origin и путём.
2. Выбрать «Эфемериды» ветки Ozon.

## Ожидаемый результат

Восемь абсолютных адресов совпадают с картой на `L`. Клик открывает рабочие эфемериды на FastAPI при включённом флаге.
