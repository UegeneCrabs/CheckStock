---
allureid: 77d886a6-e9b4-474a-bc82-5b6a3b52549f
task: codex/feature-toggle-redirect
type: automated
---

# BA09 · Прокси аналитики требует отдельную активную React-сессию (Р5)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md#предлагаемый-контракт) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md#навигация-react-и-анализатор-ozon)

[Автотест](../../../../tests/web/routers/test_ozon_analytics.py).

## Предусловия

Сессия FastAPI A активна, React-сессии нет. Есть эталонная активная UI-сессия в отдельном клиенте.

## Данные

GET `X/analyzer`. Запись POST `X/analyzer/notes` с допустимым телом и `Origin: U`.

## Шаги

1. Отправить чтение и запись на React Host, используя только legacy cookie. Отдельно повторить с недействительной UI cookie.
2. Активным клиентом перечитать заметки товара.

## Ожидаемый результат

Все эти обращения дают `401` без перенаправления на вход. В заметках товара отсутствует тестовая запись.
