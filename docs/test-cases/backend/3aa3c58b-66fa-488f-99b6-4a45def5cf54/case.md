---
allureid: 3aa3c58b-66fa-488f-99b6-4a45def5cf54
task: codex/feature-toggles
type: automated
---

# BH3 · Чужой ID в query (AC4)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/web/routers/test_feature_toggles.py)

## Предусловия

Backend HTTP integration. Полная цепочка ASGI, middleware, маршруты, identity, cookie и тестовая БД. Для записи на UI-хосте использовать точный UI Origin, если сценарий не меняет эти условия. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

У A включён `alpha`, B без назначения. Из сессии B вызвать GET с `?user_id=2`.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Вызвать указанный маршрут, проверить статус и тело. Для ошибок записи повторно прочитать назначения.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

`200`, только `{"toggles":[{"key":"alpha","enabled":false}]}`, если зарегистрирован только `alpha`.
