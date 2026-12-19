---
allureid: 124831d9-37a5-40e3-8d4d-8dc3ae74ac93
task: codex/feature-toggle-redirect
type: automated
---

# NAV06 · Меню API, админка, интеграции и профиль используют FastAPI (Р1)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../frontend/tests/integration/react-header-navigation.test.tsx).

## Предусловия

Администратор ID 1 вошёл на обоих доменах. `L` переопределён на адрес стенда.

## Данные

`/ai-agents/{keys,catalog,instructions,gpt,claude,gpt-mcp}`, `/admin`, `/admin/integrations`, `/profile`.

## Шаги

1. Отобразить шапку с профилем администратора и настроенным origin.
2. Раскрыть «API и интеграции» и сопоставить девять пользовательских ссылок с ожидаемыми адресами.

## Ожидаемый результат

Все девять элементов доступны как ссылки. Их абсолютные `href` начинаются с настроенного `L` и содержат пути из карты.
