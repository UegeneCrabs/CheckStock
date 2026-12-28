---
allureid: cce3cb56-f8b1-488d-a5d8-ac5ced45af41
task: codex/fbo-wms-request-number
type: automated
---

# B16. Ozon. Нехватка при выборе

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К2, К4 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L746)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `OZON` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `READY_TO_SUPPLY`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, требуется 5 шт. X. На A есть 3 шт., на B есть 8 шт. Выбора ФФ и номера пока нет.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=OZON` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b16-00001`.

```json
{"marketplace":"OZON","supply_key":"S1","action":"select_fulfillment","batch_ids":[],"fulfillment":"A","wms_request_number":"001-А/7"}
```

## Шаги

1. Прочитать отчёт и зафиксировать состояние S1, складские остатки, партии и проводки.
2. Отправить POST и проверить ответ.
3. Выполнить независимый GET и сравнить движение и склад с исходными данными.
4. Пополнить A на 2 шт., запустить сверку с тем же свежим снимком, снова прочитать отчёт.

## Ожидаемый результат

- POST возвращает HTTP 200 и `ok=true`. В `movement` и следующем GET у S1 `fulfillment="A"`, `wms_request_number="001-А/7"`, `processed=true`, `issue="shortage"`. У X в `shortages` указаны `required=5`, `available=3`, `missing=2`. `checked_fulfillment="A"`, `stock_checked=true`, `can_post=false`.
- `posted_at=""`, `allocations=[]`, `can_select_fulfillment=true`. Остатки прежние, новых партий и проводок нет.
- После пополнения на A 5 шт. В отчёте прежняя пара, `shortages=[]`, `can_post=true`. Поставка всё ещё не проведена, автоматического списания нет.
