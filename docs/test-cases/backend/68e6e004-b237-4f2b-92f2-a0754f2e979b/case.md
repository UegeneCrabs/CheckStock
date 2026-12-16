---
allureid: 68e6e004-b237-4f2b-92f2-a0754f2e979b
task: codex/feature-toggles
type: automated
---

# BH1 · Список для другого ID (AC1)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/web/routers/test_feature_toggles.py)

## Предусловия

Backend HTTP integration. Полная цепочка ASGI, middleware, маршруты, identity, cookie и тестовая БД. Для записи на UI-хосте использовать точный UI Origin, если сценарий не меняет эти условия. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

Активный A вызывает admin GET с действующей UI-cookie.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Отправить указанный запрос с подготовленной сессией и проверить требуемые поля ответа и состояние назначения.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

`403`, административные данные отсутствуют.
