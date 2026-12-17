---
allureid: 85b8ded1-630e-47ed-9883-c8979b049955
task: codex/ozon-price-recovery
type: automated
---

# H05 · Проверка через confirm без worker (К2, К5, К7, К8)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_prices.py) · `tests/web/routers/test_ozon_prices.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

База `/api/unit-economics-1c/ozon/prices`. Запросы JSON с `Accept: application/json`. По умолчанию у автора есть активная сессия и доступ к экономике и магазину TRIS. Товар A-17 в работе. Для обычного POST `/preview` использовать `{"store":"TRIS","article":"A-17","target_field":"base_price","target_price":"1100"}`. Для `/{id}/confirm?store=TRIS` передавать `{"confirmed":true}`, для `/{id}/check?store=TRIS` — `{}`.

## Данные

Нет worker. Сохранены чужая uncertain с sent_at=T и свободным владельцем резерва, а также свой prepared прежней версии от T+840 с expires_at=T+1020. Исходные поля второго плана полностью совпадают с текущими.

## Шаги

1. Отправить confirm своего UUID в T+899. Проверить, что резерв всё ещё принадлежит коллеге. Повторить confirm в T+900.
2. Проверить результат в обеих историях от соответствующих авторов. После этого отдельно запросить новый preview.
3. Сравнить HTTP-статус, JSON и сохранённые данные до и после запросов. Проверить журнал обращений к Ozon.

## Ожидаемый результат

До порога возвращается 409 с detail=ozon_price_change_in_progress. Ровно на пороге чужой резерв снят локально, прежняя запись получила closed_unconfirmed. Устаревший план не запускается, требуется свежий. Чужих данных в ответах нет. Новый preview допустим, импортов нет.
