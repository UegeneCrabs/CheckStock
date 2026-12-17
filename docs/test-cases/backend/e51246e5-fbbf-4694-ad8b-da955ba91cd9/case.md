---
allureid: e51246e5-fbbf-4694-ad8b-da955ba91cd9
task: codex/ozon-price-recovery
type: automated
---

# H09 · Сессия отсутствует (К8)

[План](../../../tasks/codex/ozon-price-recovery/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-price-recovery/test-cases.md)

[Автотест](../../../../tests/web/routers/test_ozon_prices.py) · `tests/web/routers/test_ozon_prices.py`

## Предусловия

Изолированная БД, синтетические данные, управляемое время UTC. Внешние вызовы заменены имитацией Seller API. Считать запросы к `/v1/product/import/prices` на уровне транспорта, включая не получившие ответа.

База `/api/unit-economics-1c/ozon/prices`. Запросы JSON с `Accept: application/json`. По умолчанию у автора есть активная сессия и доступ к экономике и магазину TRIS. Товар A-17 в работе. Для обычного POST `/preview` использовать `{"store":"TRIS","article":"A-17","target_field":"base_price","target_price":"1100"}`. Для `/{id}/confirm?store=TRIS` передавать `{"confirmed":true}`, для `/{id}/check?store=TRIS` — `{}`.

## Данные

Убрать авторизационные cookie и заголовки сессии из запросов, оставить Accept: application/json. Для товара существует личная история.

## Шаги

1. Запросить GET ?store=TRIS&article=A-17 без сессии, отключив автоматический переход по перенаправлениям.
2. Так же отправить корректный POST /preview. Сравнить ответы с вкладкой, где пользователь вошёл, по наличию защищённых данных.
3. Сравнить HTTP-статус, JSON и сохранённые данные до и после запросов. Проверить журнал обращений к Ozon.

## Ожидаемый результат

Для анонимных запросов HTTP 401 и отказ в JSON без items, признака занятости, плана или чужого UUID. Новых операций, резервов и обращений к Ozon нет.
