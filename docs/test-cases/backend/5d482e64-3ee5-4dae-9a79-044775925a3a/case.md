---
allureid: 5d482e64-3ee5-4dae-9a79-044775925a3a
task: codex/feature-toggle-redirect
type: automated
---

# BE10 · Юнит-экономика «Wildberries» остаётся на основном сайте (КП4)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_economics_redirect.py).

## Предусловия

Флаг назначен A. У A есть сессия и права на просмотр юнит-экономики «Wildberries». React-origin настроен.

## Данные

GET `/sales/unit-economics-1c` с cookie A.

## Шаги

1. Запросить страницу маркетплейса, отключив переходы по редиректам.
2. Проверить статус, тип ответа и признаки нужной страницы.

## Ожидаемый результат

Статус `200`, `Content-Type: text/html`, HTML юнит-экономики «Wildberries», заголовка `Location` нет.
