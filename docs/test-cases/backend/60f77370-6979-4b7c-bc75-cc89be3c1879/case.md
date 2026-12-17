---
allureid: 60f77370-6979-4b7c-bc75-cc89be3c1879
task: codex/ozon-price-recovery
type: automated
---

# H02 · Лимит, порядок и срок истории (К2, К8)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_prices.py) · `tests/web/routers/test_ozon_prices.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

База `/api/unit-economics-1c/ozon/prices`. Запросы JSON с `Accept: application/json`. По умолчанию у автора есть активная сессия и доступ к экономике и магазину TRIS. Товар A-17 в работе. Для обычного POST `/preview` использовать `{"store":"TRIS","article":"A-17","target_field":"base_price","target_price":"1100"}`. Для `/{id}/confirm?store=TRIS` передавать `{"confirmed":true}`, для `/{id}/check?store=TRIS` — `{}`.

## Данные

Своя verifying с резервом и sent_at=12:00:00 UTC, перед ней по давности ещё более старый closed_unconfirmed. Есть 11 собственных завершённых записей новее verifying и отдельная свежая чужая операция. Времена создания различны.

## Шаги

1. В 12:05:00 выполнить GET ?store=TRIS&article=A-17 и сопоставить список UUID с исходной выборкой.
2. Сверить положение незавершённой операции, значение verification_deadline_at и оставшиеся девять мест с порядком created_at.
3. Сравнить HTTP-статус, JSON и сохранённые данные до и после запросов. Проверить журнал обращений к Ozon.

## Ожидаемый результат

HTTP 200, price_change_in_progress=true. В items ровно десять своих записей. Сначала verifying со сроком 12:15:00 UTC, затем девять наиболее новых завершённых в убывающем порядке. Старый closed_unconfirmed не имеет приоритета. Ни чужих данных, ни новых обращений к Ozon нет.
