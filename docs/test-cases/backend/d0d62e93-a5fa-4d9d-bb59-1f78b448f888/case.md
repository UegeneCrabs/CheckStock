---
allureid: d0d62e93-a5fa-4d9d-bb59-1f78b448f888
task: codex/fbo-wms-request-number
type: automated
---

# B04. Смена ФФ и совпадающие номера

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К2, К6 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L544)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `WB` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `2`. ФФ A и B разрешены для списания.

Обе поставки активны, не проведены, у каждой подтверждено 5 шт. X. Для S1 выбраны A и `001-А/7`, для S2 выбраны B и `0007`. После выбора отдельная складская операция уменьшила запас X на A до 3 шт. На B доступно 8 шт.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=WB` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b04-00001`.

```json
{"marketplace":"WB","supply_key":"S1","action":"select_fulfillment","batch_ids":[],"fulfillment":"B","wms_request_number":"0007"}
```

## Шаги

1. Получить отчёт. Зафиксировать нехватку X на A у S1, движение S2 и складские остатки.
2. Отправить POST только для S1.
3. Заново прочитать обе поставки и сравнить со складскими данными до запроса.

## Ожидаемый результат

- POST возвращает HTTP 200 и `ok=true`. В `movement` у S1 `fulfillment="B"`, `checked_fulfillment="B"`, `wms_request_number="0007"`, `stock_checked=true`, `shortages=[]`, `can_post=true`.
- GET возвращает два отдельных движения с номером `0007`. S2 полностью совпадает с исходным движением. Выбор B не резервирует товар. Снимок площадки, остатки, партии и складские проводки не изменились.
