---
allureid: d3512f30-7850-4df5-8286-1606d55d7c68
task: codex/fbo-wms-request-number
type: automated
---

# B15. Яндекс Маркет. Нехватка при смене

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К2, К4 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L729)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `YANDEX MARKET` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `CREATED`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, требуется 5 шт. X. На A есть 3 шт., на B есть 8 шт. Ранее выбраны B и `OLD-31`.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=YANDEX%20MARKET` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b15-00001`.

```json
{"marketplace":"YANDEX MARKET","supply_key":"S1","action":"select_fulfillment","batch_ids":[],"fulfillment":"A","wms_request_number":"001-А/7"}
```

## Шаги

1. Прочитать отчёт и зафиксировать состояние S1, складские остатки, партии и проводки.
2. Проверить, что исходный B обеспечивает всю потребность. Отправить POST с A и новым номером.
3. Выполнить независимый GET и сравнить движение и склад с исходными данными.

## Ожидаемый результат

- POST возвращает HTTP 200 и `ok=true`. В `movement` и следующем GET у S1 `fulfillment=""`, `wms_request_number=""`, `processed=false`, `issue="shortage"`. У X в `shortages` указаны `required=5`, `available=3`, `missing=2`. `checked_fulfillment="A"`, `stock_checked=true`, `can_post=false`.
- Прежние B и `OLD-31` не восстановлены, новый номер не записан. Остатки A и B не суммируются.
- `posted_at=""`, `allocations=[]`, `can_select_fulfillment=true`. Остатки прежние, новых партий и проводок нет.
