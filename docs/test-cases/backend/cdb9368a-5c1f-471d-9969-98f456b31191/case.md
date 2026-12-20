---
allureid: cdb9368a-5c1f-471d-9969-98f456b31191
task: codex/yandex-unit-economics-toggle
type: automated
---

# B01 · Новый флаг доступен в каталоге и выключен без назначения (AC1)

[План и критерии](../../../tasks/codex/yandex-unit-economics-toggle/plan.md#ожидаемое-поведение-и-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md)

[Автотест](../../../../tests/web/routers/test_yandex_economics_redirect.py).

## Предусловия

Использовать [общие тестовые данные](../../../tasks/codex/yandex-unit-economics-toggle/test-cases.md#тестовые-данные). Использовать настоящий реестр и чистое хранилище назначений. Каталог запрашивает администратор с ID 1.

## Данные

Пустые назначения ЯМ, действующие React-сессии администратора и B.

## Шаги

1. Через React-прокси запросить `GET /api/admin/feature-toggles` от имени администратора.
2. Отдельно запросить `GET /api/ui/feature-toggles` от имени администратора и B.

## Ожидаемый результат

Каталог возвращает `200` и одну запись с `key` равным `redirect_yandex_economics_to_react`, `name` равным «Юнит-экономика Яндекс Маркета в React» и `enabled_user_ids: []`. Каждый персональный ответ возвращает `200` и элемент `{ "key": "redirect_yandex_economics_to_react", "enabled": false }`.
