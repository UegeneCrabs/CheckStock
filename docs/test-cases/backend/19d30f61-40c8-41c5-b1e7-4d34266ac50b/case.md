---
allureid: 19d30f61-40c8-41c5-b1e7-4d34266ac50b
task: codex/fbo-wms-request-number
type: automated
---

# B26. Смена после проведения

[План](../../../tasks/codex/fbo-wms-request-number/plan.md#критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/fbo-wms-request-number/test-cases.md#сервер) · К3 · [Автотест в test_fbo_stock.py](../../../../tests/web/routers/test_fbo_stock.py#L984)

## Предусловия

Использовать синтетические данные на временной SQLite и отдельно на изолированной тестовой PostgreSQL. У сотрудника есть активная сессия и доступ к магазину и площадке. В магазине `rimili` для `WB` есть свежий успешный снимок и движение поставки `S1` со статусом площадки `2`. ФФ A и B разрешены для списания.

Состав подтверждён. Поставка проведена с A, из 8 шт. X списано 5, на A осталось 3 шт. Есть связанная партия, все 5 шт. в пути. Выбраны A и `001-А/7`. Поставка остаётся активной.

## Входные данные

Для чтения использовать `GET /stock/rimili/fbo-stock?mp=WB` и находить в `movements[]` запись с `supply.key=S1`.

Для `POST /stock/rimili/fbo-stock` использовать `Idempotency-Key: fbo-wms-b26-00001`.

```json
{"marketplace":"WB","supply_key":"S1","action":"select_fulfillment","batch_ids":[],"fulfillment":"B","wms_request_number":"NEW-11"}
```

## Шаги

1. Прочитать отчёт и зафиксировать состояние S1, складские остатки, партии и проводки.
2. Проверить `can_select_fulfillment=false` перед попыткой выбора B.
3. Отправить POST и проверить ответ.
4. Выполнить независимый GET и сравнить движение и склад с исходными данными.

## Ожидаемый результат

- POST возвращает HTTP 400, `ok=false`, `code=fbo_fulfillment_locked`.
- GET возвращает HTTP 200. Исходная пара, `posted_at` и распределение 5 шт. с A сохранены. `can_select_fulfillment=false`.
- Движение совпадает с исходным. Снимок площадки, остатки, партии и складские проводки не изменились.
