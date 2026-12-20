---
allureid: 59729cd0-302d-4d21-a15d-988591cc1012
task: codex/feature-toggle-redirect
type: automated
---

# BE06 · Режим data=1 возвращает JSON при включённом флаге (КП1, КП4)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_economics_redirect.py).

## Предусловия

A имеет доступ к тестовому кабинету Ozon и товарам. Флаг назначен A, React-origin настроен.

## Данные

GET `P?data=1&store=test-ozon&period_days=14`.

## Шаги

1. Подготовить отчёт со строкой тестового товара, доступного A.
2. Запросить `?data=1` без перехода по редиректам и разобрать JSON.

## Ожидаемый результат

Статус `200`, `Content-Type: application/json`, JSON по `OzonProducts` со строкой тестового товара в `products`, заголовка `Location` нет.
