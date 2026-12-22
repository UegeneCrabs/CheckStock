---
allureid: 2609876a-ad9c-4199-8ab3-74abc6817af4
task: codex/ozon-new-product-storage-margin
type: automated
---

# К3, К7 · Устаревший результат при сбое рекламы

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/web/routers/test_ozon_storage_history.py#L65)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

Первый положительный остаток X был за 40 дней до D. В D заказано 4 шт. FBS, FBO в окне нет. Обе схемы подтверждены за 30 дней. В полном отчёте от 14.12 есть строка X из каталога с нулевыми расходами и без суммы на штуку. За D недоступна обязательная реклама CPC. Сохранены `daily_profit_rub=510`, `daily_margin_percent=25.5`, без оценок.

## Шаги

1. 21.12 запросить `GET /api/unit-economics-1c/ozon?store=A&article=X&period_days=7` и найти D в `product.economics_7d.daily`.
2. Запросить `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7` и сопоставить дату, сумму и признаки с днём таблицы.

## Ожидаемый результат

В новом расчёте дня нет прибыли из-за `advertising_spend`. В истории по действующему правилу `margin_rub=510`, `margin_percent=25.5`, в `stale_fields` есть `margin`. Нет пометки средней. Старый результат не заменён новым.
