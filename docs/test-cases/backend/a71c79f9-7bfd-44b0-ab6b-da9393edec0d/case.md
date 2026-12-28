---
allureid: a71c79f9-7bfd-44b0-ab6b-da9393edec0d
task: codex/fbo-wms-request-number
type: automated
---

# B22. Старое движение и проведение

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К3, К6 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L888)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `WB` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `2`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, нужен X в количестве 5 шт. На A и B есть по 8 шт. X. В прежнем `fbo_supply_movements.payload_json` сохранён `fulfillment="A"`, поле `wms_request_number` отсутствует.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=WB` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b22-00001`.

```json
{"marketplace":"WB","supply_key":"S1","action":"post","batch_ids":[],"fulfillment":"A"}
```

## Шаги

1. Прочитать прежнее движение по GET и проверить доступность проведения и значение номера.
2. Провести S1 с A без нового поля.
3. Сопоставить полученный `movement` с повторным GET, распределением и списаниями.

## Ожидаемый результат

- Первый GET даёт HTTP 200. В S1 `fulfillment="A"`, `wms_request_number=""`, `processed=true`, `stock_checked=true`, `can_post=true`.
- POST возвращает HTTP 200 и `ok=true`. В ответе и повторном GET указаны A и пустой номер, `posted_at` заполнен, `can_select_fulfillment=false`, `can_post=false`.
- С A списано 5 шт. один раз, на A осталось 3 шт., в пути 5. На B без изменений.
