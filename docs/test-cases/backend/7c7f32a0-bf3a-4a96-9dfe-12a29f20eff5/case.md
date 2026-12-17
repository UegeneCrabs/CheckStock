---
allureid: 7c7f32a0-bf3a-4a96-9dfe-12a29f20eff5
task: codex/ozon-price-recovery
type: automated
---

# H04 · Проверка через preview без worker (К2, К5, К7, К8)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_prices.py) · `tests/web/routers/test_ozon_prices.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

База `/api/unit-economics-1c/ozon/prices`. Запросы JSON с `Accept: application/json`. По умолчанию у автора есть активная сессия и доступ к экономике и магазину TRIS. Товар A-17 в работе. Для обычного POST `/preview` использовать `{"store":"TRIS","article":"A-17","target_field":"base_price","target_price":"1100"}`. Для `/{id}/confirm?store=TRIS` передавать `{"confirmed":true}`, для `/{id}/check?store=TRIS` — `{}`.

## Данные

Worker отключён. У коллеги свободный резерв неопределённой отправки с sent_at=T. Актуальная цена товара 1000 ₽, разрешено изменение до 1100 ₽.

## Шаги

1. В T+899 запросить preview и зафиксировать ответ и резервы. Ровно в T+900 повторить тот же запрос.
2. Сопоставить последовательность локального освобождения и вызовов за свежими данными. Прочитать обе личные истории раздельно.
3. Сравнить HTTP-статус, JSON и сохранённые данные до и после запросов. Проверить журнал обращений к Ozon.

## Ожидаемый результат

Сначала 409, detail=ozon_price_change_in_progress. На пороге чужой итог локально переведён в closed_unconfirmed до получения свежих условий. Новый ответ 200, свой prepared с новым UUID, без сведений о коллеге и без резерва. Импортов нет.
