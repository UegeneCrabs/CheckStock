---
allureid: fcac2912-a01e-4d20-b33e-d7d19b7e90c2
task: codex/feature-toggles
type: automated
---

# BH2 · Адрес чтения React API закрыт на поддомене (AC4)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/web/routers/test_feature_toggles.py)

## Предусловия

Backend HTTP integration. Полная цепочка ASGI, middleware, маршруты, identity, cookie и тестовая БД. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

Направить запрос к списку флагов через `/static/checkstock-ui` на поддомен React. Тест передаёт действующую общую cookie ID 1.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Отправить запрос, сохранив указанные варианты пути, адреса, cookie и источника, затем сверить HTTP-ответ и назначения.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

`404` и `no-store`, административные данные отсутствуют.
