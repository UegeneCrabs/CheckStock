---
allureid: 89868399-bb8c-44ce-97c1-6a471215f6c2
task: codex/fbo-wms-request-number
type: automated
---

# B07. Пробелы вместо номера на Яндекс Маркете

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К2 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L604)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `YANDEX MARKET` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `CREATED`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, нужен X в количестве 5 шт. На A и B есть по 8 шт. X. Выбраны A и `001-А/7`.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=YANDEX%20MARKET` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b07-00001`.

```json
{"marketplace":"YANDEX MARKET","supply_key":"S1","action":"select_fulfillment","batch_ids":[],"fulfillment":"A","wms_request_number":"   "}
```

## Шаги

1. Прочитать отчёт и зафиксировать состояние S1, складские остатки, партии и проводки.
2. Отправить POST с прежним A и тремя пробелами в поле номера.
3. Выполнить независимый GET и сравнить движение и склад с исходными данными.

## Ожидаемый результат

- POST возвращает HTTP 400, `ok=false`, `code=fbo_wms_request_number_required`.
- GET возвращает HTTP 200. В S1 по-прежнему `fulfillment="A"` и `wms_request_number="001-А/7"`.
- Движение совпадает с исходным. Снимок площадки, остатки, партии и складские проводки не изменились.
