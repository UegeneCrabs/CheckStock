---
allureid: ac689ed8-485a-40ad-814e-d9ffa3775db5
task: codex/feature-toggle-redirect
type: automated
---

# BE05 · Параметр ui=legacy выбирает шаблон при включённом флаге (КП2)

[План](../../../tasks/codex/feature-toggle-redirect/plan.md) · [Краткие сценарии и тестовые данные](../../../tasks/codex/feature-toggle-redirect/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_economics_redirect.py).

## Предусловия

A вошёл на основном сайте, флаг назначен A, React-origin настроен.

## Данные

GET `P?Q&ui=legacy` от A.

## Шаги

1. Отправить запрос с параметром `ui=legacy` без автоматического перехода.
2. Проверить статус, тип представления и отсутствие `Location`.

## Ожидаемый результат

Получен `200` с `Content-Type: text/html` и шаблоном «Юнит-экономика Ozon» на основном сайте.
