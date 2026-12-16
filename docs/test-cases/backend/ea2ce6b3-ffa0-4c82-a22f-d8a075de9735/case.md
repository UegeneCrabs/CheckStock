---
allureid: ea2ce6b3-ffa0-4c82-a22f-d8a075de9735
task: codex/feature-toggle-redirect
type: automated
---

# BE13 · Назначенный флаг не открывает данные чужого кабинета (КП4)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_economics_redirect.py).

## Предусловия

Флаг назначен A, React-origin настроен. A вошёл в React и имеет доступ к Ozon, но не к кабинету `test-ozon-private`.

## Данные

GET `/api/unit-economics-1c/ozon?store=test-ozon-private&period_days=14` в сессии React A.

## Шаги

1. Отправить запрос к API с чужим кабинетом и штатным контекстом сессии React.
2. Проверить статус и JSON ошибки.

## Ожидаемый результат

Статус `403`, ответ JSON с `detail: "forbidden"`. Данные кабинета и заголовок `Location` отсутствуют.
