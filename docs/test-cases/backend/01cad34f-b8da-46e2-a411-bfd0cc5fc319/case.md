---
allureid: 01cad34f-b8da-46e2-a411-bfd0cc5fc319
task: codex/fbo-wms-request-number
type: automated
---

# B02. Ozon до подтверждения состава

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К1, К2 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L496)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `OZON` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `DATA_FILLING`. ФФ A и B разрешены для списания.

Поставка не проведена, `composition_confirmed=false`, список позиций пуст. На A есть 8 шт. X. Выбора ФФ и номера пока нет.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=OZON` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b02-00001`.

```json
{"marketplace":"OZON","supply_key":"S1","action":"select_fulfillment","batch_ids":[],"fulfillment":"A","wms_request_number":"001-А/7"}
```

## Шаги

1. Прочитать S1 и проверить `can_select_fulfillment` до подтверждения состава.
2. Сохранить пару, прочитать ответ и повторить GET.
3. Заменить тестовый снимок на свежий `READY_TO_SUPPLY` с `composition_confirmed=true` и X в количестве 5 шт. Запустить сверку и прочитать отчёт.

## Ожидаемый результат

- Первый GET даёт HTTP 200 и `can_select_fulfillment=true`.
- POST возвращает HTTP 200 и `ok=true`. В `movement` и следующем GET сохранены `fulfillment="A"` и `wms_request_number="001-А/7"`, `processed=true`, `stock_checked=false`, `shortages=[]`, `can_post=false`.
- После подтверждения та же пара, `stock_checked=true`, `can_post=true`. На A по-прежнему 8 шт., ни списания, ни распределения нет.
