---
allureid: 55d98750-965b-4119-b5f0-bad802ba609c
task: codex/7866-stock-export-key
type: automated
---

# Текстовый ключ для артикула с ведущими нулями без штрихкода

[Задача №7866](https://raketabitrix.ru/company/personal/user/47/tasks/task/view/7866/) · Локальные документы — [план](../../../tasks/codex/7866-stock-export-key/plan.md) и [краткие проверки](../../../tasks/codex/7866-stock-export-key/test-cases.md).

Автотест [tests/exports/test_project_sheet.py](../../../../tests/exports/test_project_sheet.py) — `test_ozon_stock_key_preserves_leading_zeroes_without_barcode`.

## Предусловия

Определён лист остатков Ozon. Данные и запрос записи формируются локально.

## Входные данные

У TRIS артикул `  '00123  ` с внешними пробелами и служебным апострофом. Штрихкод отсутствует.

## Шаги

1. Подготовить таблицу остатков по снимку TRIS.
2. Сформировать пакет Google Sheets для записи остатков Ozon.
3. Найти ячейки A3:D3 в пакете по координатам начала записи.

## Ожидаемый результат

В A3 передан текст `TRIS 00123` с одним пробелом. В B3 передан текст `TRIS`, в C3 — число 123, в D3 — пустая строка.
