---
allureid: 5cd213f2-dc41-404b-9639-b5c1ad204b3a
task: codex/feature-toggles
type: automated
---

# BH1 · Сессия обычного пользователя (AC1, AC2)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/web/routers/test_feature_toggles.py)

## Предусловия

Backend HTTP integration. Полная цепочка ASGI, middleware, маршруты, identity, cookie и тестовая БД. Для записи на UI-хосте использовать точный UI Origin, если сценарий не меняет эти условия. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

A входит через React API, получает `GET` персональных флагов с UI-cookie, `alpha` назначен A.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Отправить указанный запрос с подготовленной сессией и проверить требуемые поля ответа и состояние назначения.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

`200`, `alpha: true`, личность берётся из сессии.
