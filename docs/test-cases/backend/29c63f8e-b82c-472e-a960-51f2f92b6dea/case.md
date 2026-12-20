---
allureid: 29c63f8e-b82c-472e-a960-51f2f92b6dea
task: codex/type-policy-check
type: automated
---

# Проекция отправления Ozon и поля частичных отмен

[План, дополнительные критерии 2–3](../../../tasks/codex/type-policy-check/plan.md#дополнительные-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md) · [Сбор диагностического архива](../../../../scripts/diagnostics/capture_ozon_buyout.py)

Автотест [tests/test_ozon_buyout_diagnostics.py · test_project_orders](../../../../tests/test_ozon_buyout_diagnostics.py).

## Предусловия

Локальные данные `OzonPosting`, без вызова Ozon. Дата обработки 15.12.2026 10:00 +03:00 попадает в интервал [14.12, 16.12).

## Входные данные

Два отправления с разными непустыми `posting_number` и статусом `cancelled`. Первое отправление: в `products` товар SKU 7, `offer_id="ABC"`, количество 1. В обратном порядке перечислены `canceled_quantity:1`, `quantity_cancelled:true` и `cancelled_quantity:null`. В `items` другой артикул без полей частичной отмены. У первого отправления `cancellation.cancelled_after_ship=true` и задана валидная дата приёмки. У второго отправления `products=[]`, `items` содержит запасной товар, `cancelled_after_ship=1`, дата приёмки отсутствует.

## Шаги

1. Разобрать локальный вход как `OzonPosting` и передать его в `_project_orders`.
2. Сравнить спроецированный архивный формат с исходным снимком.

## Ожидаемый результат

В первом отправлении выбран ABC из `products`, вторая строка берётся из `items`. Для ABC частичные отмены представлены `(None, True, 1)` в прежнем порядке полей, для запасного товара — `()`. Пара признаков поздней отмены и приёмки равна `(True, True)` у первого отправления и `(None, False)` у второго.
