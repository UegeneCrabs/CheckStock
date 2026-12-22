---
allureid: c8e33fc1-0b77-4513-9108-3393b59e066b
task: codex/ozon-new-product-storage-margin
type: automated
---

# К4 · Нулевой процент выкупа при заказах

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L737)

## Предусловия

Товар X в магазине A активен. Есть доступ к экономике и магазину A. Других поправок нет. Для D = 20.12.2026 МСК есть исходный снимок маржи с пустым хранением и без запасных итогов. Использовать [общие данные](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md#данные-для-проверки).

## Входные данные

У новинки X нет собственной суммы. В D заказано 4 шт. FBO. В отчёте от 14.12 по X нет заказов и расходов, по магазину 30,868 ₽ на 2,5 ожидаемого выкупа. Возраст на D равен 7 дням. Дневные параметры и покрытие полные. Установить дневной выкуп 0%, не меняя базу отчёта хранения. Прочие дни выбранного периода с нулевой прибылью.

## Шаги

1. 21.12 запросить `GET /api/unit-economics-1c/ozon?store=A&article=X&period_days=7` и найти D в `product.economics_7d.daily`.
2. Запросить `GET /api/unit-economics-1c/ozon/history?store=A&article=X&days=7` и сопоставить дату, сумму и признаки с днём таблицы.

## Ожидаемый результат

`expected_buyouts=0`, `profit=−40`, `margin_rub=−40`, `margin`, `margin_percent`, `roi` пусты. Итог периода −40 ₽. Расход хранения не влияет на результат, `storage_estimated=false`, причина оценки отсутствует.
