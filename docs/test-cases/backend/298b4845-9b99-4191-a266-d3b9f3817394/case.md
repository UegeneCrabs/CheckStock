---
allureid: 298b4845-9b99-4191-a266-d3b9f3817394
task: codex/type-policy-check
type: automated
---

# Чтение прежнего gzip и отчёт сравнения выкупа Ozon

[План, дополнительные критерии 2–3](../../../tasks/codex/type-policy-check/plan.md#дополнительные-критерии-приёмки) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md) · [Архив и аудит выкупа](../../../../docs/ozon-buyout-cancellation-audit.md)

Автотест [tests/test_ozon_buyout_diagnostics.py · test_compare_archive](../../../../tests/test_ozon_buyout_diagnostics.py).

## Предусловия

Подготовить старые gzip из литерального JSON, без вызова нового писателя. Использовать временную SQLite с таблицей `ozon_cabinet_settings(store_slug, revision, payload, updated_at)`, без рабочих данных и API.

## Входные данные

Для магазина `tris` записать `tris-fbs-01.json.gz`, `tris-fbo-01.json.gz` с полями `start=2026-11-16`, `end=2026-12-16`, `observed_at=2026-12-16T08:00:00+03:00`, `issues={}`, `rows` (6 у FBS, 0 у FBO) и `lines`. FBO пуст, у FBS шесть строк уникальных отправлений и артикулов за 15.12.2026. Сохранить строку как массив `[posting, sku, article, day, 1, "cancelled", true, true, partial_cancellations]`, SKU строковый. Последнее поле по порядку строк — `[1]`, `[true]`, `[null]`, `["1"]`, `[0]`, `[]`. Записать `tris-returns.json.gz` с `rows=[]`, `visited=0` и той же датой наблюдения.

## Шаги

1. Выполнить `python -m scripts.diagnostics.compare_ozon_buyout --capture <архив> --day 2026-12-16 --output <вывод> --local-settings <sqlite> --store tris --primary-days 30 --backup-days 30`.
2. Сравнить распакованный `tris.json.gz` и `comparison.md` с исходным расчётом. Отдельно проверить результаты по артикулам и хеши входных архивов и SQLite.

## Ожидаемый результат

Отчёт успешно создаётся с прежними покрытием и счётчиками. `legacy_replay_status="order_conflict"`. В `windows[].snapshot.products[].attempts[]` для основного периода артикула с `[true]`, `[null]`, `["1"]` или `[0]` в `issues` есть `order_conflict`. Точное целое `[1]` и отсутствие значения `[]` конфликта не дают. Хеши входов совпадают.
