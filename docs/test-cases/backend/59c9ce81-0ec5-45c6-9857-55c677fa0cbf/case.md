---
allureid: 59c9ce81-0ec5-45c6-9857-55c677fa0cbf
task: codex/fbo-wms-request-number
type: automated
---

# B46. Ручной возврат WB

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К3, К6 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L1387)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `WB` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `deleted`. ФФ A и B разрешены для списания.

С A списано 5 шт. X из 8, на A осталось 3 шт. Из связанной партии подтверждена приёмка 2 шт. X. В движении выбраны A и `001-А/7`, `posted_at` заполнен. В свежем снимке WB указано `stage="cancelled"`, `unavailable=false`. После сверки у S1 `issue="cancelled_review"`, в распределении 5 шт. с A, принято 2 шт.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=WB` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b46-00001`.

```json
{"marketplace":"WB","supply_key":"S1","action":"return","batch_ids":[],"wms_request_number":"OTHER-77"}
```

## Шаги

1. Через GET проверить исходную пару и распределение S1. Отдельно зафиксировать остатки на A и B и журнал возвратов.
2. Отправить POST с `action="return"` и подставленным номером.
3. Сопоставить полученный `movement` с новым GET. Проверить остатки, партию и операции возврата.

## Ожидаемый результат

- POST возвращает HTTP 200 и `ok=true`. В `movement` и GET остались `fulfillment="A"`, `wms_request_number="001-А/7"`. Подставленный номер не записан.
- `state="cancelled"`, `remaining_quantity=0`. В распределении сохранены принятые 2 шт. На A вернулись ровно 3 шт., остаток стал 6 шт. На B зачислений нет.
