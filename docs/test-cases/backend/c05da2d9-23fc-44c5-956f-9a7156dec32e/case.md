---
allureid: c05da2d9-23fc-44c5-956f-9a7156dec32e
task: codex/feature-toggles
type: automated
---

# BH3 · Невалидный ключ (AC4)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/web/routers/test_feature_toggles.py)

## Предусловия

Backend HTTP integration. Полная цепочка ASGI, middleware, маршруты, identity, cookie и тестовая БД. Для записи на UI-хосте использовать точный UI Origin, если сценарий не меняет эти условия. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

Вызвать admin PUT для `UPPER` с валидным списком.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Вызвать указанный маршрут, проверить статус и тело. Для ошибок записи повторно прочитать назначения.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

`422` и `private, no-store`, прежние назначения сохранены.
