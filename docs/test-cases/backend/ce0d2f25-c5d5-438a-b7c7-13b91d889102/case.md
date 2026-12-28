---
allureid: ce0d2f25-c5d5-438a-b7c7-13b91d889102
task: codex/fbo-wms-request-number
type: automated
---

# B05. Новый выбор старой поставки WB

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К2, К3 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L570)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `WB` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `2`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, нужен X в количестве 5 шт. На A и B есть по 8 шт. X. В прежнем `fbo_supply_movements.payload_json` сохранён `fulfillment="A"`, поле `wms_request_number` отсутствует. Запрос с указанным ключом ещё не выполнялся.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=WB` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b05-00001`.

```json
{"marketplace":"WB","supply_key":"S1","action":"select_fulfillment","batch_ids":[],"fulfillment":"B"}
```

## Шаги

1. Прочитать отчёт и зафиксировать состояние S1, складские остатки, партии и проводки.
2. Отправить новый выбор B без поля `wms_request_number`, сохранив формат запроса старой вкладки.
3. Выполнить независимый GET и сравнить движение и склад с исходными данными.

## Ожидаемый результат

- POST возвращает HTTP 400, `ok=false`, `code=fbo_wms_request_number_required`.
- GET возвращает HTTP 200. В S1 по-прежнему `fulfillment="A"`, `wms_request_number=""`, проведение при текущих остатках доступно.
- Движение совпадает с исходным. Снимок площадки, остатки, партии и складские проводки не изменились.
