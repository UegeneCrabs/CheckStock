---
allureid: 8e07859b-5063-45f9-8699-db71bcbd0a42
task: codex/feature-toggles
type: automated
---

# BH3 · Невалидная кодировка тела записи (AC4)

[План](../../../tasks/codex/feature-toggles/plan.md) · [Краткие сценарии](../../../tasks/codex/feature-toggles/test-cases.md) · [Автотест](../../../../tests/web/routers/test_feature_toggles.py)

## Предусловия

У администратора есть активная UI-сессия. Флаг `alpha` назначен пользователю с ID 2.

## Данные

Тело `application/json` с недопустимым байтом UTF‑8 в строке, действующая cookie и штатный `Origin`.

## Шаги

1. Отправить тело на `PUT /api/admin/feature-toggles/alpha`.
2. Проверить статус, тип ответа, заголовок кеширования и назначения.

## Ожидаемый результат

Ответ JSON со статусом `422` и `Cache-Control: private, no-store`. Флаг по-прежнему назначен пользователю с ID 2.
