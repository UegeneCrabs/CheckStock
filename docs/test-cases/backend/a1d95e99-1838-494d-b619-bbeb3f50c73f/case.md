---
allureid: a1d95e99-1838-494d-b619-bbeb3f50c73f
task: codex/fbo-wms-request-number
type: automated
---

# B24. Запрет замены ФФ при проведении

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К3, К4 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L941)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `WB` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `2`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, нужен X в количестве 5 шт. На A и B есть по 8 шт. X. Выбраны A и `001-А/7`.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=WB` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b24-00001`.

```json
{"marketplace":"WB","supply_key":"S1","action":"post","batch_ids":[],"fulfillment":"B","wms_request_number":"OTHER-77"}
```

## Шаги

1. Прочитать отчёт и зафиксировать состояние S1, складские остатки, партии и проводки.
2. Убедиться, что для сохранённого A `can_post=true`, а B также есть в `fulfillments`.
3. Отправить POST и проверить ответ.
4. Выполнить независимый GET и сравнить движение и склад с исходными данными.

## Ожидаемый результат

- POST возвращает HTTP 400, `ok=false`, `code=fbo_fulfillment_required`.
- GET возвращает HTTP 200. У S1 сохранены A и `001-А/7`, `posted_at=""`, `allocations=[]`.
- Движение совпадает с исходным. Снимок площадки, остатки, партии и складские проводки не изменились.
