---
allureid: c3907281-d983-4741-b4d3-28b08a5ea479
task: codex/ozon-price-recovery
type: automated
---

# H12 · Выключена предварительная экономика (К5, К8)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_prices.py) · `tests/web/routers/test_ozon_prices.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

База `/api/unit-economics-1c/ozon/prices`. Запросы JSON с `Accept: application/json`. По умолчанию у автора есть активная сессия и доступ к экономике и магазину TRIS. Товар A-17 в работе. Для обычного POST `/preview` использовать `{"store":"TRIS","article":"A-17","target_field":"base_price","target_price":"1100"}`. Для `/{id}/confirm?store=TRIS` передавать `{"confirmed":true}`, для `/{id}/check?store=TRIS` — `{}`.

## Данные

Пользователь активен и имеет права на TRIS, но глобальная настройка economics_preview_enabled выключена. Есть свой UUID.

## Шаги

1. Под своей сессией запросить историю, /limits, /preview и обращения к check и confirm этого UUID.
2. Сравнить ответы и снимок данных со значениями до отключения переключателя.
3. Сравнить HTTP-статус, JSON и сохранённые данные до и после запросов. Проверить журнал обращений к Ozon.

## Ожидаемый результат

HTTP 404 на защищённых маршрутах при отключённой предварительной экономике. Данные не раскрыты, операция не изменилась, резервирования и обращений к Ozon нет.
