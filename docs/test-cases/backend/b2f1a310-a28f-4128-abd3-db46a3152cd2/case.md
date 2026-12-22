---
allureid: b2f1a310-a28f-4128-abd3-db46a3152cd2
task: codex/ozon-new-product-storage-margin
type: automated
---

# К7, К6 · Неизвестный артикул

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/web/routers/test_ozon_storage_api.py#L184)

## Предусловия

У пользователя с preview экономики есть доступ к магазинам A и B. Сессия активна.

## Входные данные

Активный X есть только в A. Пользователю доступен также B, в нём есть другие товары с отчётами.

## Шаги

1. Прочитать `/history?store=A&article=X&days=7` и проверить успех.
2. С теми же правами запросить `/history?store=B&article=X&days=7`.

## Ожидаемый результат

HTTP 404 для B, без точек X и без данных A. Снимки не создаются.
