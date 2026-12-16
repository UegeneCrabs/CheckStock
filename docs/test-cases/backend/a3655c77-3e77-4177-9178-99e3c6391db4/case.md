---
allureid: a3655c77-3e77-4177-9178-99e3c6391db4
task: codex/feature-toggles
type: automated
---

# BH3 · Лишнее поле (AC4)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/web/routers/test_feature_toggles.py)

## Предусловия

Backend HTTP integration. Полная цепочка ASGI, middleware, маршруты, identity, cookie и тестовая БД. Для записи на UI-хосте использовать точный UI Origin, если сценарий не меняет эти условия. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

ID 1 вызывает admin PUT для `alpha` с телом `{"enabled_user_ids":[2],"user_id":3}`.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Вызвать указанный маршрут, проверить статус и тело. Для ошибок записи повторно прочитать назначения.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

`422` и `private, no-store`, прежние назначения сохранены.
