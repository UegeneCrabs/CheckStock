---
allureid: bf5e6a6d-3205-4ad1-81ad-7006a134ffb1
task: codex/fbo-wms-request-number
type: automated
---

# B42. Привязка на тот же ФФ

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К3, К6 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L1328)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `WB` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `2`. ФФ A и B разрешены для списания.

Поставка не проведена. Нужны подтверждённые 5 шт. X. Выбраны A и `001-А/7`. Для магазина `rimili` и WB ранее списаны отгрузки X вида `fbo_shipment` в статусе `in_transit` без приёмки, отмены и связи с поставками. Подготовить №101 с A на 2 шт. и №102 с A на 3 шт. В движении S1 `issue="legacy_review"`, `allocations=[]`.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=WB` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b42-00001`.

```json
{"marketplace":"WB","supply_key":"S1","action":"link","batch_ids":[101,102],"wms_request_number":"OTHER-77"}
```

## Шаги

1. Через GET проверить наличие партий в `legacy` и отсутствие их ID в `linked_batch_ids`. Отдельно записать остатки A и B и сумму списаний X.
2. Отправить POST с `batch_ids` для всего состава S1.
3. Прочитать отчёт заново. Сверить движение, `legacy`, `linked_batch_ids` и связи с S1 в `fbo_supply_batches`.
4. Сравнить остатки и операции списания с зафиксированными перед привязкой.

## Ожидаемый результат

- POST возвращает HTTP 200 и `ok=true`. У X один источник A, распределено 5 шт. В `movement` и в GET `fulfillment="A"` и `wms_request_number="001-А/7"`. Чужой номер `OTHER-77` не принят как правка.
- GET даёт HTTP 200. Выбранные ID появились в `linked_batch_ids` и связаны только с S1. Этих партий больше нет в `legacy`. `posted_at` заполнен, `processed=true`, `can_select_fulfillment=false`.
- Остатки X на A и B прежние, повторного списания нет.
