---
allureid: d17acbce-f29b-4469-b523-1c5d16031748
task: codex/feature-toggles
type: automated
---

# BH1 · Запись для ID 1 (AC1, AC2)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/web/routers/test_feature_toggles.py)

## Предусловия

Backend HTTP integration. Полная цепочка ASGI, middleware, маршруты, identity, cookie и тестовая БД. Для записи на UI-хосте использовать точный UI Origin, если сценарий не меняет эти условия. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

Активный ID 1 сохраняет `alpha=[2]` с UI-cookie и точным Origin.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Отправить указанный запрос с подготовленной сессией и проверить требуемые поля ответа и состояние назначения.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

`200`, определение `alpha` и `enabled_user_ids:[2]`, список зафиксирован.
