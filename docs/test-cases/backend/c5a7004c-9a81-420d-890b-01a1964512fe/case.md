---
allureid: c5a7004c-9a81-420d-890b-01a1964512fe
task: codex/fbo-wms-request-number
type: automated
---

# B03. Яндекс Маркет. Исправление номера

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К2, К3 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L522)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `YANDEX MARKET` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `CREATED`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, нужен X в количестве 5 шт. На A и B есть по 8 шт. X. Выбраны A и `001-А/7`. У поставки `supply.number="YM-123"` и `supply.order_id="ID-91"`.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=YANDEX%20MARKET` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b03-00001`.

```json
{"marketplace":"YANDEX MARKET","supply_key":"S1","action":"select_fulfillment","batch_ids":[],"fulfillment":"A","wms_request_number":"0007"}
```

## Шаги

1. Прочитать отчёт и зафиксировать состояние S1, складские остатки, партии и проводки.
2. Отправить POST и проверить ответ.
3. Выполнить независимый GET и сравнить движение и склад с исходными данными.

## Ожидаемый результат

- POST возвращает HTTP 200 и `ok=true`. В `movement` и GET `fulfillment="A"`, `checked_fulfillment="A"`, `wms_request_number="0007"`.
- Поля `supply.number` и `supply.order_id` равны `YM-123` и `ID-91`. `can_post=true`, `posted_at=""`. Снимок площадки, остатки, партии и складские проводки не изменились.
