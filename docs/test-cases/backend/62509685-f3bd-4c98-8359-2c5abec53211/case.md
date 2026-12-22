---
allureid: 62509685-f3bd-4c98-8359-2c5abec53211
task: codex/ozon-new-product-storage-margin
type: automated
---

# К5, К3 · TRUSTHOME за 11 декабря без цен

[План](../../../tasks/codex/ozon-new-product-storage-margin/plan.md) · [Краткие сценарии](../../../tasks/codex/ozon-new-product-storage-margin/test-cases.md) · [Автотест](../../../../tests/infrastructure/test_ozon_storage_margin.py#L846)

## Предусловия

Локальная копия контрольных данных, если доступна, либо приведённый синтетический набор. Права на `trusthome`, активный артикул `2504770014`, электростанция TRUSTHOME. Сегодня 21.12.2026 МСК. Во всех окнах подтверждены FBS и отсутствие FBO. На даты расчёта есть полные отчёты с нулевыми расходами артикула и пустой суммой на штуку.

## Входные данные

Для 11.12 в синтетическом наборе 1 FBS, выкуп 100%, реклама 40 ₽, ФФ 307,57 ₽. Нет `seller_price` и данных для эквайринга, нет сохранённого итога. В соседние даты цены есть.

## Шаги

1. Прочитать карточку `?store=trusthome&article=2504770014&period_days=14` и `/history?store=trusthome&article=2504770014&days=14`.
2. Проверить `daily` и покрытие маржи за 11.12, затем точку графика этой даты.

## Ожидаемый результат

HTTP 200. Хранение 0 ₽, в `missing` остаётся `seller_price`, отсутствует `storage_amount`. Дата входит в `margin_coverage.missing_dates`. Нет `profit`, `margin_rub` и процента. Оценка хранения не помечена, цены соседних дней не подставлены.
