---
allureid: 18103167-f361-49bd-8332-c1f17d77060d
task: codex/feature-toggles
type: automated
---

# BH2 · Origin основного сайта не разрешает запись назначений React (AC4)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/web/routers/test_feature_toggles.py)

## Предусловия

Backend HTTP integration. Полная цепочка ASGI, middleware, маршруты, identity, cookie и тестовая БД. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

ID 1 вошёл на основной сайт. Отправить на канонический API запрос `PUT /api/admin/feature-toggles/alpha` с общей cookie и `Origin` основного сайта.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Отправить запрос, сохранив указанные варианты пути, адреса, cookie и источника, затем сверить HTTP-ответ и назначения.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

`403` и `no-store`, прежние назначения сохранены.
