---
allureid: e20b4a11-1255-4a12-bc20-0e3ef5b49f4b
task: codex/feature-toggles
type: automated
---

# BH1 · Неверная сессия, admin PUT (AC1, AC4)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/web/routers/test_feature_toggles.py)

## Предусловия

Backend HTTP integration. Полная цепочка ASGI, middleware, маршруты, identity, cookie и тестовая БД. Для записи на UI-хосте использовать точный UI Origin, если сценарий не меняет эти условия. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

UI-cookie содержит синтаксически допустимый токен, которого нет в БД. Выполнить PUT для `alpha` с точным Origin.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Отправить указанный запрос с подготовленной сессией и проверить требуемые поля ответа и состояние назначения.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

`401` и `no-store`. Прежние назначения сохранены.
