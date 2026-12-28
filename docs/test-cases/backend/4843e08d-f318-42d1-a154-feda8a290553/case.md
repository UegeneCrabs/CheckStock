---
allureid: 4843e08d-f318-42d1-a154-feda8a290553
task: codex/fbo-wms-request-number
type: automated
---

# B29. Неподтверждённый состав вне DATA_FILLING

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К1, К3 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L1034)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `OZON` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `READY_TO_SUPPLY`. ФФ A и B разрешены для списания.

Поставка не проведена. В снимке и движении `composition_confirmed=false`, данных о составе пока нет. На A есть 8 шт. X. Выбора ФФ и номера пока нет.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=OZON` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b29-00001`.

```json
{"marketplace":"OZON","supply_key":"S1","action":"select_fulfillment","batch_ids":[],"fulfillment":"A","wms_request_number":"001-А/7"}
```

## Шаги

1. Прочитать отчёт и зафиксировать состояние S1, складские остатки, партии и проводки.
2. Проверить, что при `READY_TO_SUPPLY` без подтверждения `can_select_fulfillment=false`.
3. Отправить POST и проверить ответ.
4. Выполнить независимый GET и сравнить движение и склад с исходными данными.

## Ожидаемый результат

- POST возвращает HTTP 400, `ok=false`, `code=fbo_fulfillment_status`.
- GET возвращает HTTP 200. Пара пустая, `stock_checked=false`, `can_post=false`, `can_select_fulfillment=false`.
- Движение совпадает с исходным. Снимок площадки, остатки, партии и складские проводки не изменились.
