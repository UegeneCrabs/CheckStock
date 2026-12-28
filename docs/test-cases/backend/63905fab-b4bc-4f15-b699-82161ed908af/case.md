---
allureid: 63905fab-b4bc-4f15-b699-82161ed908af
task: codex/fbo-wms-request-number
type: automated
---

# B23. Проведение, приёмка и история

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К3, К6 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L912)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `WB` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `2`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, нужен X в количестве 5 шт. На A и B есть по 8 шт. X. Выбраны A и `001-А/7`.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=WB` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b23-00001`.

```json
{"marketplace":"WB","supply_key":"S1","action":"post","batch_ids":[],"fulfillment":"A","wms_request_number":"OTHER-77"}
```

## Шаги

1. Провести S1 с A и подставленным номером. Проверить ответ и GET.
2. Загрузить синтетический снимок WB со статусом `4` и `accepted_quantity=2` для X. Выполнить сверку и GET.
3. Обновить статус WB до `5` и `accepted_quantity` до 5. Снова выполнить сверку и GET. Сопоставить распределение с проводками и остатками.

## Ожидаемый результат

- POST возвращает HTTP 200 и `ok=true`. В `movement` и каждом GET остаются `fulfillment="A"`, `wms_request_number="001-А/7"`, `can_select_fulfillment=false`. Номер `OTHER-77` не заменил исходный.
- После проведения `state="active"`, `remaining_quantity=5`. После частичной приёмки у X `received_quantity=2`, в пути 3. После полной приёмки `state="accepted"`, `supply.archived=true`, в пути 0.
- С A списано 5 шт. ровно один раз, в остатке 3 шт. На B и при последующих сверках дополнительных списаний нет.
