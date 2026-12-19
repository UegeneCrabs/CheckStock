---
allureid: c575bf47-b359-4e0b-94d7-40836406187d
task: codex/feature-toggle-redirect
type: automated
---

# BE08 · Отчёт Ozon «Юниточная прибыль» остаётся на основном сайте (КП4)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_economics_redirect.py).

## Предусловия

Флаг назначен A. У A есть сессия и права на просмотр соответствующего отчёта Ozon. React-origin настроен.

## Данные

GET `/sales/unit-economics-1c/ozon/reports/unit-profit` с cookie A.

## Шаги

1. Запросить страницу отчёта, отключив переходы по редиректам.
2. Проверить статус, тип ответа и признаки нужной страницы.

## Ожидаемый результат

Статус `200`, `Content-Type: text/html`, HTML отчёта Ozon «Юниточная прибыль», заголовка `Location` нет.
