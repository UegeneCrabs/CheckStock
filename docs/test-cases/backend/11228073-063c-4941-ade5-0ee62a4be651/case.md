---
allureid: 11228073-063c-4941-ade5-0ee62a4be651
task: codex/fbo-wms-request-number
type: automated
---

# B31. ФФ вне справочника

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К4 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L1067)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `WB` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `2`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, нужен X в количестве 5 шт. На A и B есть по 8 шт. X. Выбраны A и `001-А/7`. В справочнике нет `UNKNOWN-FF`.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=WB` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b31-00001`.

```json
{"marketplace":"WB","supply_key":"S1","action":"select_fulfillment","batch_ids":[],"fulfillment":"UNKNOWN-FF","wms_request_number":"NEW-11"}
```

## Шаги

1. Прочитать отчёт и зафиксировать состояние S1, складские остатки, партии и проводки.
2. Убедиться, что `UNKNOWN-FF` отсутствует в `fulfillments`, а `can_select_fulfillment=true`.
3. Отправить POST и проверить ответ.
4. Выполнить независимый GET и сравнить движение и склад с исходными данными.

## Ожидаемый результат

- POST возвращает HTTP 400, `ok=false`, `code=fbo_invalid_fulfillment`.
- GET возвращает HTTP 200. В S1 по-прежнему `fulfillment="A"` и `wms_request_number="001-А/7"`.
- Движение совпадает с исходным. Снимок площадки, остатки, партии и складские проводки не изменились.
