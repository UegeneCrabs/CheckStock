---
allureid: 99a64aa5-30e1-4aaf-b7e8-b062dc54d512
task: codex/feature-toggles
type: automated
---

# BH2 · Прежняя React-cookie не авторизует сохранение (AC4)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/web/routers/test_feature_toggles.py)

## Предусловия

Backend HTTP integration. Полная цепочка ASGI, middleware, маршруты, identity, cookie и тестовая БД. Запрос отправляется на канонический API с точным `Origin` React. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

Запрос `PUT /api/admin/feature-toggles/alpha` передаёт токен ID 1 только в прежней `__Host-paketa_ui_session`.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Отправить запрос, сохранив указанные варианты пути, адреса, cookie и источника, затем сверить HTTP-ответ и назначения.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

`401` и `no-store`, прежние назначения сохранены.
