---
allureid: 2b6f1ec2-fb8e-4245-a28a-9a35d5048c90
task: codex/ozon-price-recovery
type: automated
---

# H10 · Приостановка по остатку (К5, К8)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_prices.py) · `tests/web/routers/test_ozon_prices.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

База `/api/unit-economics-1c/ozon/prices`. Запросы JSON с `Accept: application/json`. По умолчанию у автора есть активная сессия и доступ к экономике и магазину TRIS. Товар A-17 в работе. Для обычного POST `/preview` использовать `{"store":"TRIS","article":"A-17","target_field":"base_price","target_price":"1100"}`. Для `/{id}/confirm?store=TRIS` передавать `{"confirmed":true}`, для `/{id}/check?store=TRIS` — `{}`.

## Данные

Заранее есть свой prepared и старая собственная отправка с истекшим сроком, worker остановлен. Товар сохранён. Полный снимок FBO, FBS, rFBS и проверенный регистр ФФ подтверждают нулевые остатки.

## Шаги

1. Запросить /preview, /limits и confirm подготовленного плана при приостановленном товаре. Проверить detail каждой ошибки.
2. Получить GET истории, затем check старой отправки без токена и ещё один GET.
3. Сравнить HTTP-статус, JSON и сохранённые данные до и после запросов. Проверить журнал обращений к Ozon.

## Ожидаемый результат

Новые изменения и запрос лимитов получают 409 ozon_product_no_stock, без ложной ошибки занятости или импорта. История доступна по HTTP 200, check возвращает 200 и closed_unconfirmed, старый резерв снят. Нового резерва нет.
