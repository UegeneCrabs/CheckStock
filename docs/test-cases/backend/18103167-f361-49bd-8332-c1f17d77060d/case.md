---
allureid: 18103167-f361-49bd-8332-c1f17d77060d
task: codex/feature-toggles
type: automated
---

# BH2 · Адрес сохранения недоступен на основном сайте (AC4)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/web/routers/test_feature_toggles.py)

## Предусловия

Backend HTTP integration. Полная цепочка ASGI, middleware, маршруты, identity, cookie и тестовая БД. Для записи на UI-хосте использовать точный UI Origin, если сценарий не меняет эти условия. Флаги и пользователи соответствуют [соглашению о тестовых данных](../../../tasks/codex/feature-toggles/test-cases.md).

## Данные

ID 1 вошёл на основной сайт. Отправить на адрес этого сайта запрос `PUT /api/admin/feature-toggles/alpha` с действующей cookie основного сайта.

## Шаги

1. Подготовить описанные данные и исходное состояние.
2. Отправить запрос, сохранив указанные варианты пути, адреса, cookie и источника, затем сверить HTTP-ответ и назначения.
3. Сравнить наблюдаемый результат с ожиданием.

## Ожидаемый результат

`404` и `no-store`, прежние назначения сохранены.
