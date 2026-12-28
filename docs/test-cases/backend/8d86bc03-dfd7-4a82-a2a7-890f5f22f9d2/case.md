---
allureid: 8d86bc03-dfd7-4a82-a2a7-890f5f22f9d2
task: codex/fbo-wms-request-number
type: automated
---

# B45. Некорректная привязка

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К6 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L1370)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `WB` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `2`. ФФ A и B разрешены для списания.

Поставка не проведена. Нужны подтверждённые 5 шт. X. Выбраны A и `001-А/7`. Для магазина `rimili` и WB ранее списаны отгрузки X вида `fbo_shipment` в статусе `in_transit` без приёмки, отмены и связи с поставками. Подготовить №106 с A на 2 шт. и №107 с A на 3 шт. В движении S1 `issue="legacy_review"`, `allocations=[]`.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=WB` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b45-00001`.

```json
{"marketplace":"WB","supply_key":"S1","action":"link","batch_ids":[107]}
```

## Шаги

1. Через GET проверить наличие партий в `legacy` и отсутствие их ID в `linked_batch_ids`. Отдельно записать остатки A и B и сумму списаний X.
2. Отправить POST с `batch_ids` только для №107, исключив №106.
3. Прочитать отчёт заново. Сверить движение, `legacy`, `linked_batch_ids` и связи с S1 в `fbo_supply_batches`.
4. Сравнить остатки и операции списания с зафиксированными перед привязкой.

## Ожидаемый результат

- POST возвращает HTTP 400, `ok=false`, `code=fbo_invalid_link`.
- GET даёт HTTP 200. У S1 по-прежнему A и `001-А/7`, `allocations=[]`, `posted_at=""`. Обе партии остаются в `legacy`, новых связей нет.
- Складские остатки и суммы списаний прежние.
