---
allureid: f309e126-c3a1-4fbf-8609-f3781951711d
task: codex/feature-toggle-redirect
type: automated
---

# BE11 · Юнит-экономика «Яндекс Маркет» остаётся на основном сайте (КП4)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_economics_redirect.py).

## Предусловия

Флаг назначен A. У A есть сессия и права на просмотр юнит-экономики «Яндекс Маркет». React-origin настроен.

## Данные

GET `/sales/unit-economics-1c/yandex-market` с cookie A.

## Шаги

1. Запросить страницу маркетплейса, отключив переходы по редиректам.
2. Проверить статус, тип ответа и признаки нужной страницы.

## Ожидаемый результат

Статус `200`, `Content-Type: text/html`, HTML юнит-экономики «Яндекс Маркет», заголовка `Location` нет.
