---
allureid: 53c1c312-a4e4-4e36-8108-79a2b90f0511
task: codex/fbo-wms-request-number
type: automated
---

# B28. Недоступная поставка

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К3 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L1016)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `WB` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `2`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, нужен X в количестве 5 шт. На A и B есть по 8 шт. X. Выбраны A и `001-А/7`. После выбора в снимке и движении `unavailable=true`.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=WB` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b28-00001`.

```json
{"marketplace":"WB","supply_key":"S1","action":"select_fulfillment","batch_ids":[],"fulfillment":"A","wms_request_number":"NEW-11"}
```

## Шаги

1. Прочитать отчёт и зафиксировать состояние S1, складские остатки, партии и проводки.
2. Убедиться, что `supply.unavailable=true` и `can_select_fulfillment=false` до запроса.
3. Отправить POST и проверить ответ.
4. Выполнить независимый GET и сравнить движение и склад с исходными данными.

## Ожидаемый результат

- POST возвращает HTTP 400, `ok=false`, `code=fbo_fulfillment_status`.
- GET возвращает HTTP 200. У S1 `can_select_fulfillment=false`, прежняя пара A и `001-А/7`.
- Движение совпадает с исходным. Снимок площадки, остатки, партии и складские проводки не изменились.
