---
allureid: 5b6eee57-374a-4043-bd57-f89ac56e7d42
task: codex/fbo-wms-request-number
type: automated
---

# B20. Ozon. Нехватка при первом проведении

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К3, К4 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L836)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `OZON` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `READY_TO_SUPPLY`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, нужен X в количестве 5 шт. На A и B есть по 8 шт. X. Выбраны A и `001-А/7`.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=OZON` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b20-00001`.

```json
{"marketplace":"OZON","supply_key":"S1","action":"post","batch_ids":[],"fulfillment":"A"}
```

## Шаги

1. Убедиться через GET, что с выбранным A проведение разрешено и нехватки нет.
2. Сократить запас X на A с 8 до 3 шт. Без обновления выбора выполнить первое проведение через POST.
3. Проверить `movement`, затем независимо прочитать отчёт и остатки, сравнить партии и списания.
4. Пополнить A на 2 шт., проверить `can_post` через GET. Отправить то же тело с новым ключом `fbo-wms-b20-00002`, затем перечитать S1 и остатки.

## Ожидаемый результат

- POST возвращает HTTP 200 и `ok=true`. В `movement` и следующем GET у S1 `fulfillment="A"`, `wms_request_number="001-А/7"`, `processed=true`, `issue="shortage"`. У X в `shortages` указаны `required=5`, `available=3`, `missing=2`. `checked_fulfillment="A"`, `stock_checked=true`, `can_post=false`.
- `posted_at=""`, `allocations=[]`, `can_select_fulfillment=true`. Остатки прежние, новых партий и проводок нет.
- На A осталось 3 шт. X.
- При запасе 5 шт. `can_post=true`. Второй POST даёт HTTP 200 и `ok=true`. В ответе и GET та же пара, заполнен `posted_at`, распределено 5 шт. с A. Остаток A равен 0, списано ровно 5 шт. одной операцией.
