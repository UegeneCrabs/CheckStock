---
allureid: b276e03f-91a0-40a6-995a-e75d97abae4b
task: codex/fbo-wms-request-number
type: automated
---

# B08. Номер без ФФ

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К2, К4 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L618)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `WB` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `2`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, нужен X в количестве 5 шт. На A и B есть по 8 шт. X. Выбраны A и `001-А/7`.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=WB` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b08-00001`.

```json
{"marketplace":"WB","supply_key":"S1","action":"select_fulfillment","batch_ids":[],"fulfillment":"","wms_request_number":"009"}
```

## Шаги

1. Прочитать отчёт и зафиксировать состояние S1, складские остатки, партии и проводки.
2. Отправить POST с пустым `fulfillment` и заполненным номером.
3. Выполнить независимый GET и сравнить движение и склад с исходными данными.

## Ожидаемый результат

- POST возвращает HTTP 400, `ok=false`, `code=fbo_fulfillment_required`.
- GET возвращает HTTP 200. У S1 остались A и `001-А/7`, `processed=true`, `can_post=true`. Пара не сброшена.
- Движение совпадает с исходным. Снимок площадки, остатки, партии и складские проводки не изменились.
