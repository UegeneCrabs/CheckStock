---
allureid: 77d886a6-e9b4-474a-bc82-5b6a3b52549f
task: codex/feature-toggle-redirect
type: automated
---

# BA09 · Прокси аналитики требует действующую общую сессию (Р5)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../tests/web/routers/test_ozon_analytics.py).

## Предусловия

Сессия A активна. Подготовлены запросы с отсутствующей cookie, недействительной `paketa_session` и токеном A в прежней `__Host-paketa_ui_session`.

## Данные

GET `X/analyzer`. Запись POST `X/analyzer/notes` с допустимым телом и `Origin: U`.

## Шаги

1. Отправить чтение и запись на канонический API с каждым из трёх вариантов cookie.
2. Активным клиентом перечитать заметки товара.

## Ожидаемый результат

Все эти обращения дают `401` без перенаправления на вход. В заметках товара отсутствует тестовая запись.
