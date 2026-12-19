---
allureid: 590ece98-2cb6-4857-8e9e-a76009b777c5
task: codex/feature-toggle-redirect
type: automated
---

# BE09 · Отчёт Ozon «Целевая цена» остаётся на основном сайте (КП4)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_economics_redirect.py).

## Предусловия

Флаг назначен A. У A есть сессия и права на просмотр соответствующего отчёта Ozon. React-origin настроен.

## Данные

GET `/sales/unit-economics-1c/ozon/reports/target-price` с cookie A.

## Шаги

1. Запросить страницу отчёта, отключив переходы по редиректам.
2. Проверить статус, тип ответа и признаки нужной страницы.

## Ожидаемый результат

Статус `200`, `Content-Type: text/html`, HTML отчёта Ozon «Целевая цена», заголовка `Location` нет.
