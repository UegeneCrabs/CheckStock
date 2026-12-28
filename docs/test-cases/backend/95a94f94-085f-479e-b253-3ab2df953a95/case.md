---
allureid: 95a94f94-085f-479e-b253-3ab2df953a95
task: codex/fbo-wms-request-number
type: automated
---

# B19. Яндекс Маркет. Нехватка при первом проведении

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К4 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L818)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `YANDEX MARKET` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `CREATED`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, нужен X в количестве 5 шт. На A и B есть по 8 шт. X. Выбраны A и `001-А/7`.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=YANDEX%20MARKET` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b19-00001`.

```json
{"marketplace":"YANDEX MARKET","supply_key":"S1","action":"post","batch_ids":[],"fulfillment":"A"}
```

## Шаги

1. Убедиться через GET, что с выбранным A проведение разрешено и нехватки нет.
2. Сократить запас X на A с 8 до 3 шт. Без обновления выбора выполнить первое проведение через POST.
3. Проверить `movement`, затем независимо прочитать отчёт и остатки, сравнить партии и списания.

## Ожидаемый результат

- POST возвращает HTTP 200 и `ok=true`. В `movement` и следующем GET у S1 `fulfillment=""`, `wms_request_number=""`, `processed=false`, `issue="shortage"`. У X в `shortages` указаны `required=5`, `available=3`, `missing=2`. `checked_fulfillment="A"`, `stock_checked=true`, `can_post=false`.
- `posted_at=""`, `allocations=[]`, `can_select_fulfillment=true`. Остатки прежние, новых партий и проводок нет.
- На A осталось 3 шт. X.
