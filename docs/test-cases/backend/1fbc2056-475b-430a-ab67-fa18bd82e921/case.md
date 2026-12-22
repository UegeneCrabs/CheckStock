---
allureid: 1fbc2056-475b-430a-ab67-fa18bd82e921
task: codex/ozon-new-product-storage-margin
type: automated
---

# К6 · Недопустимый период истории

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/web/routers/test_ozon_storage_api.py#L203)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

Доступ к A подтверждён, у X есть история за 14 дней.

## Шаги

1. Запросить `/history?store=A&article=X&days=8`.
2. Повторить запрос без `days`.

## Ожидаемый результат

Первый ответ HTTP 422 по параметру периода. Второй HTTP 200 с периодом 14 дней и 21 точкой вместе со сравнением. Ошибочный запрос не меняет значения и признаки.
