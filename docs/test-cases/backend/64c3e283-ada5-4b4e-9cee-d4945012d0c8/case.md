---
allureid: 64c3e283-ada5-4b4e-9cee-d4945012d0c8
task: codex/fbo-wms-request-number
type: automated
---

# B14. WB. Нехватка при выборе

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К2, К4 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L713)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `WB` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `2`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, требуется 5 шт. X. На A есть 3 шт., на B есть 8 шт. Выбора ФФ и номера пока нет.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=WB` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b14-00001`.

```json
{"marketplace":"WB","supply_key":"S1","action":"select_fulfillment","batch_ids":[],"fulfillment":"A","wms_request_number":"001-А/7"}
```

## Шаги

1. Прочитать отчёт и зафиксировать состояние S1, складские остатки, партии и проводки.
2. Отправить POST и проверить ответ.
3. Выполнить независимый GET и сравнить движение и склад с исходными данными.
4. Повторно выбрать A с новым ключом `fbo-wms-b14-00002`, исключив `wms_request_number` из тела. Снова прочитать S1.

## Ожидаемый результат

- POST возвращает HTTP 200 и `ok=true`. В `movement` и следующем GET у S1 `fulfillment=""`, `wms_request_number=""`, `processed=false`, `issue="shortage"`. У X в `shortages` указаны `required=5`, `available=3`, `missing=2`. `checked_fulfillment="A"`, `stock_checked=true`, `can_post=false`.
- `posted_at=""`, `allocations=[]`, `can_select_fulfillment=true`. Остатки прежние, новых партий и проводок нет.
- Вторая попытка даёт HTTP 400, `ok=false`, `code=fbo_wms_request_number_required`. Сохраняется состояние после первого запроса, включая пустую пару.
