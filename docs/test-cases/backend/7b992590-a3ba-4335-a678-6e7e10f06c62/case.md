---
allureid: 7b992590-a3ba-4335-a678-6e7e10f06c62
task: codex/fbo-wms-request-number
type: automated
---

# B18. WB. Нехватка при первом проведении

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К4, К5 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L800)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `WB` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `2`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, нужен X в количестве 5 шт. На A и B есть по 8 шт. X. Выбраны A и `001-А/7`. В поставке также есть Y в количестве 2 шт., на A доступно 4 шт. Y.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=WB` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b18-00001`.

```json
{"marketplace":"WB","supply_key":"S1","action":"post","batch_ids":[],"fulfillment":"A"}
```

## Шаги

1. Убедиться через GET, что с выбранным A проведение разрешено и нехватки нет.
2. Сократить запас X на A с 8 до 3 шт. Без обновления выбора выполнить первое проведение через POST.
3. Проверить `movement`, затем независимо прочитать отчёт и остатки, сравнить партии и списания.

## Ожидаемый результат

- POST возвращает HTTP 200 и `ok=true`. В `movement` и следующем GET у S1 `fulfillment=""`, `wms_request_number=""`, `processed=false`, `issue="shortage"`. У X в `shortages` указаны `required=5`, `available=3`, `missing=2`. `checked_fulfillment="A"`, `stock_checked=true`, `can_post=false`.
- `posted_at=""`, `allocations=[]`, `can_select_fulfillment=true`. Остатки прежние, новых партий и проводок нет.
- У Y нет нехватки. На A остались 3 шт. X и все 4 шт. Y. Частичного списания нет.
