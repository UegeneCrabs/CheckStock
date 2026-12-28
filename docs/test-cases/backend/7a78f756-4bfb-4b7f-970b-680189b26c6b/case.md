---
allureid: 7a78f756-4bfb-4b7f-970b-680189b26c6b
task: codex/fbo-wms-request-number
type: automated
---

# B06. Пустой номер на Ozon

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К1, К2 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L586)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `OZON` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `DATA_FILLING`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав ещё не подтверждён, `composition_confirmed=false`. На A доступно 8 шт. X. Выбора ФФ и номера пока нет.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=OZON` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b06-00001`.

```json
{"marketplace":"OZON","supply_key":"S1","action":"select_fulfillment","batch_ids":[],"fulfillment":"A","wms_request_number":""}
```

## Шаги

1. Прочитать отчёт и зафиксировать состояние S1, складские остатки, партии и проводки.
2. Убедиться, что для S1 `can_select_fulfillment=true`.
3. Выбрать A, явно передав в POST пустую строку номера.
4. Выполнить независимый GET и сравнить движение и склад с исходными данными.

## Ожидаемый результат

- POST возвращает HTTP 400, `ok=false`, `code=fbo_wms_request_number_required`.
- GET возвращает HTTP 200. В S1 `fulfillment=""`, `wms_request_number=""`, `processed=false`, `can_post=false`.
- Движение совпадает с исходным. Снимок площадки, остатки, партии и складские проводки не изменились.
