---
allureid: 7b46f2a6-a16a-4a41-9c35-929782ec657d
task: codex/fbo-wms-request-number
type: automated
---

# B25. Неподтверждённый снимок при проведении

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К3, К4 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L962)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `WB` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `2`. ФФ A и B разрешены для списания.

Поставка не проведена. Состав подтверждён, нужен X в количестве 5 шт. На A и B есть по 8 шт. X. Выбраны A и `001-А/7`.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=WB` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b25-00001`.

```json
{"marketplace":"WB","supply_key":"S1","action":"post","batch_ids":[],"fulfillment":"A"}
```

## Шаги

1. Убедиться, что исходный GET возвращает `can_post=true`. Зафиксировать движение и склад.
2. Оставить состав и статус прежними, установить `last_success` снимка на один час раньше границы свежести `INBOUND_SCHEDULE.stale_after_seconds`.
3. Выполнить POST, снова прочитать отчёт и проверить движение, остатки и проводки.

## Ожидаемый результат

- POST даёт HTTP 400, `ok=false`, `code=fbo_supply_unconfirmed`.
- В GET HTTP 200 у S1 `can_post=false`, `fulfillment="A"`, `wms_request_number="001-А/7"`, `posted_at=""`, `allocations=[]`.
- Проведения нет. С момента устаревания снимка движение, склад, партии и проводки не изменились.
