---
allureid: 861b5d2b-7fbe-45bb-9846-104387e64e9b
task: codex/fbo-wms-request-number
type: automated
---

# B01. WB. Запись и повторное чтение

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К2, К3, К6 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L462)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `WB` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `2`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, нужен X в количестве 5 шт. На A и B есть по 8 шт. X. Выбора ФФ и номера пока нет. Номер площадки `WB-77`, ID заявки `MP-51`.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=WB` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b01-00001`.

```json
{"marketplace":"WB","supply_key":"S1","action":"select_fulfillment","batch_ids":[],"fulfillment":"A","wms_request_number":"  001-А/7  бZ  "}
```

## Шаги

1. Прочитать отчёт и зафиксировать состояние S1, складские остатки, партии и проводки.
2. Сохранить выбор одним POST и прочитать отчёт с другого соединения.
3. Сверить `fbo_supply_movements.payload_json` для `(rimili, WB, S1)` и `stock_mutation_requests.response_json` для этого запроса с ответом.
4. Перезапустить тестовое приложение с той же базой, дождаться стартовой сверки и повторить GET.

## Ожидаемый результат

- POST возвращает HTTP 200 и `ok=true`. В `movement` и в обоих отчётах HTTP 200 указаны `fulfillment="A"`, `checked_fulfillment="A"` и `wms_request_number="001-А/7  бZ"`. Сохранены ведущие нули, регистр, разделители и оба внутренних пробела.
- В `payload_json` и в объекте `movement` сохранённого ответа та же пара. `supply.number` и `supply.order_id` остались `WB-77` и `MP-51`.
- `processed=true`, `stock_checked=true`, `can_select_fulfillment=true`, `can_post=true`, `posted_at=""`, `allocations=[]`. Снимок площадки, остатки, партии и складские проводки не изменились.
