---
allureid: 25a76177-bd0f-43fd-aeaa-c6ed1122a11a
task: codex/feature-toggles
type: automated
---

# BH1 · Нет cookie, личный GET (AC1, AC4)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/web/routers/test_feature_toggles.py)

## Предусловия

Backend HTTP integration. Полная цепочка ASGI, middleware, маршруты, identity, cookie и тестовая БД. Для записи на UI-хосте использовать точный UI Origin, если сценарий не меняет эти условия. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

UI-cookie отсутствует. Выполнить GET персональных флагов.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Отправить указанный запрос с подготовленной сессией и проверить требуемые поля ответа и состояние назначения.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

`401` и `no-store`. Персональные значения отсутствуют.
